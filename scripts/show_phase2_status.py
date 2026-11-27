"""
Verification script for Phase 2: inspects database tables and pipeline runs.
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
        print("\n" + "=" * 75)
        print("PHASE 2 DATABASE STATUS")
        print("=" * 75)

        # 1. Funds and Row Counts
        print("\n[A] Funds & NAV History Row Counts:")
        print(f"  {'ID':<4} {'Code':<8} {'Asset Class':<12} {'Min Date':<12} {'Max Date':<12} {'Total Rows':<10} {'Fund Name'}")
        print(f"  {'-'*4} {'-'*8} {'-'*12} {'-'*12} {'-'*12} {'-'*10} {'-'*25}")
        funds_rows = conn.execute(
            text(
                """
                SELECT f.fund_id, f.scheme_code, f.asset_class, f.scheme_name,
                       MIN(nh.nav_date) as min_date,
                       MAX(nh.nav_date) as max_date,
                       COUNT(nh.nav_date) as row_count
                FROM funds f
                LEFT JOIN nav_history nh ON f.fund_id = nh.fund_id
                GROUP BY f.fund_id, f.scheme_code, f.asset_class, f.scheme_name
                ORDER BY f.fund_id;
                """
            )
        ).fetchall()
        for r in funds_rows:
            min_d = str(r.min_date) if r.min_date else "None"
            max_d = str(r.max_date) if r.max_date else "None"
            print(f"  {r.fund_id:<4} {r.scheme_code:<8} {r.asset_class:<12} {min_d:<12} {max_d:<12} {r.row_count:<10} {r.scheme_name[:25]}")

        # 2. Portfolio Allocations
        print("\n[B] Portfolio Allocations Check:")
        allocs = conn.execute(
            text(
                """
                SELECT p.name as portfolio, f.scheme_code, f.asset_class, pa.target_weight
                FROM portfolio_allocations pa
                JOIN portfolios p ON pa.portfolio_id = p.portfolio_id
                JOIN funds f ON pa.fund_id = f.fund_id
                ORDER BY p.portfolio_id, f.fund_id;
                """
            )
        ).fetchall()
        print(f"  {'Portfolio':<14} {'Code':<8} {'Asset Class':<12} {'Weight':<8}")
        print(f"  {'-'*14} {'-'*8} {'-'*12} {'-'*8}")
        for a in allocs:
            print(f"  {a.portfolio:<14} {a.scheme_code:<8} {a.asset_class:<12} {a.target_weight:<8}")

        # 3. Pipeline Runs History
        print("\n[C] Pipeline Runs Log (pipeline_runs):")
        runs = conn.execute(
            text(
                """
                SELECT run_id, started_at, finished_at, status,
                       funds_requested, funds_succeeded, rows_inserted
                FROM pipeline_runs
                ORDER BY run_id;
                """
            )
        ).fetchall()
        print(f"  {'Run ID':<8} {'Status':<10} {'Requested':<10} {'Succeeded':<10} {'Rows Inserted':<14} {'Started At'}")
        print(f"  {'-'*8} {'-'*10} {'-'*10} {'-'*10} {'-'*14} {'-'*25}")
        for run in runs:
            started = run.started_at.strftime("%Y-%m-%d %H:%M:%S") if run.started_at else "N/A"
            print(f"  {run.run_id:<8} {run.status:<10} {run.funds_requested:<10} {run.funds_succeeded:<10} {run.rows_inserted:<14} {started}")
        print()

if __name__ == "__main__":
    main()
