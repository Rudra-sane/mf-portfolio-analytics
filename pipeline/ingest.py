"""
Incremental NAV ingestion pipeline for MF Portfolio Analytics.

Core principles:
  - Fetches historical NAV data from mfapi.in via api_client
  - Parses dates ('DD-MM-YYYY' -> DATE) and NAVs (text -> NUMERIC)
  - Idempotent insert: 'ON CONFLICT (fund_id, nav_date) DO NOTHING'
  - Observability: logs every run to pipeline_runs table
  - Fault isolation: failure on one fund does not abort the others
"""
from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from pipeline.api_client import get_fund_history

logger = logging.getLogger(__name__)


def run_ingest(engine: Engine, run_id: int | None = None) -> dict[str, Any]:
    """
    Execute incremental ingestion for all registered funds.

    Returns a summary dict with run_id, status, rows_inserted,
    and a breakdown of counts per fund.
    """
    logger.info("Starting NAV ingestion run...")

    # 1. Initialize run record in pipeline_runs if not passed by caller (e.g. run-all)
    if run_id is None:
        with engine.begin() as conn:
            run_res = conn.execute(
                text(
                    """
                    INSERT INTO pipeline_runs (started_at, status, funds_requested)
                    VALUES (NOW(), 'RUNNING', 0)
                    RETURNING run_id
                    """
                )
            )
            run_id = run_res.scalar_one()

    funds_requested = 0
    funds_succeeded = 0
    total_new_rows = 0
    errors: list[str] = []
    fund_counts: dict[str, dict[str, Any]] = {}

    try:
        # 2. Retrieve funds from database
        with engine.connect() as conn:
            funds = conn.execute(
                text("SELECT fund_id, scheme_code, scheme_name FROM funds ORDER BY fund_id")
            ).fetchall()

        funds_requested = len(funds)

        # Update funds_requested count in the run record
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE pipeline_runs SET funds_requested = :req WHERE run_id = :id"),
                {"req": funds_requested, "id": run_id},
            )

        if not funds:
            logger.warning("No funds found in database. Run 'init-db' first.")
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        UPDATE pipeline_runs
                        SET finished_at = NOW(), status = 'SUCCESS',
                            funds_requested = 0, funds_succeeded = 0, rows_inserted = 0
                        WHERE run_id = :id
                        """
                    ),
                    {"id": run_id},
                )
            return {"run_id": run_id, "status": "SUCCESS", "rows_inserted": 0, "funds": {}}

        # 3. Ingest each fund with individual fault isolation
        for fund in funds:
            f_id = fund.fund_id
            f_code = fund.scheme_code
            f_name = fund.scheme_name

            logger.info("Fetching NAV history for [%s] %s...", f_code, f_name)
            try:
                hist = get_fund_history(f_code)
                raw_data = hist.get("data", [])

                # Prepare records for batch insertion
                # mfapi data format: [{"date": "DD-MM-YYYY", "nav": "123.4567"}, ...]
                records: list[dict[str, Any]] = []
                for row in raw_data:
                    try:
                        nav_val = Decimal(row["nav"])
                        nav_dt = datetime.strptime(row["date"], "%d-%m-%Y").date()
                        records.append(
                            {
                                "fund_id": f_id,
                                "nav_date": nav_dt,
                                "nav": nav_val,
                            }
                        )
                    except (ValueError, KeyError) as parse_err:
                        logger.debug("Skipping malformed row %s: %s", row, parse_err)
                        continue

                new_rows_for_fund = 0
                total_db_rows = 0
                if records:
                    with engine.begin() as conn:
                        # Count existing rows before insert to accurately measure new insertions
                        count_before = conn.execute(
                            text("SELECT COUNT(*) FROM nav_history WHERE fund_id = :fid"),
                            {"fid": f_id},
                        ).scalar_one()

                        # Idempotent batch insertion
                        insert_stmt = text(
                            """
                            INSERT INTO nav_history (fund_id, nav_date, nav, source, fetched_at)
                            VALUES (:fund_id, :nav_date, :nav, 'mfapi.in', NOW())
                            ON CONFLICT (fund_id, nav_date) DO NOTHING
                            """
                        )
                        conn.execute(insert_stmt, records)

                        # Count after insert
                        count_after = conn.execute(
                            text("SELECT COUNT(*) FROM nav_history WHERE fund_id = :fid"),
                            {"fid": f_id},
                        ).scalar_one()

                        new_rows_for_fund = count_after - count_before
                        total_db_rows = count_after

                total_new_rows += new_rows_for_fund
                funds_succeeded += 1

                fund_counts[f_name] = {
                    "scheme_code": f_code,
                    "new_rows": new_rows_for_fund,
                    "total_rows": total_db_rows,
                }
                logger.info(
                    "Fund %s: %d new rows inserted (Total in DB: %d)",
                    f_code, new_rows_for_fund, total_db_rows,
                )

            except Exception as exc:
                err_msg = f"Failed to ingest fund {f_code} ({f_name}): {exc}"
                logger.error(err_msg)
                errors.append(err_msg)
                fund_counts[f_name] = {
                    "scheme_code": f_code,
                    "new_rows": 0,
                    "total_rows": 0,
                    "error": str(exc),
                }

        # 4. Finalize pipeline_runs record
        if funds_succeeded == funds_requested and funds_requested > 0:
            final_status = "SUCCESS"
        elif funds_succeeded > 0:
            final_status = "PARTIAL"
        else:
            final_status = "FAILED"

        error_summary = "\n".join(errors) if errors else None

        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE pipeline_runs
                    SET finished_at = NOW(),
                        status = :status,
                        funds_requested = :req,
                        funds_succeeded = :succ,
                        rows_inserted = :inserted,
                        error_message = :err
                    WHERE run_id = :id
                    """
                ),
                {
                    "status": final_status,
                    "req": funds_requested,
                    "succ": funds_succeeded,
                    "inserted": total_new_rows,
                    "err": error_summary,
                    "id": run_id,
                },
            )

        logger.info(
            "Ingestion completed: status=%s, funds=%d/%d, new_rows=%d",
            final_status, funds_succeeded, funds_requested, total_new_rows,
        )

        return {
            "run_id": run_id,
            "status": final_status,
            "funds_requested": funds_requested,
            "funds_succeeded": funds_succeeded,
            "rows_inserted": total_new_rows,
            "funds": fund_counts,
        }

    except Exception as fatal_exc:
        logger.critical("Fatal error in ingestion run: %s", fatal_exc)
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE pipeline_runs
                    SET finished_at = NOW(),
                        status = 'FAILED',
                        error_message = :err
                    WHERE run_id = :id
                    """
                ),
                {"err": str(fatal_exc), "id": run_id},
            )
        raise
