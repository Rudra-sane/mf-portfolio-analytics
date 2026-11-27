"""
mfapi.in API client for MF Portfolio Analytics.

Endpoints (no API key required):
  Search:  GET https://api.mfapi.in/mf/search?q=<text>
           → [{schemeCode: int, schemeName: str}, ...]

  History: GET https://api.mfapi.in/mf/<schemeCode>
           → {
               status: "SUCCESS",
               meta: {fund_house, scheme_type, scheme_category,
                      scheme_code, scheme_name},
               data: [{date: "DD-MM-YYYY", nav: "123.4567"}, ...]
             }
           Note: data list is NEWEST first.

Politeness rules (mfapi.in is community-run and unofficial):
  - 0.5 s delay between every request
  - 10 s timeout on each request
  - 3 retries with exponential backoff (1s, 2s, 4s)
  - File-based cache so repeated runs never re-fetch the same data
  - Graceful failure: raise a clear exception instead of crashing silently
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

# Base URL for all mfapi.in requests
_BASE_URL = "https://api.mfapi.in/mf"

# Polite delay between requests (seconds)
_REQUEST_DELAY = 0.5

# Timeout for each HTTP request (seconds)
_TIMEOUT = 10

# Retry settings
_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 1.0  # seconds; doubles on each retry (1, 2, 4)

# Cache lives here (relative to project root, two levels up from this file)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CACHE_DIR = _PROJECT_ROOT / ".cache"

# How long cached responses stay fresh
_SEARCH_CACHE_TTL = timedelta(hours=1)
_HISTORY_CACHE_TTL = timedelta(hours=24)  # NAVs update once per business day


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _cache_path(category: str, key: str) -> Path:
    """Return the path for a cache file given a category and a string key."""
    # Use an MD5 hash of the key so filenames are always safe
    key_hash = hashlib.md5(key.encode()).hexdigest()
    return _CACHE_DIR / category / f"{key_hash}.json"


def _read_cache(path: Path, ttl: timedelta) -> Any | None:
    """
    Return the cached value if the file exists and is not stale.
    Returns None if the cache is missing or expired.
    """
    if not path.exists():
        return None
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    if age > ttl:
        logger.debug("Cache expired for %s (age %s)", path.name, age)
        return None
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_cache(path: Path, data: Any) -> None:
    """Write data to the cache file, creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)


def _get(url: str, params: dict[str, str] | None = None) -> Any:
    """
    Make a GET request with retries and backoff. Returns the parsed JSON.

    Retries on:
      - Connection errors (network blip)
      - HTTP 5xx (server-side error)
      - Timeout

    Raises:
      RuntimeError if all retries are exhausted.
    """
    delay = _RETRY_BASE_DELAY
    last_error: Exception | None = None

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            logger.debug("GET %s (attempt %d)", url, attempt)
            response = requests.get(url, params=params, timeout=_TIMEOUT)

            if response.status_code == 200:
                # Polite delay AFTER a successful request
                time.sleep(_REQUEST_DELAY)
                return response.json()

            if response.status_code >= 500:
                # Server error — worth retrying
                logger.warning(
                    "Server error %d on %s (attempt %d/%d)",
                    response.status_code, url, attempt, _MAX_RETRIES,
                )
            else:
                # Client error (4xx) — not worth retrying
                response.raise_for_status()

        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = exc
            logger.warning(
                "Request failed on attempt %d/%d: %s", attempt, _MAX_RETRIES, exc
            )

        if attempt < _MAX_RETRIES:
            logger.info("Retrying in %.0fs...", delay)
            time.sleep(delay)
            delay *= 2  # exponential backoff: 1s → 2s → 4s

    raise RuntimeError(
        f"Failed to GET {url} after {_MAX_RETRIES} attempts. "
        f"Last error: {last_error}"
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def search_funds(query: str) -> list[dict[str, Any]]:
    """
    Search mfapi.in for funds matching the query string.

    Args:
        query: Free-text search string (e.g. "nifty 50 index direct growth").

    Returns:
        List of dicts, each with keys: schemeCode (int), schemeName (str).
        Empty list if no matches.

    Result is cached for 1 hour so repeated searches don't hammer the API.
    """
    cache = _cache_path("search", query.lower().strip())
    cached = _read_cache(cache, _SEARCH_CACHE_TTL)
    if cached is not None:
        logger.debug("Search cache hit for '%s'", query)
        return cached

    logger.info("Searching mfapi.in for '%s'", query)
    url = f"{_BASE_URL}/search"
    results: list[dict[str, Any]] = _get(url, params={"q": query})

    _write_cache(cache, results)
    return results


def get_fund_history(scheme_code: int | str, force_live: bool = False) -> dict[str, Any]:
    """
    Fetch the full NAV history for a fund from mfapi.in.

    Args:
        scheme_code: The numeric scheme code (e.g. 120716).
        force_live: If True, bypasses local cache and makes a live network request.

    Returns:
        Dict with keys:
          status (str): "SUCCESS" or other
          meta   (dict): fund_house, scheme_type, scheme_category,
                         scheme_code, scheme_name
          data   (list): [{date: "DD-MM-YYYY", nav: "123.4567"}, ...]
                         NEWEST row first.

    Raises:
        ValueError  if status != "SUCCESS"
        RuntimeError if the HTTP request fails after retries

    Result is cached for 24 hours (unless force_live=True).
    """
    scheme_code = str(scheme_code)
    cache = _cache_path("history", scheme_code)

    if not force_live:
        cached = _read_cache(cache, _HISTORY_CACHE_TTL)
        if cached is not None:
            logger.debug("History cache hit for scheme %s", scheme_code)
            return cached

    logger.info("Fetching history for scheme %s (force_live=%s)", scheme_code, force_live)
    url = f"{_BASE_URL}/{scheme_code}"
    data = _get(url)

    if data.get("status") != "SUCCESS":
        raise ValueError(
            f"mfapi.in returned status '{data.get('status')}' "
            f"for scheme {scheme_code}. "
            "The fund may not exist or the API may be down."
        )

    _write_cache(cache, data)
    return data


def get_fund_summary(scheme_code: int | str) -> dict[str, Any]:
    """
    Return a concise summary of a fund for display in the find-funds command.

    Fetches full history and extracts:
      scheme_code, scheme_name, fund_house, scheme_category,
      first_nav_date, latest_nav_date, row_count

    Dates are returned as strings in YYYY-MM-DD format (converted from DD-MM-YYYY).
    """
    history = get_fund_history(scheme_code)
    meta = history.get("meta", {})
    data = history.get("data", [])  # newest first

    def parse_date(date_str: str) -> str:
        """Convert 'DD-MM-YYYY' (mfapi format) to 'YYYY-MM-DD' (ISO format)."""
        try:
            return datetime.strptime(date_str, "%d-%m-%Y").strftime("%Y-%m-%d")
        except ValueError:
            return date_str  # return as-is if parsing fails

    latest_date = parse_date(data[0]["date"]) if data else "N/A"
    first_date = parse_date(data[-1]["date"]) if data else "N/A"

    return {
        "scheme_code": meta.get("scheme_code", scheme_code),
        "scheme_name": meta.get("scheme_name", "Unknown"),
        "fund_house": meta.get("fund_house", "Unknown"),
        "scheme_category": meta.get("scheme_category", "Unknown"),
        "first_nav_date": first_date,
        "latest_nav_date": latest_date,
        "row_count": len(data),
    }
