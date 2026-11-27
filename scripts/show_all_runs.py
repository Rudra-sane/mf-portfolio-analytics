"""
Display all pipeline_runs rows with full details.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text
from pipeline.config import load_env
from pipeline.db import create_db_engine

def main():
    load_env()
    engine = create_db_engine()
    with engine.connect() as conn:
        runs = conn.execute(
            text(
                """
                SELECT run_id, started_at, finished_at, status,
                       funds_requested, funds_succeeded, rows_inserted, error_message
                FROM pipeline_runs
                ORDER BY run_id;
                """
            )
        ).fetchall()

        print("\n" + "=" * 90)
        print("ALL PIPELINE_RUNS RECORDS")
        print("=" * 90)
        for r in runs:
            start_str = r.started_at.strftime("%Y-%m-%d %H:%M:%S") if r.started_at else "N/A"
            end_str = r.finished_at.strftime("%Y-%m-%d %H:%M:%S") if r.finished_at else "N/A"
            err = (r.error_message[:100] + "...") if (r.error_message and len(r.error_message) > 100) else (r.error_message or "None")
            print(f"Run ID      : {r.run_id}")
            print(f"Status      : {r.status}")
            print(f"Timeline    : {start_str} -> {end_str}")
            print(f"Metrics     : requested={r.funds_requested}, succeeded={r.funds_succeeded}, rows_inserted={r.rows_inserted}")
            print(f"Error Msg   : {err}")
            print("-" * 90)

if __name__ == "__main__":
    main()
