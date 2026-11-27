"""
Unit tests for data quality checks using deliberately broken fixtures.

Proves that each of the 9 checks catches its corresponding anomaly:
  1. API unreachable / error status
  2. Duplicate dates per fund
  3. Non-positive or NULL NAVs
  4. Stale NAVs (> 5 days old)
  5. Calendar gaps > 5 days
  6. Suspicious daily moves (> 10%)
  7. Target weights not summing to 1.0 (Critical)
  8. Fund row count regression (0 rows)
  9. Invalid portfolio values (negative/NULL)
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text

from pipeline.quality import (
    check_api_reachable,
    check_duplicate_dates,
    check_missing_or_non_positive_nav,
    check_nav_gaps,
    check_portfolio_value_reconciliation,
    check_row_count_regression,
    check_stale_nav,
    check_suspicious_jumps,
    check_weights_sum,
)


# ---------------------------------------------------------------------------
# Check 1: API Reachable Fixture
# ---------------------------------------------------------------------------
def test_check_api_reachable_catches_broken_status():
    broken_funds = [{"scheme_code": 999999, "scheme_name": "Broken API Fund"}]
    with patch("pipeline.quality.get_fund_history", side_effect=RuntimeError("Connection refused: api.mfapi.in")):
        res = check_api_reachable(broken_funds)
    assert res["status"] == "FAIL"
    assert res["severity"] == "CRITICAL"
    assert len(res["details"]["failures"]) == 1
    assert "Connection refused" in res["details"]["failures"][0]["error"]


# ---------------------------------------------------------------------------
# SQLite Fixture Setup for Database Checks (Independent in-memory tests)
# ---------------------------------------------------------------------------
@pytest.fixture
def test_db():
    """In-memory SQLite database simulating the PostgreSQL tables for check testing."""
    engine = create_engine("sqlite:///:memory:")
    statements = [
        "CREATE TABLE funds (fund_id INTEGER PRIMARY KEY, scheme_code INTEGER, scheme_name TEXT, asset_class TEXT)",
        "CREATE TABLE nav_history (fund_id INTEGER, nav_date DATE, nav NUMERIC, PRIMARY KEY (fund_id, nav_date))",
        "CREATE TABLE portfolios (portfolio_id INTEGER PRIMARY KEY, name TEXT)",
        "CREATE TABLE portfolio_allocations (portfolio_id INTEGER, fund_id INTEGER, target_weight NUMERIC)",
        "CREATE TABLE portfolio_daily_value (portfolio_id INTEGER, value_date DATE, portfolio_value NUMERIC)",
    ]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
    return engine


# ---------------------------------------------------------------------------
# Check 2: Duplicate Dates
# ---------------------------------------------------------------------------
def test_check_duplicate_dates_catches_duplicates(test_db):
    # SQLite allows inserting duplicates if composite PK is omitted or in sub-query
    # We simulate duplicate detection query directly
    mock_conn = MagicMock()
    mock_row = MagicMock()
    mock_row.fund_id = 1
    mock_row.nav_date = "2026-11-09"
    mock_row.count = 2
    mock_conn.execute.return_value.fetchall.return_value = [mock_row]

    res = check_duplicate_dates(mock_conn)
    assert res["status"] == "FAIL"
    assert res["severity"] == "HIGH"
    assert res["details"]["duplicates_found"] == 1


# ---------------------------------------------------------------------------
# Check 3: Missing or Non-Positive NAV
# ---------------------------------------------------------------------------
def test_check_missing_or_non_positive_nav_catches_bad_values(test_db):
    with test_db.begin() as conn:
        conn.execute(text("INSERT INTO nav_history VALUES (1, '2026-11-01', 0.0)"))
        conn.execute(text("INSERT INTO nav_history VALUES (1, '2026-11-02', -15.5)"))

    with test_db.connect() as conn:
        res = check_missing_or_non_positive_nav(conn)

    assert res["status"] == "FAIL"
    assert res["severity"] == "HIGH"
    assert res["details"]["invalid_nav_rows"] == 2


# ---------------------------------------------------------------------------
# Check 4: Stale NAV
# ---------------------------------------------------------------------------
def test_check_stale_nav_catches_old_date(test_db):
    old_date = date.today() - timedelta(days=20)
    with test_db.begin() as conn:
        conn.execute(text("INSERT INTO funds VALUES (1, 100, 'Test Stale Fund', 'large_cap')"))
        conn.execute(text(f"INSERT INTO nav_history VALUES (1, '{old_date.isoformat()}', 100.0)"))

    with test_db.connect() as conn:
        res = check_stale_nav(conn, max_stale_days=5)

    assert res["status"] == "WARN"
    assert res["details"]["stale_funds_count"] == 1


# ---------------------------------------------------------------------------
# Check 5: NAV Date Gaps
# ---------------------------------------------------------------------------
def test_check_nav_gaps_catches_calendar_gaps(test_db):
    # Simulate gap query with mock returning a 12-day gap
    mock_conn = MagicMock()
    mock_row = MagicMock()
    mock_row.fund_id = 3
    mock_row.scheme_code = 118987
    mock_row.asset_class = "debt"
    mock_row.scheme_name = "HDFC Corporate Bond"
    mock_row.prev_date = "2020-03-01"
    mock_row.nav_date = "2020-03-13"
    mock_row.gap_days = 12
    mock_conn.execute.return_value.fetchall.return_value = [mock_row]

    res = check_nav_gaps(mock_conn, max_gap_days=5)
    assert res["status"] == "WARN"
    assert res["severity"] == "MEDIUM"
    assert res["details"]["total_gaps_found"] == 1
    assert res["details"]["all_gaps"][0]["gap_calendar_days"] == 12


# ---------------------------------------------------------------------------
# Check 6: Suspicious Daily Jump
# ---------------------------------------------------------------------------
def test_check_suspicious_jumps_catches_outliers(test_db):
    mock_conn = MagicMock()
    mock_row = MagicMock()
    mock_row.fund_id = 1
    mock_row.scheme_code = 120716
    mock_row.scheme_name = "UTI Nifty 50"
    mock_row.nav_date = "2026-11-09"
    mock_row.nav = Decimal("150.0")
    mock_row.prev_nav = Decimal("100.0")
    mock_row.daily_return_abs = Decimal("0.50")
    mock_conn.execute.return_value.fetchall.return_value = [mock_row]

    res = check_suspicious_jumps(mock_conn, threshold_pct=0.10)
    assert res["status"] == "WARN"
    assert res["severity"] == "MEDIUM"
    assert res["details"]["jump_count"] == 1


# ---------------------------------------------------------------------------
# Check 7: Target Weights Sum to 1.0 (Critical)
# ---------------------------------------------------------------------------
def test_check_weights_sum_catches_invalid_portfolio_allocation(test_db):
    with test_db.begin() as conn:
        conn.execute(text("INSERT INTO portfolios VALUES (1, 'Broken Portfolio')"))
        # Allocations sum to 0.70 (not 1.0)
        conn.execute(text("INSERT INTO portfolio_allocations VALUES (1, 1, 0.50)"))
        conn.execute(text("INSERT INTO portfolio_allocations VALUES (1, 2, 0.20)"))

    with test_db.connect() as conn:
        res = check_weights_sum(conn)

    assert res["status"] == "FAIL"
    assert res["severity"] == "CRITICAL"
    assert len(res["details"]["failures"]) == 1
    assert res["details"]["failures"][0]["total_weight"] == 0.70


# ---------------------------------------------------------------------------
# Check 8: Row Count Regression
# ---------------------------------------------------------------------------
def test_check_row_count_regression_catches_zero_rows(test_db):
    with test_db.begin() as conn:
        conn.execute(text("INSERT INTO funds VALUES (1, 120716, 'Empty Fund', 'large_cap')"))

    with test_db.connect() as conn:
        res = check_row_count_regression(conn)

    assert res["status"] == "FAIL"
    assert res["severity"] == "MEDIUM"
    assert len(res["details"]["regressions"]) == 1


# ---------------------------------------------------------------------------
# Check 9: Portfolio Value Reconciliation
# ---------------------------------------------------------------------------
def test_check_portfolio_value_reconciliation_catches_negative_values(test_db):
    with test_db.begin() as conn:
        conn.execute(text("INSERT INTO portfolio_daily_value VALUES (1, '2026-11-09', -500.0)"))

    with test_db.connect() as conn:
        res = check_portfolio_value_reconciliation(conn)

    assert res["status"] == "FAIL"
    assert res["severity"] == "HIGH"
    assert res["details"]["invalid_values"] == 1


def test_check_portfolio_value_reconciliation_skipped_when_empty(test_db):
    with test_db.connect() as conn:
        res = check_portfolio_value_reconciliation(conn)

    assert res["status"] == "SKIPPED"
    assert res["severity"] == "HIGH"
    assert "empty" in res["details"]["message"]
