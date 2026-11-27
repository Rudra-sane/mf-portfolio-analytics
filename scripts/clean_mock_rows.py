"""
Clean mock test rows from nav_history and test runs from pipeline_runs.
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
    with engine.begin() as conn:
        res = conn.execute(
            text("DELETE FROM nav_history WHERE nav_date = '2026-11-10' AND nav = 100.50000 RETURNING fund_id;")
        )
        deleted = len(res.fetchall())
        print(f"Cleaned {deleted} test mock row(s) from nav_history.")

        # Clean any test runs from pipeline_runs if error_message mentions simulated test
        runs_res = conn.execute(
            text("DELETE FROM pipeline_runs WHERE error_message LIKE '%Simulated API%' RETURNING run_id;")
        )
        deleted_runs = len(runs_res.fetchall())
        if deleted_runs:
            print(f"Cleaned {deleted_runs} test run(s) from pipeline_runs.")

if __name__ == "__main__":
    main()
