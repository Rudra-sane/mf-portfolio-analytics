"""
scripts/run_adhoc_03_05_10.py: Executes adhoc SQL queries 03, 05, and 10 and prints exact results.
Also prints historical verification for 2013-08-19 and 2020-03-23 for query 03 context.
"""
from __future__ import annotations

from pathlib import Path
import sys
import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import load_env
from pipeline.db import create_db_engine

load_env()
engine = create_db_engine()


def run_sql_file(file_path: Path) -> pd.DataFrame:
    with open(file_path, encoding="utf-8") as f:
        raw_sql = f.read()

    # Split statements, strip comments/whitespace, and run SELECT
    statements = [stmt.strip() for stmt in raw_sql.split(";") if stmt.strip()]
    with engine.connect() as conn:
        conn.execute(text("SET search_path TO analytics, public;"))
        for s in statements:
            lines = [ln for ln in s.splitlines() if not ln.strip().startswith("--")]
            clean_s = "\n".join(lines).strip()
            if clean_s.upper().startswith("SELECT") or clean_s.upper().startswith("WITH"):
                return pd.read_sql(text(clean_s), conn)
    return pd.DataFrame()


print("=" * 95)
print("1. QUERY 03: WORST 3-MONTH (63 TRADING DAYS) ROLLING FUND RETURN IN ANALYSIS WINDOW")
print("   File: sql/adhoc/03_worst_3m_fund_return.sql")
print("=" * 95)
df_03 = run_sql_file(ROOT / "sql" / "adhoc" / "03_worst_3m_fund_return.sql")
print(df_03.to_string(index=False))

print("\n" + "=" * 95)
print("1b. EVIDENCE FOR 2020-03-23 (COVID TROUGH DATE) ACROSS ALL 4 FUNDS")
print("=" * 95)
with engine.connect() as conn:
    conn.execute(text("SET search_path TO analytics, public;"))
    df_cov = pd.read_sql(
        text(
            """
            SELECT f.scheme_code, f.asset_class, f.scheme_name,
                   v.nav_date, ROUND(v.nav, 4) AS nav,
                   ROUND((v.return_3m * 100)::numeric, 2) AS return_3m_pct
            FROM v_fund_rolling_returns v
            JOIN funds f ON v.fund_id = f.fund_id
            WHERE v.nav_date = '2020-03-23'
            ORDER BY v.return_3m ASC;
            """
        ),
        conn,
    )
print(df_cov.to_string(index=False))

print("\n" + "=" * 95)
print("1c. EVIDENCE FOR DEBT FUND WORST 3M RETURN ACROSS FULL UNWINDOWED HISTORY (2013-2026)")
print("=" * 95)
with engine.connect() as conn:
    conn.execute(text("SET search_path TO analytics, public;"))
    df_debt_all = pd.read_sql(
        text(
            """
            WITH full_debt AS (
                SELECT nh.nav_date, nh.nav,
                       (nh.nav / LAG(nh.nav, 63) OVER (ORDER BY nh.nav_date) - 1.0) AS ret_3m
                FROM nav_history nh
                JOIN funds f ON nh.fund_id = f.fund_id
                WHERE f.asset_class = 'debt'
            )
            SELECT nav_date, ROUND(nav, 4) AS nav, ROUND((ret_3m * 100)::numeric, 2) AS ret_3m_pct
            FROM full_debt
            WHERE ret_3m IS NOT NULL
            ORDER BY ret_3m ASC
            LIMIT 5;
            """
        ),
        conn,
    )
print(df_debt_all.to_string(index=False))

print("\n" + "=" * 95)
print("2. QUERY 05: PORTFOLIO VALUES ON FY20 FISCAL YEAR-END CLOSE (2020-03-31)")
print("   File: sql/adhoc/05_portfolio_values_fy20_close.sql")
print("=" * 95)
df_05 = run_sql_file(ROOT / "sql" / "adhoc" / "05_portfolio_values_fy20_close.sql")
print(df_05.to_string(index=False))

print("\n" + "=" * 95)
print("3. QUERY 10: ROLLING 1-YEAR (252 TRADING DAYS) OUTPERFORMANCE VS BENCHMARK")
print("   File: sql/adhoc/10_rolling_1y_excess_returns.sql")
print("=" * 95)
df_10 = run_sql_file(ROOT / "sql" / "adhoc" / "10_rolling_1y_excess_returns.sql")
print(df_10.to_string(index=False))
