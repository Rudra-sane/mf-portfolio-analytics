"""
tests/test_cli_orchestrator.py: Validates CLI orchestration and fail-safe gates.
Executes exclusively within the isolated 'analytics_test' schema against localhost.
Guaranteed zero production schema pollution.
"""
from __future__ import annotations

import argparse
from unittest.mock import patch
from sqlalchemy import text

from pipeline.config import load_config
from pipeline.db import init_db
from pipeline.cli import cmd_run_all


def test_cmd_run_all_halts_on_critical_failure(test_pg_engine, monkeypatch):
    """
    Asserts that cmd_run_all halts with exit code 1 and records status 'FAILED'
    in pipeline_runs when a CRITICAL data quality check fails.
    """
    config = load_config()
    config["database"]["schema"] = "analytics_test"
    init_db(test_pg_engine, config)

    # Monkeypatch engine creation so CLI runs in analytics_test
    monkeypatch.setattr("pipeline.db.create_db_engine", lambda schema=None: test_pg_engine)
    monkeypatch.setattr("pipeline.config.load_config", lambda: config)
    monkeypatch.setattr("pipeline.config.get_schema", lambda c: "analytics_test")

    mock_ingest = {
        "status": "SUCCESS",
        "funds_requested": 4,
        "funds_succeeded": 4,
        "rows_inserted": 0,
        "run_id": 999,
    }

    with patch("pipeline.ingest.run_ingest", return_value=mock_ingest), \
         patch("pipeline.quality.run_data_quality_checks") as mock_dq:

        mock_dq.return_value = [
            {
                "check_name": "portfolio_weights_sum_to_one",
                "severity": "CRITICAL",
                "status": "FAIL",
                "details": {"message": "Simulated Critical Failure: Weights sum to 1.0500"},
            }
        ]

        exit_code = cmd_run_all(argparse.Namespace())

    assert exit_code == 1

    # Verify pipeline_runs recorded FAILED status in analytics_test
    with test_pg_engine.connect() as conn:
        run_record = conn.execute(
            text("SELECT status, error_message FROM pipeline_runs ORDER BY run_id DESC LIMIT 1")
        ).fetchone()

    assert run_record is not None
    assert run_record.status == "FAILED"
    assert "Critical Data Quality check failed" in run_record.error_message


def test_cmd_run_all_halts_on_check_9_post_build_failure(test_pg_engine, monkeypatch):
    """
    Asserts that cmd_run_all halts with exit code 1 when post-valuation Check 9
    fails mathematical reconciliation.
    """
    config = load_config()
    config["database"]["schema"] = "analytics_test"
    init_db(test_pg_engine, config)

    monkeypatch.setattr("pipeline.db.create_db_engine", lambda schema=None: test_pg_engine)
    monkeypatch.setattr("pipeline.config.load_config", lambda: config)
    monkeypatch.setattr("pipeline.config.get_schema", lambda c: "analytics_test")

    mock_ingest = {
        "status": "SUCCESS",
        "funds_requested": 4,
        "funds_succeeded": 4,
        "rows_inserted": 0,
        "run_id": 998,
    }

    with patch("pipeline.ingest.run_ingest", return_value=mock_ingest), \
         patch("pipeline.quality.run_data_quality_checks", return_value=[]), \
         patch("pipeline.portfolio_engine.build_all_portfolios", return_value={"total_rows_inserted": 100, "portfolios": {"Benchmark": {}}}), \
         patch("pipeline.quality.check_portfolio_value_reconciliation") as mock_chk9:

        mock_chk9.return_value = {
            "check_name": "portfolio_value_reconciliation",
            "severity": "HIGH",
            "status": "FAIL",
            "details": {"message": "Simulated post-build divergence > 0.01"},
        }

        exit_code = cmd_run_all(argparse.Namespace())

    assert exit_code == 1

    with test_pg_engine.connect() as conn:
        run_record = conn.execute(
            text("SELECT status, error_message FROM pipeline_runs ORDER BY run_id DESC LIMIT 1")
        ).fetchone()

    assert run_record is not None
    assert run_record.status == "FAILED"
    assert "Check 9 failed post-build reconciliation" in run_record.error_message
