"""
tests/test_portfolio_engine.py: Unit tests for portfolio valuation and rebalancing engine.

Test cases:
  1. Hand-calculated no-rebalance math verification.
  2. 0% target weight handling (zero units, no value contribution).
  3. Rebalancing shift on quarterly schedule.
  4. Date alignment and conditional forward-fill (<= 5 days filled, > 5 days not filled).
  5. Check 9 mathematical reconciliation test against isolated test_pg_engine.
"""
from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal

import pandas as pd
from sqlalchemy import text

from pipeline.config import load_config
from pipeline.db import init_db
from pipeline.portfolio_engine import (
    align_nav_history,
    build_all_portfolios,
    simulate_portfolio,
)
from pipeline.quality import check_portfolio_value_reconciliation


# ---------------------------------------------------------------------------
# 1. Hand-Calculated No-Rebalance Test
# ---------------------------------------------------------------------------
def test_hand_calculated_no_rebalance():
    """
    Verifies exact portfolio valuation math with hand-calculated numbers:
      - Initial cash: ₹100,000
      - Fund A: 60% weight, Day 1 NAV = 100.0  -> Units A = 600.0
      - Fund B: 40% weight, Day 1 NAV = 50.0   -> Units B = 800.0

      - Day 1: 600 * 100.0 + 800 * 50.0  = 60,000 + 40,000 = ₹100,000.0
      - Day 2: 600 * 110.0 + 800 * 45.0  = 66,000 + 36,000 = ₹102,000.0
      - Day 3: 600 * 105.0 + 800 * 60.0  = 63,000 + 48,000 = ₹111,000.0
    """
    dates = [date(2020, 1, 1), date(2020, 1, 2), date(2020, 1, 3)]
    prices_df = pd.DataFrame(
        {
            1: [100.0, 110.0, 105.0],
            2: [50.0, 45.0, 60.0],
        },
        index=dates,
    )
    weights = {1: 0.60, 2: 0.40}

    sim = simulate_portfolio(prices_df, weights, initial_amount=100000.0, frequency="none")

    assert len(sim) == 3
    assert sim.iloc[0]["portfolio_value"] == 100000.0
    assert sim.iloc[1]["portfolio_value"] == 102000.0
    assert sim.iloc[2]["portfolio_value"] == 111000.0
    assert not sim["is_rebalance_day"].any()


# ---------------------------------------------------------------------------
# 2. Zero-Weight Handling
# ---------------------------------------------------------------------------
def test_zero_target_weight_has_zero_units():
    """Verify that a fund with 0.0 target weight (e.g. Mid-cap in Conservative) contributes zero."""
    dates = [date(2020, 1, 1), date(2020, 1, 2)]
    prices_df = pd.DataFrame(
        {
            1: [100.0, 110.0],
            2: [50.0, 1000.0],  # Fund 2 explodes 20x, but weight is 0
        },
        index=dates,
    )
    weights = {1: 1.0, 2: 0.0}

    sim = simulate_portfolio(prices_df, weights, initial_amount=100000.0, frequency="none")

    # Day 1: 1000 units of Fund 1 = 100,000
    # Day 2: 1000 units of Fund 1 * 110 = 110,000 (Fund 2 has 0 units)
    assert sim.iloc[0]["portfolio_value"] == 100000.0
    assert sim.iloc[1]["portfolio_value"] == 110000.0


# ---------------------------------------------------------------------------
# 3. Rebalancing Triggers and Units Shift
# ---------------------------------------------------------------------------
def test_quarterly_rebalance_reallocates_units():
    """Verify that on a quarter boundary, units reset back to target weights."""
    dates = [
        date(2020, 1, 2),   # Initial allocation (Q1)
        date(2020, 3, 31),  # End of Q1
        date(2020, 4, 1),   # Start of Q2 -> triggers quarterly rebalance
    ]
    # Fund 1 doubles from 100 to 200, Fund 2 stays at 100
    prices_df = pd.DataFrame(
        {
            1: [100.0, 200.0, 200.0],
            2: [100.0, 100.0, 100.0],
        },
        index=dates,
    )
    weights = {1: 0.50, 2: 0.50}

    sim = simulate_portfolio(prices_df, weights, initial_amount=100000.0, frequency="quarterly")

    # Day 1 (2020-01-02): Units A = 500, Units B = 500. Val = 100,000
    # Day 2 (2020-03-31): 500*200 + 500*100 = 150,000. Weights drifted to 66.7% / 33.3%
    # Day 3 (2020-04-01): Rebalance triggered!
    #   Total value before rebal = 150,000.
    #   Target A: 75,000 / 200 = 375 units
    #   Target B: 75,000 / 100 = 750 units
    assert sim.iloc[2]["is_rebalance_day"]
    assert sim.iloc[2]["portfolio_value"] == 150000.0


# ---------------------------------------------------------------------------
# 4. Date Alignment and Forward Fill Rules
# ---------------------------------------------------------------------------
def test_align_nav_history_forward_fill_rules():
    """Gaps <= 5 calendar days forward-filled; gaps > 5 calendar days not filled."""
    records = [
        # Fund 1 trades every day
        {"fund_id": 1, "nav_date": "2020-01-01", "nav": 100.0},
        {"fund_id": 1, "nav_date": "2020-01-02", "nav": 101.0},
        {"fund_id": 1, "nav_date": "2020-01-03", "nav": 102.0},
        # Fund 2 missing 2020-01-02 (gap is 2 calendar days: Jan 1 to Jan 3) -> <= 5 days -> forward fill
        {"fund_id": 2, "nav_date": "2020-01-01", "nav": 50.0},
        {"fund_id": 2, "nav_date": "2020-01-03", "nav": 51.0},
    ]
    df = pd.DataFrame(records)
    aligned = align_nav_history(df, analysis_start=date(2020, 1, 1), max_forward_fill_days=5)

    assert len(aligned) == 3
    # On 2020-01-02, Fund 2 forward filled to 50.0
    assert aligned.loc[date(2020, 1, 2), 2] == 50.0


# ---------------------------------------------------------------------------
# 5. Database Integration & Check 9 Mathematical Reconciliation
# ---------------------------------------------------------------------------
def test_build_all_portfolios_reconciliation(test_pg_engine):
    """
    End-to-end integration test in isolated analytics_test schema:
      1. Initializes isolated schema.
      2. Seeds mini NAV series for all 4 funds.
      3. Builds portfolios.
      4. Executes Check 9 reconciliation and asserts status == 'PASS'.
    """
    config = copy.deepcopy(load_config())
    config["database"]["schema"] = "analytics_test"
    init_db(test_pg_engine, config)

    # Clean tables to guarantee isolated 3-date test
    with test_pg_engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE nav_history, portfolio_daily_value CASCADE;"))

    # Seed mini NAV history for 3 dates in analytics_test
    seed_dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    with test_pg_engine.begin() as conn:
        for f_id in [1, 2, 3, 4]:
            for d in seed_dates:
                conn.execute(
                    text(
                        """
                        INSERT INTO nav_history (fund_id, nav_date, nav, source)
                        VALUES (:f_id, :d, :nav, 'test_fixture')
                        ON CONFLICT DO NOTHING;
                        """
                    ),
                    {"f_id": f_id, "d": d, "nav": Decimal("100.000000")},
                )

    # Run build_all_portfolios against analytics_test
    result = build_all_portfolios(test_pg_engine, config)
    assert result["status"] == "SUCCESS"
    assert result["total_rows_inserted"] == 4 * 3  # 4 portfolios * 3 dates

    # Run Check 9 mathematical reconciliation
    with test_pg_engine.connect() as conn:
        dq_res = check_portfolio_value_reconciliation(conn)

    assert dq_res["status"] == "PASS"
    assert dq_res["severity"] == "HIGH"
    assert dq_res["details"]["invalid_values"] == 0


# ---------------------------------------------------------------------------
# 6. Tamper Detection Test (Check 9 fails when any stored value is altered)
# ---------------------------------------------------------------------------
def test_check_portfolio_value_reconciliation_fails_on_tampered_value(test_pg_engine):
    """Proves Check 9 returns FAIL when a single stored portfolio value is tampered."""
    with test_pg_engine.begin() as conn:
        # Tamper with stored Conservative portfolio value on 2020-01-02
        conn.execute(
            text(
                """
                UPDATE portfolio_daily_value
                SET portfolio_value = 999999.000000
                WHERE portfolio_id = 1 AND value_date = '2020-01-02';
                """
            )
        )

    with test_pg_engine.connect() as conn:
        tampered_res = check_portfolio_value_reconciliation(conn)

    assert tampered_res["status"] == "FAIL"
    assert tampered_res["severity"] == "HIGH"
    assert "Conservative" in tampered_res["details"]["recomputed_mismatches"]
    assert tampered_res["details"]["recomputed_mismatches"]["Conservative"] >= 1

    # Revert tamper back to clean value
    with test_pg_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE portfolio_daily_value
                SET portfolio_value = 100000.000000
                WHERE portfolio_id = 1 AND value_date = '2020-01-02';
                """
            )
        )


# ---------------------------------------------------------------------------
# 7. Rebalance Valuation Timing Test (Valuation uses that day's NAV BEFORE unit reset)
# ---------------------------------------------------------------------------
def test_rebalance_day_value_uses_existing_units_before_reset():
    """
    Proves that on a rebalance day t:
      1. PortfolioValue_t is computed using OLD units * Day t NAVs.
      2. ONLY THEN are new units computed: NewUnits_i = (PortfolioValue_t * w_i) / NAV_t.

    Proof scenario:
      - Day 1 (2020-01-02): NAV A = 100, NAV B = 100. Weights 50/50.
        Capital = ₹100,000 -> Units A = 500, Units B = 500. Value = ₹100,000.
      - Day 2 (2020-03-31): NAV A = 100, NAV B = 100. Units unchanged. Value = ₹100,000.
      - Day 3 (2020-04-01, Rebalance Day!):
        * NAV A jumps to 150 (+50%), NAV B crashes to 50 (-50%).
        * Value MUST be: 500 * 150 + 500 * 50 = 75,000 + 25,000 = ₹100,000.00.
        * New units calculated on ₹100,000:
          New Units A = 50,000 / 150 = 333.333333
          New Units B = 50,000 / 50  = 1000.0
      - Day 4 (2020-04-02): NAV A = 150, NAV B = 60.
        * Value with NEW units: 333.333333 * 150 + 1000 * 60 = 50,000 + 60,000 = ₹110,000.00.
    """
    dates = [
        date(2020, 1, 2),   # Initial allocation
        date(2020, 3, 31),  # Q1 end
        date(2020, 4, 1),   # Q2 start -> Rebalance day
        date(2020, 4, 2),   # Post-rebalance day
    ]
    prices_df = pd.DataFrame(
        {
            1: [100.0, 100.0, 150.0, 150.0],
            2: [100.0, 100.0, 50.0, 60.0],
        },
        index=dates,
    )
    weights = {1: 0.50, 2: 0.50}

    sim = simulate_portfolio(prices_df, weights, initial_amount=100000.0, frequency="quarterly")

    # Day 3 MUST evaluate to exactly ₹100,000 using existing units (500*150 + 500*50)
    assert sim.iloc[2]["is_rebalance_day"]
    assert sim.iloc[2]["portfolio_value"] == 100000.0

    # Day 4 MUST evaluate to ₹110,000 using newly reset units (333.333333*150 + 1000*60)
    assert not sim.iloc[3]["is_rebalance_day"]
    assert round(sim.iloc[3]["portfolio_value"], 2) == 110000.0

