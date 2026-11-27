"""
Calculates exact real numbers for Debt vs Gold row counts,
missing business days, and window breakdown.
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
        print("\n" + "=" * 80)
        print("REAL-DATA ANALYSIS: DEBT VS GOLD ROW DIFFERENCE & BUSINESS DAYS")
        print("=" * 80)

        # 1. Total row count across entire history
        total_rows = conn.execute(
            text(
                """
                SELECT f.fund_id, f.scheme_code, f.asset_class, f.scheme_name,
                       MIN(nh.nav_date) as start_date, MAX(nh.nav_date) as end_date,
                       COUNT(nh.nav_date) as total_rows
                FROM funds f
                JOIN nav_history nh ON f.fund_id = nh.fund_id
                GROUP BY f.fund_id, f.scheme_code, f.asset_class, f.scheme_name
                ORDER BY f.fund_id;
                """
            )
        ).fetchall()

        print("\n[A] Full History (from fund inception to latest date):")
        for r in total_rows:
            print(f"  - [{r.scheme_code}] {r.scheme_name} ({r.asset_class}): {r.total_rows} rows ({r.start_date} to {r.end_date})")

        # 2. Rows strictly INSIDE the analysis window (2019-09-11 to 2026-11-09)
        window_rows = conn.execute(
            text(
                """
                SELECT f.fund_id, f.scheme_code, f.asset_class, f.scheme_name, COUNT(nh.nav_date) as window_rows
                FROM funds f
                JOIN nav_history nh ON f.fund_id = nh.fund_id
                WHERE nh.nav_date >= '2019-09-11' AND nh.nav_date <= '2026-11-09'
                GROUP BY f.fund_id, f.scheme_code, f.asset_class, f.scheme_name
                ORDER BY f.fund_id;
                """
            )
        ).fetchall()

        print("\n[B] Common Analysis Window (2019-09-11 to 2026-11-09):")
        for r in window_rows:
            print(f"  - [{r.scheme_code}] {r.scheme_name}: {r.window_rows} rows")

        # 3. Calendar business days (Mon-Fri) in the analysis window
        bday_stats = conn.execute(
            text(
                """
                WITH bdays AS (
                    SELECT CAST(d AS DATE) as bdate
                    FROM generate_series(DATE '2019-09-11', DATE '2026-11-09', interval '1 day') d
                    WHERE EXTRACT(ISODOW FROM d) <= 5
                )
                SELECT
                    (SELECT COUNT(*) FROM bdays) as total_calendar_bdays,
                    f.fund_id, f.scheme_code, f.scheme_name,
                    COUNT(b.bdate) as missing_bdays
                FROM funds f
                CROSS JOIN bdays b
                LEFT JOIN nav_history nh ON f.fund_id = nh.fund_id AND nh.nav_date = b.bdate
                WHERE nh.nav_date IS NULL
                GROUP BY f.fund_id, f.scheme_code, f.scheme_name
                ORDER BY f.fund_id;
                """
            )
        ).fetchall()

        total_bdays = bday_stats[0].total_calendar_bdays if bday_stats else 0
        print(f"\n[C] Missing Business Days in Window (out of {total_bdays} total Mon-Fri calendar days):")
        for r in bday_stats:
            active_bdays = total_bdays - r.missing_bdays
            print(f"  - [{r.scheme_code}] {r.scheme_name}: missing {r.missing_bdays} business days (active: {active_bdays} trading days)")

        # 4. Dates where Gold had a NAV but Corporate Bond did not (inside the window)
        gold_not_debt = conn.execute(
            text(
                """
                SELECT g.nav_date, g.nav as gold_nav
                FROM nav_history g
                JOIN funds fg ON g.fund_id = fg.fund_id AND fg.scheme_code = 119132
                LEFT JOIN nav_history d ON g.nav_date = d.nav_date AND d.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 118987)
                WHERE g.nav_date >= '2019-09-11' AND d.nav_date IS NULL
                ORDER BY g.nav_date;
                """
            )
        ).fetchall()

        print(f"\n[D] Days in analysis window where Gold had NAV but Debt did not: {len(gold_not_debt)} days")
        for g in gold_not_debt[:10]:
            print(f"      - {g.nav_date} (Gold NAV: {g.gold_nav})")
        if len(gold_not_debt) > 10:
            print(f"      ... and {len(gold_not_debt) - 10} more.")

        # 5. Dates where Debt had a NAV but Gold did not
        debt_not_gold = conn.execute(
            text(
                """
                SELECT d.nav_date, d.nav as debt_nav
                FROM nav_history d
                JOIN funds fd ON d.fund_id = fd.fund_id AND fd.scheme_code = 118987
                LEFT JOIN nav_history g ON d.nav_date = g.nav_date AND g.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 119132)
                WHERE d.nav_date >= '2019-09-11' AND g.nav_date IS NULL
                ORDER BY d.nav_date;
                """
            )
        ).fetchall()

        print(f"\n[E] Days in analysis window where Debt had NAV but Gold did not: {len(debt_not_gold)} days")
        for d in debt_not_gold:
            print(f"      - {d.nav_date} (Debt NAV: {d.debt_nav})")
        print()

if __name__ == "__main__":
    main()
