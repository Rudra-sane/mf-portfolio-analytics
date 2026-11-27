"""
Outputs detailed Phase 4 audit evidence:
  1. Summary per portfolio: row count, first/last date & value, rebalance count.
  2. Conservative rebalance dates (verifying first trading day of Jan/Apr/Jul/Oct).
  3. Benchmark rebalance count (verifying 0).
  4. Year-end portfolio values table (2019 to 2026).
  5. The 31 debt-missing dates (weekday name, grouped by year).
  6. Raw NAV rows for 2021-11-04 to 2021-11-08.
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
        print("\n" + "=" * 95)
        print("1. PORTFOLIO DAILY VALUE SUMMARY (analytics.portfolio_daily_value)")
        print("=" * 95)
        summary = conn.execute(
            text(
                """
                SELECT
                    p.portfolio_id, p.name, p.rebalance_frequency,
                    COUNT(pdv.value_date) as total_days,
                    MIN(pdv.value_date) as first_date,
                    MAX(pdv.value_date) as last_date,
                    (SELECT portfolio_value FROM portfolio_daily_value WHERE portfolio_id = p.portfolio_id AND value_date = MIN(pdv.value_date)) as first_val,
                    (SELECT portfolio_value FROM portfolio_daily_value WHERE portfolio_id = p.portfolio_id AND value_date = MAX(pdv.value_date)) as last_val,
                    SUM(CASE WHEN pdv.is_rebalance_day THEN 1 ELSE 0 END) as rebalance_events
                FROM portfolios p
                JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
                GROUP BY p.portfolio_id, p.name, p.rebalance_frequency
                ORDER BY p.portfolio_id;
                """
            )
        ).fetchall()

        print(f"{'ID':<4} {'Portfolio Name':<16} {'Freq':<11} {'Rows':<6} {'First Date':<12} {'First Value':<14} {'Last Date':<12} {'Last Value':<14} {'Rebalances'}")
        print("-" * 95)
        for s in summary:
            print(f"{s.portfolio_id:<4} {s.name:<16} {s.rebalance_frequency:<11} {s.total_days:<6} {str(s.first_date):<12} ₹{float(s.first_val):<13.2f} {str(s.last_date):<12} ₹{float(s.last_val):<13.2f} {s.rebalance_events}")

        print("\n" + "=" * 95)
        print("2. CONSERVATIVE PORTFOLIO REBALANCE DATES (First Trading Day of Jan / Apr / Jul / Oct)")
        print("=" * 95)
        rebal_dates = conn.execute(
            text(
                """
                SELECT
                    value_date,
                    TO_CHAR(value_date, 'Dy') as day_name,
                    EXTRACT(MONTH FROM value_date)::int as month_num,
                    EXTRACT(YEAR FROM value_date)::int as year_num,
                    portfolio_value
                FROM portfolio_daily_value
                WHERE portfolio_id = (SELECT portfolio_id FROM portfolios WHERE name = 'Conservative')
                  AND is_rebalance_day = TRUE
                ORDER BY value_date;
                """
            )
        ).fetchall()

        print(f"Total Rebalance Events: {len(rebal_dates)}")
        for idx, r in enumerate(rebal_dates, 1):
            q_str = f"Q{(r.month_num - 1) // 3 + 1}"
            print(f"  #{idx:<2} | {str(r.value_date)} ({r.day_name}) | Year {r.year_num} {q_str} (Month {r.month_num:02d}) | Value: ₹{float(r.portfolio_value):,.2f}")

        print("\n" + "=" * 95)
        print("3. BENCHMARK REBALANCE COUNT (Buy & Hold)")
        print("=" * 95)
        bmk_rebals = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM portfolio_daily_value
                WHERE portfolio_id = (SELECT portfolio_id FROM portfolios WHERE name = 'Benchmark')
                  AND is_rebalance_day = TRUE;
                """
            )
        ).scalar()
        print(f"Benchmark Rebalance Count: {bmk_rebals} (Expected: 0)")

        print("\n" + "=" * 95)
        print("4. YEAR-END PORTFOLIO VALUES TABLE (Calendar Year Close)")
        print("=" * 95)
        year_ends = conn.execute(
            text(
                """
                WITH yearly_ranked AS (
                    SELECT
                        p.name as portfolio_name,
                        EXTRACT(YEAR FROM pdv.value_date)::int as cal_year,
                        pdv.value_date,
                        pdv.portfolio_value,
                        ROW_NUMBER() OVER (PARTITION BY p.portfolio_id, EXTRACT(YEAR FROM pdv.value_date) ORDER BY pdv.value_date DESC) as rn
                    FROM portfolio_daily_value pdv
                    JOIN portfolios p ON pdv.portfolio_id = p.portfolio_id
                )
                SELECT cal_year, value_date, portfolio_name, portfolio_value
                FROM yearly_ranked
                WHERE rn = 1
                ORDER BY cal_year, portfolio_name;
                """
            )
        ).fetchall()

        # Pivot in python for clean display
        years = sorted(list({r.cal_year for r in year_ends}))
        val_map: dict[tuple[int, str], tuple[str, float]] = {}
        for r in year_ends:
            val_map[(r.cal_year, r.portfolio_name)] = (str(r.value_date), float(r.portfolio_value))

        print(f"{'Year':<6} {'Close Date':<12} {'Conservative':<16} {'Balanced':<16} {'Aggressive':<16} {'Benchmark':<16}")
        print("-" * 95)
        for y in years:
            c_dt, c_val = val_map.get((y, "Conservative"), ("N/A", 0.0))
            _, b_val = val_map.get((y, "Balanced"), ("N/A", 0.0))
            _, a_val = val_map.get((y, "Aggressive"), ("N/A", 0.0))
            _, bm_val = val_map.get((y, "Benchmark"), ("N/A", 0.0))
            print(f"{y:<6} {c_dt:<12} ₹{c_val:<15,.2f} ₹{b_val:<15,.2f} ₹{a_val:<15,.2f} ₹{bm_val:<15,.2f}")

        print("\n" + "=" * 95)
        print("5. THE 31 DEBT-MISSING DATES IN ANALYSIS WINDOW (Grouped by Year)")
        print("=" * 95)
        debt_gaps = conn.execute(
            text(
                """
                SELECT
                    g.nav_date,
                    TO_CHAR(g.nav_date, 'Day') as day_name,
                    EXTRACT(YEAR FROM g.nav_date)::int as yr,
                    g.nav as gold_nav
                FROM nav_history g
                JOIN funds fg ON g.fund_id = fg.fund_id AND fg.scheme_code = 119132
                LEFT JOIN nav_history d ON g.nav_date = d.nav_date AND d.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 118987)
                WHERE g.nav_date >= '2019-09-11' AND g.nav_date <= '2026-11-09'
                  AND d.nav_date IS NULL
                ORDER BY g.nav_date;
                """
            )
        ).fetchall()

        print(f"Total dates where Gold traded but Debt had no NAV: {len(debt_gaps)}")
        current_yr = None
        for g in debt_gaps:
            if g.yr != current_yr:
                current_yr = g.yr
                print(f"\n  --- Year {current_yr} ---")
            print(f"    - {str(g.nav_date)} ({g.day_name.strip()}): Gold NAV = ₹{float(g.gold_nav):.4f} | Debt NAV = NULL (forward-filled)")

        print("\n" + "=" * 95)
        print("6. RAW NAV ROWS FOR 2021-11-04 TO 2021-11-08 (Diwali Window)")
        print("=" * 95)
        diwali_rows = conn.execute(
            text(
                """
                SELECT nh.nav_date, TO_CHAR(nh.nav_date, 'Dy') as day_name,
                       f.scheme_code, f.asset_class, nh.nav, f.scheme_name
                FROM nav_history nh
                JOIN funds f ON nh.fund_id = f.fund_id
                WHERE nh.nav_date >= '2021-11-04' AND nh.nav_date <= '2021-11-08'
                ORDER BY nh.nav_date, f.fund_id;
                """
            )
        ).fetchall()

        if diwali_rows:
            for r in diwali_rows:
                print(f"  {str(r.nav_date)} ({r.day_name}) | Code {r.scheme_code:<8} ({r.asset_class:<10}) | NAV: ₹{float(r.nav):.6f} | {r.scheme_name[:40]}")
        else:
            print("  No NAV rows found in nav_history between 2021-11-04 and 2021-11-08.")
        print()

if __name__ == "__main__":
    main()
