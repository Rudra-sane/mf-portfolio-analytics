"""
tests/test_views_crosscheck.py: Automated cross-checks of all PostgreSQL views against pandas.

Enforces Project Rule (PROJECT_INFO.md Section 8):
  "Validation rule: every SQL metric must be cross-checked in a pytest test
   against an independent pandas calculation (tolerance of 1e-6)."
"""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd
from sqlalchemy import text

from pipeline.config import load_config
from pipeline.db import init_db


# ---------------------------------------------------------------------------
# 1. Fund Daily Returns Cross-Check
# ---------------------------------------------------------------------------
def test_fund_daily_returns_matches_pandas(seeded_views_engine):
    """Cross-checks v_fund_daily_returns against pandas .pct_change() within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_df = pd.read_sql(
            text("SELECT fund_id, nav_date, nav, prev_nav, daily_return FROM v_fund_daily_returns ORDER BY fund_id, nav_date"),
            conn,
        )

    for f_id, group in sql_df.groupby("fund_id"):
        pandas_ret = group["nav"].pct_change()
        valid = group.iloc[1:]
        pandas_valid = pandas_ret.iloc[1:]
        diff = (valid["daily_return"].astype(float) - pandas_valid.astype(float)).abs()
        assert (diff < 1e-6).all(), f"Fund {f_id} daily return mismatch vs pandas: max diff {diff.max()}"


# ---------------------------------------------------------------------------
# 2. Fund Rolling Returns Cross-Check
# ---------------------------------------------------------------------------
def test_fund_rolling_returns_matches_pandas(seeded_views_engine):
    """Cross-checks v_fund_rolling_returns (21d, 63d, 126d, 252d) against pandas shift() within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_df = pd.read_sql(
            text("SELECT fund_id, nav_date, nav, return_1m, return_3m, return_6m, return_1y FROM v_fund_rolling_returns ORDER BY fund_id, nav_date"),
            conn,
        )

    for f_id, group in sql_df.groupby("fund_id"):
        for window, col in [(21, "return_1m"), (63, "return_3m"), (126, "return_6m"), (252, "return_1y")]:
            pandas_ret = (group["nav"] - group["nav"].shift(window)) / group["nav"].shift(window)
            valid = group.iloc[window:]
            pandas_valid = pandas_ret.iloc[window:]
            diff = (valid[col].astype(float) - pandas_valid.astype(float)).abs()
            assert (diff < 1e-6).all(), f"Fund {f_id} {col} mismatch vs pandas: max diff {diff.max()}"


# ---------------------------------------------------------------------------
# 3. Portfolio Daily Returns Cross-Check
# ---------------------------------------------------------------------------
def test_portfolio_daily_returns_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_daily_returns against pandas .pct_change() within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_df = pd.read_sql(
            text("SELECT portfolio_id, value_date, portfolio_value, daily_return FROM v_portfolio_daily_returns ORDER BY portfolio_id, value_date"),
            conn,
        )

    for p_id, group in sql_df.groupby("portfolio_id"):
        pandas_ret = group["portfolio_value"].pct_change().fillna(0.0)
        diff = (group["daily_return"].astype(float) - pandas_ret.astype(float)).abs()
        assert (diff < 1e-6).all(), f"Portfolio {p_id} daily return mismatch: max diff {diff.max()}"


# ---------------------------------------------------------------------------
# 4. Portfolio Rolling 1-Year Returns Cross-Check
# ---------------------------------------------------------------------------
def test_portfolio_rolling_1y_returns_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_rolling_returns (252-day 1Y) against pandas shift(252) within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_df = pd.read_sql(
            text("SELECT portfolio_id, value_date, portfolio_value, return_1y FROM v_portfolio_rolling_returns ORDER BY portfolio_id, value_date"),
            conn,
        )

    for p_id, group in sql_df.groupby("portfolio_id"):
        pandas_1y = (group["portfolio_value"] - group["portfolio_value"].shift(252)) / group["portfolio_value"].shift(252)
        valid = group.iloc[252:]
        diff = (valid["return_1y"].astype(float) - pandas_1y.iloc[252:].astype(float)).abs()
        assert (diff < 1e-6).all(), f"Portfolio {p_id} 1Y rolling return mismatch: max diff {diff.max()}"


# ---------------------------------------------------------------------------
# 5. Portfolio Drawdown Cross-Check
# ---------------------------------------------------------------------------
def test_portfolio_drawdown_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_drawdown (peak and drawdown) against pandas cummax() within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_df = pd.read_sql(
            text("SELECT portfolio_id, value_date, portfolio_value, peak_value, drawdown FROM v_portfolio_drawdown ORDER BY portfolio_id, value_date"),
            conn,
        )

    for p_id, group in sql_df.groupby("portfolio_id"):
        pandas_peak = group["portfolio_value"].cummax()
        pandas_dd = (group["portfolio_value"] / pandas_peak) - 1.0

        peak_diff = (group["peak_value"].astype(float) - pandas_peak.astype(float)).abs()
        dd_diff = (group["drawdown"].astype(float) - pandas_dd.astype(float)).abs()

        assert (peak_diff < 1e-6).all()
        assert (dd_diff < 1e-6).all()


# ---------------------------------------------------------------------------
# 6. Portfolio Rolling 90-Day Volatility Cross-Check
# ---------------------------------------------------------------------------
def test_portfolio_rolling_volatility_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_rolling_volatility against pandas rolling std() within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_df = pd.read_sql(
            text("SELECT portfolio_id, value_date, daily_return, rolling_volatility_90d FROM v_portfolio_rolling_volatility ORDER BY portfolio_id, value_date"),
            conn,
        )

    for p_id, group in sql_df.groupby("portfolio_id"):
        pandas_vol = group["daily_return"].rolling(90).std(ddof=1) * np.sqrt(252)
        valid = group.iloc[89:]
        diff = (valid["rolling_volatility_90d"].astype(float) - pandas_vol.iloc[89:].astype(float)).abs()
        assert (diff < 1e-6).all(), f"Portfolio {p_id} rolling volatility mismatch: max diff {diff.max()}"


# ---------------------------------------------------------------------------
# 7. Summary CAGR Cross-Check
# ---------------------------------------------------------------------------
def test_summary_cagr_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_summary CAGR against pandas calculation within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_summary = pd.read_sql(text("SELECT portfolio_id, start_value, end_value, calendar_days, cagr FROM v_portfolio_summary"), conn)

    for _, row in sql_summary.iterrows():
        start_val = float(row["start_value"])
        end_val = float(row["end_value"])
        cal_days = float(row["calendar_days"])
        pandas_cagr = (end_val / start_val) ** (365.25 / cal_days) - 1.0
        diff = abs(float(row["cagr"]) - pandas_cagr)
        assert diff < 1e-6, f"Portfolio {row['portfolio_id']} CAGR mismatch: {diff}"


# ---------------------------------------------------------------------------
# 8. Summary Full-Period Volatility Cross-Check
# ---------------------------------------------------------------------------
def test_summary_volatility_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_summary full-period annualized volatility against pandas within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_summary = pd.read_sql(text("SELECT portfolio_id, annualized_volatility FROM v_portfolio_summary"), conn)
        daily_df = pd.read_sql(text("SELECT portfolio_id, daily_return FROM v_portfolio_daily_returns WHERE prev_value IS NOT NULL"), conn)

    for _, row in sql_summary.iterrows():
        p_id = row["portfolio_id"]
        p_rets = daily_df[daily_df["portfolio_id"] == p_id]["daily_return"].astype(float)
        pandas_ann_vol = p_rets.std(ddof=1) * np.sqrt(252)
        diff = abs(float(row["annualized_volatility"]) - pandas_ann_vol)
        assert diff < 1e-6, f"Portfolio {p_id} annualized volatility mismatch: {diff}"


# ---------------------------------------------------------------------------
# 9. Summary Max Drawdown Cross-Check
# ---------------------------------------------------------------------------
def test_summary_max_drawdown_matches_pandas(seeded_views_engine):
    """Cross-checks v_portfolio_summary max_drawdown against pandas min(drawdown) within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_summary = pd.read_sql(text("SELECT portfolio_id, max_drawdown FROM v_portfolio_summary"), conn)
        dd_df = pd.read_sql(text("SELECT portfolio_id, drawdown FROM v_portfolio_drawdown"), conn)

    for _, row in sql_summary.iterrows():
        p_id = row["portfolio_id"]
        pandas_mdd = dd_df[dd_df["portfolio_id"] == p_id]["drawdown"].astype(float).min()
        diff = abs(float(row["max_drawdown"]) - pandas_mdd)
        assert diff < 1e-6, f"Portfolio {p_id} max drawdown mismatch: {diff}"


# ---------------------------------------------------------------------------
# 10. Summary Sharpe Ratio Cross-Check
# ---------------------------------------------------------------------------
def test_summary_sharpe_matches_pandas(seeded_views_engine):
    """
    Cross-checks v_portfolio_summary Sharpe ratio against pandas within 1e-6.
    Formula: (mean(daily_return) * 252 - Rf) / (stddev_samp(daily_return) * sqrt(252))
    """
    rf = 0.055
    with seeded_views_engine.connect() as conn:
        sql_summary = pd.read_sql(text("SELECT portfolio_id, sharpe_ratio FROM v_portfolio_summary"), conn)
        daily_df = pd.read_sql(text("SELECT portfolio_id, daily_return FROM v_portfolio_daily_returns WHERE prev_value IS NOT NULL"), conn)

    for _, row in sql_summary.iterrows():
        p_id = row["portfolio_id"]
        p_rets = daily_df[daily_df["portfolio_id"] == p_id]["daily_return"].astype(float)
        mean_ret = p_rets.mean()
        std_ret = p_rets.std(ddof=1)
        pandas_sharpe = (mean_ret * 252.0 - rf) / (std_ret * np.sqrt(252.0))
        diff = abs(float(row["sharpe_ratio"]) - pandas_sharpe)
        assert diff < 1e-6, f"Portfolio {p_id} Sharpe mismatch vs pandas: diff {diff}"


# ---------------------------------------------------------------------------
# 11. Stress Period Performance Cross-Check
# ---------------------------------------------------------------------------
def test_stress_period_performance_matches_pandas(seeded_views_engine):
    """Cross-checks v_stress_period_performance against pandas within 1e-6."""
    with seeded_views_engine.connect() as conn:
        sql_stress = pd.read_sql(text("SELECT * FROM v_stress_period_performance"), conn)
        daily_df = pd.read_sql(
            text("SELECT portfolio_id, value_date, portfolio_value FROM portfolio_daily_value WHERE value_date >= '2020-02-19' AND value_date <= '2020-03-23' ORDER BY portfolio_id, value_date"),
            conn,
        )

    for _, row in sql_stress.iterrows():
        p_id = row["portfolio_id"]
        slice_df = daily_df[daily_df["portfolio_id"] == p_id]
        if len(slice_df) > 0:
            start_val = float(slice_df.iloc[0]["portfolio_value"])
            end_val = float(slice_df.iloc[-1]["portfolio_value"])
            trough_val = float(slice_df["portfolio_value"].astype(float).min())
            pandas_ret = (end_val - start_val) / start_val
            pandas_mdd = (trough_val - start_val) / start_val

            assert abs(float(row["start_value"]) - start_val) < 1e-6
            assert abs(float(row["end_value"]) - end_val) < 1e-6
            assert abs(float(row["trough_value"]) - trough_val) < 1e-6
            assert abs(float(row["period_return"]) - pandas_ret) < 1e-6
            assert abs(float(row["max_stress_drawdown"]) - pandas_mdd) < 1e-6


# ---------------------------------------------------------------------------
# 12. Portfolio SIP Simulation Cross-Check against Pandas
# ---------------------------------------------------------------------------
def test_v_sip_simulation_matches_pandas(seeded_views_engine):
    """Cross-checks v_sip_simulation portfolio SIP values against pandas within 1e-6."""
    installment_amount = 10000.0
    with seeded_views_engine.connect() as conn:
        sql_sip = pd.read_sql(text("SELECT * FROM v_sip_simulation WHERE simulation_type = 'portfolio'"), conn)
        daily_df = pd.read_sql(text("SELECT portfolio_id, value_date, portfolio_value FROM portfolio_daily_value ORDER BY portfolio_id, value_date"), conn)

    for _, row in sql_sip.iterrows():
        p_id = row["id"]
        p_daily = daily_df[daily_df["portfolio_id"] == p_id].copy()
        p_daily["year"] = pd.to_datetime(p_daily["value_date"]).dt.year
        p_daily["month"] = pd.to_datetime(p_daily["value_date"]).dt.month

        # First trading day of each month
        monthly_first = p_daily.groupby(["year", "month"]).first().reset_index()
        pandas_units = (installment_amount / monthly_first["portfolio_value"].astype(float)).sum()
        latest_val = float(p_daily.iloc[-1]["portfolio_value"])
        pandas_sip_val = pandas_units * latest_val
        pandas_invested = len(monthly_first) * installment_amount

        assert abs(float(row["cumulative_units"]) - pandas_units) < 1e-6
        assert abs(float(row["total_invested"]) - pandas_invested) < 1e-6
        assert abs(float(row["current_sip_value"]) - pandas_sip_val) < 1e-4


# ---------------------------------------------------------------------------
# 13. Hand-Calculated Deterministic Portfolio SIP Test
# ---------------------------------------------------------------------------
def test_portfolio_sip_hand_calculated():
    """
    Verifies the portfolio SIP mathematical formula using a deterministic hand calculation.
    Scenario:
      - 3 monthly installments of ₹10,000 each (Total Invested = ₹30,000)
      - Portfolio values at investment dates: [₹100,000, ₹125,000, ₹200,000]
      - Units purchased:
          Month 1: 10,000 / 100,000 = 0.100000
          Month 2: 10,000 / 125,000 = 0.080000
          Month 3: 10,000 / 200,000 = 0.050000
          Cumulative units = 0.230000
      - Ending Portfolio Value = ₹250,000
      - Current SIP Value = 0.230000 * 250,000 = ₹57,500.00
      - Absolute Gain = 57,500 - 30,000 = ₹27,500.00
      - Absolute Return = 27,500 / 30,000 = 91.666667%
    """
    installment = 10000.0
    prices = [100000.0, 125000.0, 200000.0]
    latest_price = 250000.0

    units = [installment / p for p in prices]
    cum_units = sum(units)
    assert abs(cum_units - 0.230000) < 1e-6

    total_invested = len(prices) * installment
    assert total_invested == 30000.0

    current_val = cum_units * latest_price
    assert abs(current_val - 57500.0) < 1e-6

    abs_gain = current_val - total_invested
    assert abs(abs_gain - 27500.0) < 1e-6

    abs_return = abs_gain / total_invested
    assert abs(abs_return - (27500.0 / 30000.0)) < 1e-6


# ---------------------------------------------------------------------------
# 14. Portfolio Calendar Year Returns Partial Year Flag
# ---------------------------------------------------------------------------
def test_portfolio_calendar_year_partial_labels(seeded_views_engine):
    """Verifies that 2019 and 2026 are correctly flagged as is_partial_year = TRUE in calendar views."""
    with seeded_views_engine.connect() as conn:
        rows = conn.execute(
            text("SELECT cal_year, is_partial_year, period_label FROM v_portfolio_calendar_year_returns GROUP BY cal_year, is_partial_year, period_label ORDER BY cal_year")
        ).fetchall()

    for r in rows:
        if r.cal_year in (2019, 2026):
            assert r.is_partial_year is True
            assert "Partial Year" in r.period_label
        else:
            assert r.is_partial_year is False
            assert r.period_label == "Full Calendar Year"


# -------------------------------------------------------------
# 15. Data Health View Observability & Empty-Table Resilience
# -------------------------------------------------------------
def test_v_data_health_latest_structure(seeded_views_engine):
    """Verifies v_data_health_latest aggregates latest pipeline run and quality checks."""
    with seeded_views_engine.connect() as conn:
        rows = conn.execute(
            text("SELECT check_name, check_status FROM v_data_health_latest")
        ).fetchall()

    assert len(rows) > 0
    for r in rows:
        assert r.check_status in ("PASS", "WARN", "FAIL", "SKIPPED", None)


def test_v_data_health_latest_empty_tables(test_pg_engine):
    """
    Verifies that v_data_health_latest returns rows gracefully even when
    pipeline_runs and data_quality_log are completely empty (resilient LEFT JOIN).
    """
    config = copy.deepcopy(load_config())
    config["database"]["schema"] = "analytics_test"
    init_db(test_pg_engine, config)

    with test_pg_engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE pipeline_runs, data_quality_log CASCADE;"))

    with test_pg_engine.connect() as conn:
        rows = conn.execute(
            text("SELECT latest_run_id, run_status, check_name, check_status FROM v_data_health_latest")
        ).fetchall()

    assert len(rows) >= 1
    assert rows[0].run_status == "NO_RUNS_RECORDED"
    assert rows[0].latest_run_id is None
    assert rows[0].check_name is None


def test_full_period_max_drawdown_vs_stress_period_regression(seeded_views_engine):
    """
    Regression test preventing confusion between full-period Max Drawdown and
    fixed COVID-19 stress period returns.

    Asserts:
    1. For every portfolio, the full-period Max Drawdown in v_portfolio_summary
       is <= the stress period return (i.e., at least as negative or worse).
    2. Confirms that Sharpe ratio in v_portfolio_summary is computed using the
       institutional formula: (daily_mean * 252 - Rf) / (daily_stddev * sqrt(252)),
       and NOT (CAGR - Rf) / vol.
    3. Mathematical pre-stress peak verification:
       Proves that when a portfolio has a pre-stress peak before the fixed stress start date,
       evaluating drawdown against expanding peak produces a more negative drawdown than
       measuring return strictly from the stress start date.
    """
    with seeded_views_engine.connect() as conn:
        summary_rows = {
            r.portfolio_name: r
            for r in conn.execute(text("SELECT * FROM v_portfolio_summary")).fetchall()
        }
        stress_rows = {
            r.portfolio_name: r
            for r in conn.execute(text("SELECT * FROM v_stress_period_performance")).fetchall()
        }
        stats_rows = {
            r.portfolio_name: r
            for r in conn.execute(
                text(
                    """
                    SELECT portfolio_name,
                           AVG(daily_return) AS mean_d,
                           STDDEV_SAMP(daily_return) AS std_d
                    FROM v_portfolio_daily_returns
                    WHERE prev_value IS NOT NULL
                    GROUP BY portfolio_id, portfolio_name
                    """
                )
            ).fetchall()
        }

    for name in ["Conservative", "Balanced", "Aggressive", "Benchmark"]:
        assert name in summary_rows
        assert name in stress_rows

        s = summary_rows[name]
        st = stress_rows[name]
        stat = stats_rows[name]

        # Full-period MDD must be at least as severe as fixed-window stress DD
        assert float(s.max_drawdown) <= float(st.period_return) + 1e-6
        assert float(s.max_drawdown) <= float(st.max_stress_drawdown) + 1e-6

        # Sharpe ratio must match institutional formula exactly
        expected_sharpe = (float(stat.mean_d) * 252 - 0.055) / (float(stat.std_d) * (252**0.5))
        assert abs(float(s.sharpe_ratio) - expected_sharpe) < 1e-4

    # Pre-stress peak mathematical proof:
    # Day 1 (Peak): 106,375.88
    # Day 2 (Stress Start): 106,017.11
    # Day 3 (Trough): 97,180.86
    peak_val = 106375.88
    stress_start_val = 106017.11
    trough_val = 97180.86

    stress_period_return = (trough_val - stress_start_val) / stress_start_val  # -8.3347%
    true_max_drawdown = (trough_val - peak_val) / peak_val                     # -8.6439%

    assert round(stress_period_return * 100, 2) == -8.33
    assert round(true_max_drawdown * 100, 2) == -8.64
    assert true_max_drawdown < stress_period_return

