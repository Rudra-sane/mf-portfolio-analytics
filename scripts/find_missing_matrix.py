"""
Find exact in-window row counts and the matrix of missing NAV dates across the 1,767-date spine.
Identifies the date where equity funds lack an NAV but Gold has one.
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
        print("PER-FUND IN-WINDOW ROW COUNTS (2019-09-11 to 2026-11-09)")
        print("=" * 90)
        counts = conn.execute(
            text(
                """
                SELECT f.fund_id, f.scheme_code, f.asset_class, f.scheme_name,
                       COUNT(nh.nav_date) as in_window_rows,
                       MIN(nh.nav_date) as min_date,
                       MAX(nh.nav_date) as max_date
                FROM funds f
                JOIN nav_history nh ON f.fund_id = nh.fund_id
                WHERE nh.nav_date >= '2019-09-11' AND nh.nav_date <= '2026-11-09'
                GROUP BY f.fund_id, f.scheme_code, f.asset_class, f.scheme_name
                ORDER BY f.fund_id;
                """
            )
        ).fetchall()

        for c in counts:
            print(f"[{c.scheme_code}] {c.asset_class:<10} | Rows: {c.in_window_rows} | {c.min_date} to {c.max_date} | {c.scheme_name}")

        print("\n" + "=" * 90)
        print("MISSING NAV MATRIX: DATES WHERE AT LEAST ONE FUND HAS NO NAV")
        print("=" * 90)
        # Find all dates in the 1767 union spine where at least one fund is missing
        missing_query = text(
            """
            WITH spine AS (
                SELECT DISTINCT nav_date
                FROM nav_history
                WHERE nav_date >= '2019-09-11' AND nav_date <= '2026-11-09'
            ),
            fund_presence AS (
                SELECT
                    s.nav_date,
                    TO_CHAR(s.nav_date, 'Dy') as day_name,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 120716) THEN 1 ELSE 0 END) as has_large_cap,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 147622) THEN 1 ELSE 0 END) as has_mid_cap,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 118987) THEN 1 ELSE 0 END) as has_debt,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 119132) THEN 1 ELSE 0 END) as has_gold
                FROM spine s
                LEFT JOIN nav_history nh ON s.nav_date = nh.nav_date
                GROUP BY s.nav_date
            )
            SELECT nav_date, day_name, has_large_cap, has_mid_cap, has_debt, has_gold
            FROM fund_presence
            WHERE has_large_cap = 0 OR has_mid_cap = 0 OR has_debt = 0 OR has_gold = 0
            ORDER BY nav_date;
            """
        )
        missing_matrix = conn.execute(missing_query).fetchall()

        print(f"Total dates in spine with missing NAV in >= 1 fund: {len(missing_matrix)}")
        print(f"{'Date':<12} {'Day':<5} {'Nifty 50 (120716)':<18} {'Midcap (147622)':<16} {'Debt (118987)':<14} {'Gold (119132)'}")
        print("-" * 90)
        for m in missing_matrix:
            lc = "YES" if m.has_large_cap else "MISSING"
            mc = "YES" if m.has_mid_cap else "MISSING"
            db = "YES" if m.has_debt else "MISSING"
            gd = "YES" if m.has_gold else "MISSING"
            print(f"{str(m.nav_date):<12} {m.day_name:<5} {lc:<18} {mc:<16} {db:<14} {gd}")

        # Save query to sql/adhoc/
        adhoc_path = PROJECT_ROOT / "sql" / "adhoc" / "02_missing_nav_matrix.sql"
        with adhoc_path.open("w", encoding="utf-8") as f:
            f.write(
                "-- sql/adhoc/02_missing_nav_matrix.sql\n"
                "-- Identifies all dates in the 1767 union spine where at least one fund has no NAV\n"
                "SET search_path TO analytics, public;\n\n"
                + str(missing_query.text)
                + ";\n"
            )
        print(f"\nSaved query to {adhoc_path.name}")

if __name__ == "__main__":
    main()
