"""
Configuration loader for MF Portfolio Analytics.

Responsibilities:
  - Load .env into os.environ using python-dotenv
  - Parse config.yaml using pyyaml
  - Provide typed helpers so the rest of the code never reads
    raw dicts or os.environ directly

Nothing in this module touches the database.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Project root is one level above this file (pipeline/config.py -> root)
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    """
    Load .env from the project root into os.environ.

    Safe to call multiple times — dotenv skips keys already set.
    If .env is missing, log a warning (the caller may still work if
    DATABASE_URL was set another way, e.g. in the shell environment).
    """
    env_path = PROJECT_ROOT / ".env"
    load_dotenv(env_path)
    if not env_path.exists():
        logger.warning(
            ".env not found at %s — make sure DATABASE_URL is set in the environment.",
            env_path,
        )


def get_database_url() -> str:
    """
    Return DATABASE_URL from the environment.

    Raises ValueError if it is not set, with a clear message
    telling the user exactly what to do.
    """
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise ValueError(
            "DATABASE_URL is not set.\n"
            "  1. Copy .env.example to .env\n"
            "  2. Fill in your connection string\n"
            "  3. Re-run the command"
        )
    return url


def load_config() -> dict[str, Any]:
    """
    Parse and return config.yaml from the project root.

    Raises FileNotFoundError if the file is missing.
    """
    config_path = PROJECT_ROOT / "config.yaml"
    if not config_path.exists():
        raise FileNotFoundError(
            f"config.yaml not found at {config_path}. "
            "It must exist in the project root."
        )
    with config_path.open("r", encoding="utf-8") as fh:
        config: dict[str, Any] = yaml.safe_load(fh)
    logger.debug("Loaded config from %s", config_path)
    return config


def get_schema(config: dict[str, Any]) -> str:
    """
    Return the database schema name from config (default: 'analytics').
    Allows MF_SCHEMA environment override for test isolation.

    Why a dedicated schema?
      - Keeps the project tables separate from Postgres system tables in 'public'
      - On Supabase, 'public' is auto-exposed via the web API; 'analytics' is not
    """
    if "MF_SCHEMA" in os.environ and os.environ["MF_SCHEMA"]:
        return os.environ["MF_SCHEMA"]
    return config.get("database", {}).get("schema", "analytics")


def get_analysis_start_date(config: dict[str, Any]) -> str | None:
    """Return the analysis start date string 'YYYY-MM-DD' from config, or None if auto."""
    return config.get("analysis", {}).get("analysis_start_date")
