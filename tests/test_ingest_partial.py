"""
Test fault isolation in ingest pipeline using the isolated analytics_test schema.

Verifies that if one fund fails during an ingestion run:
1. Other funds continue to load successfully.
2. The run is logged with status 'PARTIAL' in pipeline_runs.
3. The error message for the failing fund is captured in error_message.
4. Executes inside 'analytics_test' schema with local host guard (never touches production).
"""
from __future__ import annotations

from unittest.mock import patch
from sqlalchemy import text

from pipeline.config import load_config
from pipeline.db import init_db
from pipeline.ingest import run_ingest

MOCK_FIXTURE_SUCCESS = {
    "status": "SUCCESS",
    "meta": {
        "fund_house": "Test AMC",
        "scheme_name": "Test Fund",
        "scheme_code": 999999,
    },
    "data": [
        {"date": "10-11-2026", "nav": "100.50000"},
        {"date": "09-11-2026", "nav": "100.00000"},
    ],
}


def mock_get_fund_history_with_one_failure(scheme_code: int | str, force_live: bool = False):
    """Simulate API failure for scheme_code 147622 only, while others succeed."""
    if str(scheme_code) == "147622":
        raise RuntimeError("Simulated API timeout/failure on scheme 147622")
    return MOCK_FIXTURE_SUCCESS


def test_ingest_partial_on_single_fund_failure(test_pg_engine):
    """Test fault isolation against isolated test_pg_engine (analytics_test schema)."""
    import copy
    config = copy.deepcopy(load_config())
    config["database"]["schema"] = "analytics_test"
    init_db(test_pg_engine, config)

    with patch(
        "pipeline.ingest.get_fund_history",
        side_effect=mock_get_fund_history_with_one_failure,
    ):
        result = run_ingest(test_pg_engine)

    # 1. Assert return structure
    assert result["status"] == "PARTIAL", f"Expected PARTIAL status, got {result['status']}"
    assert result["funds_requested"] == 4
    assert result["funds_succeeded"] == 3

    # 2. Verify status recorded in database pipeline_runs table inside analytics_test
    with test_pg_engine.connect() as conn:
        run_record = conn.execute(
            text(
                """
                SELECT status, funds_requested, funds_succeeded, error_message
                FROM pipeline_runs
                WHERE run_id = :id
                """
            ),
            {"id": result["run_id"]},
        ).fetchone()

    assert run_record is not None
    assert run_record.status == "PARTIAL"
    assert run_record.funds_requested == 4
    assert run_record.funds_succeeded == 3
    assert "Simulated API timeout/failure on scheme 147622" in run_record.error_message
