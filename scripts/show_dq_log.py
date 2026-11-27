"""
Inspect data_quality_log table entries.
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
        print("\n" + "=" * 90)
        print("LATEST DATA QUALITY LOG (data_quality_log)")
        print("=" * 90)
        logs = conn.execute(
            text(
                """
                SELECT check_id, run_id, check_name, severity, status, checked_at, details
                FROM data_quality_log
                ORDER BY check_id DESC
                LIMIT 9;
                """
            )
        ).fetchall()

        print(f"  {'ID':<5} {'Run':<5} {'Check Name':<32} {'Severity':<10} {'Status':<8} {'Checked At'}")
        print(f"  {'-'*5} {'-'*5} {'-'*32} {'-'*10} {'-'*8} {'-'*20}")
        for entry in reversed(logs):
            t = entry.checked_at.strftime("%Y-%m-%d %H:%M:%S") if entry.checked_at else "N/A"
            print(f"  {entry.check_id:<5} {str(entry.run_id):<5} {entry.check_name:<32} {entry.severity:<10} {entry.status:<8} {t}")
        print()

if __name__ == "__main__":
    main()
