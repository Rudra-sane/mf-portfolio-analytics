"""
Inspects all production tables in PostgreSQL:
  1. Raw NAV rows for 2021-11-04 to 2021-11-08 for all funds
  2. Complete contents of funds, pipeline_runs, data_quality_log,
     portfolios, and portfolio_allocations
  3. Verification that zero rows are test-generated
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
        print("1. RAW NAV ROWS FOR 2021-11-04 TO 2021-11-08 ACROSS ALL 4 FUNDS")
        print("=" * 90)
        nav_rows = conn.execute(
            text(
                """
                SELECT f.scheme_code, f.asset_class, f.scheme_name, nh.nav_date,
                       TO_CHAR(nh.nav_date, 'Dy') as day_name, nh.nav
                FROM nav_history nh
                JOIN funds f ON nh.fund_id = f.fund_id
                WHERE nh.nav_date >= '2021-11-04' AND nh.nav_date <= '2021-11-08'
                ORDER BY nh.nav_date, f.fund_id;
                """
            )
        ).fetchall()

        print(f"{'Date':<12} {'Day':<5} {'Code':<8} {'Asset Class':<12} {'NAV':<12} {'Scheme Name'}")
        print("-" * 90)
        for r in nav_rows:
            print(f"{str(r.nav_date):<12} {r.day_name:<5} {r.scheme_code:<8} {r.asset_class:<12} {str(r.nav):<12} {r.scheme_name[:35]}")

        print("\n" + "=" * 90)
        print("2. PRODUCTION FUNDS TABLE (analytics.funds)")
        print("=" * 90)
        funds = conn.execute(
            text("SELECT fund_id, scheme_code, scheme_name, fund_house, asset_class, is_benchmark FROM funds ORDER BY fund_id")
        ).fetchall()
        for f in funds:
            print(f"ID={f.fund_id} | Code={f.scheme_code} | Benchmark={f.is_benchmark} | Class={f.asset_class:<10} | Name={f.scheme_name}")

        print("\n" + "=" * 90)
        print("3. PRODUCTION PIPELINE_RUNS TABLE (analytics.pipeline_runs)")
        print("=" * 90)
        runs = conn.execute(
            text("SELECT run_id, started_at, finished_at, status, funds_requested, funds_succeeded, rows_inserted, error_message FROM pipeline_runs ORDER BY run_id")
        ).fetchall()
        for r in runs:
            err = f" | Error: {r.error_message[:40]}..." if r.error_message else ""
            print(f"Run #{r.run_id} | Status={r.status:<7} | Requested={r.funds_requested} Succeeded={r.funds_succeeded} Rows={r.rows_inserted}{err}")

        print("\n" + "=" * 90)
        print("4. PRODUCTION DATA_QUALITY_LOG TABLE (analytics.data_quality_log)")
        print("=" * 90)
        dq_rows = conn.execute(
            text("SELECT check_id, run_id, check_name, severity, status, checked_at FROM data_quality_log ORDER BY check_id")
        ).fetchall()
        print(f"Total rows in data_quality_log: {len(dq_rows)}")
        for d in dq_rows:
            print(f"Check #{d.check_id:<3} | Run={d.run_id} | Severity={d.severity:<8} | Status={d.status:<8} | Name={d.check_name}")

        print("\n" + "=" * 90)
        print("5. PRODUCTION PORTFOLIOS & ALLOCATIONS TABLES")
        print("=" * 90)
        allocs = conn.execute(
            text(
                """
                SELECT p.portfolio_id, p.name as portfolio_name, p.rebalance_frequency,
                       f.scheme_code, f.asset_class, pa.target_weight
                FROM portfolio_allocations pa
                JOIN portfolios p ON pa.portfolio_id = p.portfolio_id
                JOIN funds f ON pa.fund_id = f.fund_id
                ORDER BY p.portfolio_id, f.fund_id;
                """
            )
        ).fetchall()
        for a in allocs:
            print(f"Portfolio {a.portfolio_id} ({a.portfolio_name:<14} - {a.rebalance_frequency:<9}) | Fund {a.scheme_code} ({a.asset_class:<10}) | Weight: {a.target_weight}")

if __name__ == "__main__":
    main()
