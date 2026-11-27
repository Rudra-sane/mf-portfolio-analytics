"""
pipeline/portfolio_engine.py: Model Portfolio Valuation and Rebalancing Engine.

Calculates daily portfolio valuations and unit holdings for model portfolios:
  - Date spine: Union of trading dates across all approved funds on or after analysis_start_date.
  - Forward-filling: Gaps <= 5 calendar days are forward-filled for funds missing NAV on
    non-universal trading holidays. Gaps > 5 days are NOT filled.
  - Initial capital: ₹1,00,000 allocated on day 0 according to target weights.
  - Zero-weight handling: Funds with target_weight = 0.0 receive 0.0 units.
  - Rebalancing frequencies:
      * none      : Buy and hold (fixed units).
      * monthly   : First trading day of each calendar month.
      * quarterly : First trading day of Jan, Apr, Jul, Oct.
      * yearly    : First trading day of each calendar year.
  - Precision: Stored as NUMERIC(18,6).
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pandas as pd
from sqlalchemy import Engine, text

from pipeline.config import get_analysis_start_date, load_config

logger = logging.getLogger(__name__)


def align_nav_history(
    nav_df: pd.DataFrame,
    analysis_start: date,
    max_forward_fill_days: int = 5,
) -> pd.DataFrame:
    """
    Build a clean daily NAV matrix across the union of trading dates.

    Rules:
      1. Filter dates >= analysis_start (common inception date).
      2. Align all funds to the union of trading days where at least one fund traded.
      3. Forward-fill missing NAVs only if the gap is <= max_forward_fill_days.
      4. Drop any rows that still contain NaNs after conditional forward-fill.

    Args:
        nav_df: DataFrame with columns ['fund_id', 'nav_date', 'nav'].
        analysis_start: Earliest date to include (common fund inception).
        max_forward_fill_days: Max calendar days allowed for forward-filling.

    Returns:
        Pivot DataFrame with Index = nav_date, Columns = fund_id, Values = nav (float).
    """
    if nav_df.empty:
        return pd.DataFrame()

    df = nav_df.copy()
    df["nav_date"] = pd.to_datetime(df["nav_date"]).dt.date
    df["nav"] = df["nav"].astype(float)

    # Filter on or after common start date
    df = df[df["nav_date"] >= analysis_start]
    if df.empty:
        return pd.DataFrame()

    # Pivot: dates as index, fund_id as columns
    pivot = df.pivot(index="nav_date", columns="fund_id", values="nav")
    pivot = pivot.sort_index()

    # Apply conditional forward-fill (only gaps <= max_forward_fill_days)
    for col in pivot.columns:
        series = pivot[col]
        # Identify dates with actual values
        valid_idx = series.dropna().index
        for i in range(len(valid_idx) - 1):
            curr_date = valid_idx[i]
            next_date = valid_idx[i + 1]
            gap_calendar_days = (next_date - curr_date).days
            if 1 < gap_calendar_days <= max_forward_fill_days:
                # Forward fill intermediate dates in the pivot index
                fill_val = series.loc[curr_date]
                mask = (pivot.index > curr_date) & (pivot.index < next_date)
                pivot.loc[mask, col] = fill_val

    # Drop any remaining unfillable rows
    pivot = pivot.dropna()
    return pivot


def is_rebalance_date(
    prev_date: date | None,
    curr_date: date,
    frequency: str,
) -> bool:
    """
    Determine if curr_date is a rebalancing date based on frequency.

    First date (prev_date is None) is the initial allocation day, not a rebalance day.

    Frequencies:
      - 'none'     : Never rebalances.
      - 'monthly'  : First trading day of each month (curr_date.month != prev_date.month).
      - 'quarterly': First trading day of Jan, Apr, Jul, Oct ((curr_date.month - 1) // 3 != (prev_date.month - 1) // 3).
      - 'yearly'   : First trading day of year (curr_date.year != prev_date.year).
    """
    if prev_date is None:
        return False

    freq = frequency.lower().strip()
    if freq == "none":
        return False
    elif freq == "monthly":
        return curr_date.month != prev_date.month
    elif freq == "quarterly":
        curr_q = (curr_date.month - 1) // 3
        prev_q = (prev_date.month - 1) // 3
        return curr_q != prev_q or curr_date.year != prev_date.year
    elif freq == "yearly":
        return curr_date.year != prev_date.year
    else:
        raise ValueError(f"Unsupported rebalance frequency: '{frequency}'")


def simulate_portfolio(
    prices_df: pd.DataFrame,
    weights: dict[int, float],
    initial_amount: float = 100000.0,
    frequency: str = "quarterly",
) -> pd.DataFrame:
    """
    Simulate daily valuation and unit holdings for a single portfolio.

    Formula:
      On allocation / rebalance day:
        TotalValue_t = Current Portfolio Value
        Units_i = (TotalValue_t * TargetWeight_i) / NAV_{i, t}  if TargetWeight_i > 0 else 0.0

      On every day t:
        PortfolioValue_t = SUM(Units_{i, t} * NAV_{i, t})

    Args:
        prices_df: DataFrame with Index = nav_date (date), Columns = fund_id, Values = NAV.
        weights: Mapping of {fund_id: target_weight}.
        initial_amount: Starting cash (default ₹1,00,000).
        frequency: 'none' | 'monthly' | 'quarterly' | 'yearly'.

    Returns:
        DataFrame with columns:
          ['value_date', 'portfolio_value', 'is_rebalance_day', 'units_detail']
    """
    if prices_df.empty:
        return pd.DataFrame()

    dates = list(prices_df.index)
    records = []

    # Current unit holdings: {fund_id: units}
    units: dict[int, float] = {}
    prev_date: date | None = None

    for i, curr_date in enumerate(dates):
        navs = {f_id: float(prices_df.loc[curr_date, f_id]) for f_id in weights.keys()}

        if i == 0:
            # Day 0: Initial allocation
            is_rebal = False
            port_val = initial_amount
            for f_id, w in weights.items():
                if w > 0.0:
                    units[f_id] = (initial_amount * w) / navs[f_id]
                else:
                    units[f_id] = 0.0
        else:
            # Check rebalance trigger
            should_rebalance = is_rebalance_date(prev_date, curr_date, frequency)
            # Current value before rebalancing
            port_val = sum(units[f_id] * navs[f_id] for f_id in weights.keys())

            if should_rebalance:
                is_rebal = True
                # Reallocate total value according to target weights
                for f_id, w in weights.items():
                    if w > 0.0:
                        units[f_id] = (port_val * w) / navs[f_id]
                    else:
                        units[f_id] = 0.0
            else:
                is_rebal = False

        records.append(
            {
                "value_date": curr_date,
                "portfolio_value": round(port_val, 6),
                "is_rebalance_day": is_rebal,
            }
        )
        prev_date = curr_date

    return pd.DataFrame(records)


def build_all_portfolios(engine: Engine, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Compute daily valuations for all portfolios in database and persist to portfolio_daily_value.

    Args:
        engine: SQLAlchemy Engine connected to Postgres.
        config: Loaded business configuration dictionary.

    Returns:
        Summary dict of computed portfolio metrics.
    """
    if config is None:
        config = load_config()

    analysis_cfg = config.get("analysis", {})
    initial_amount = float(analysis_cfg.get("initial_amount", 100000.0))
    default_freq = analysis_cfg.get("rebalance_frequency", "quarterly")
    max_gap_days = int(config.get("data_quality", {}).get("max_nav_gap_days", 5))

    with engine.connect() as conn:
        # 1. Determine common analysis start date
        raw_start = get_analysis_start_date(config)
        if raw_start is None:
            raw_start = conn.execute(
                text("SELECT MAX(min_date) FROM (SELECT fund_id, MIN(nav_date) as min_date FROM nav_history GROUP BY fund_id) s")
            ).scalar()

        if isinstance(raw_start, str):
            analysis_start = datetime.strptime(raw_start, "%Y-%m-%d").date()
        else:
            analysis_start = raw_start

        logger.info("Portfolio analysis window start date: %s", analysis_start)

        # 2. Load all raw NAVs
        nav_rows = conn.execute(
            text("SELECT fund_id, nav_date, nav FROM nav_history ORDER BY nav_date")
        ).fetchall()
        nav_df = pd.DataFrame(nav_rows, columns=["fund_id", "nav_date", "nav"])

        # 3. Load portfolios and allocations
        portfolios = conn.execute(
            text("SELECT portfolio_id, name, rebalance_frequency FROM portfolios ORDER BY portfolio_id")
        ).fetchall()

        alloc_rows = conn.execute(
            text("SELECT portfolio_id, fund_id, target_weight FROM portfolio_allocations")
        ).fetchall()

    if nav_df.empty or not portfolios:
        logger.warning("Missing NAV history or portfolio definitions.")
        return {"status": "NO_DATA", "rows_inserted": 0}

    # Align NAVs across union of dates with conditional forward-fill
    prices_df = align_nav_history(nav_df, analysis_start, max_forward_fill_days=max_gap_days)
    logger.info("Aligned price matrix holds %d trading days across %d funds.", len(prices_df), prices_df.shape[1])

    # Map allocations: {portfolio_id: {fund_id: weight}}
    alloc_map: dict[int, dict[int, float]] = {}
    for r in alloc_rows:
        p_id = r.portfolio_id
        alloc_map.setdefault(p_id, {})[r.fund_id] = float(r.target_weight)

    total_inserted = 0
    results_summary = {}

    with engine.begin() as conn:
        # Wipe old valuations to guarantee clean idempotent reload
        conn.execute(text("DELETE FROM portfolio_daily_value;"))

        for port in portfolios:
            p_id = port.portfolio_id
            p_name = port.name
            freq = port.rebalance_frequency or default_freq
            weights = alloc_map.get(p_id, {})

            sim_df = simulate_portfolio(
                prices_df=prices_df,
                weights=weights,
                initial_amount=initial_amount,
                frequency=freq,
            )

            if sim_df.empty:
                logger.warning("No valuation rows generated for portfolio %s", p_name)
                continue

            # Batch insert rows into portfolio_daily_value
            records = [
                {
                    "portfolio_id": p_id,
                    "value_date": row["value_date"],
                    "portfolio_value": Decimal(str(row["portfolio_value"])),
                    "is_rebalance_day": bool(row["is_rebalance_day"]),
                }
                for _, row in sim_df.iterrows()
            ]

            insert_stmt = text(
                """
                INSERT INTO portfolio_daily_value (portfolio_id, value_date, portfolio_value, is_rebalance_day)
                VALUES (:portfolio_id, :value_date, :portfolio_value, :is_rebalance_day)
                ON CONFLICT (portfolio_id, value_date) DO UPDATE SET
                    portfolio_value = EXCLUDED.portfolio_value,
                    is_rebalance_day = EXCLUDED.is_rebalance_day;
                """
            )
            conn.execute(insert_stmt, records)
            total_inserted += len(records)

            start_val = sim_df.iloc[0]["portfolio_value"]
            end_val = sim_df.iloc[-1]["portfolio_value"]
            rebal_count = int(sim_df["is_rebalance_day"].sum())

            results_summary[p_name] = {
                "portfolio_id": p_id,
                "days": len(sim_df),
                "start_value": start_val,
                "end_value": end_val,
                "rebalances": rebal_count,
            }
            logger.info(
                "Built portfolio '%s': %d days, ₹%.2f -> ₹%.2f (%d rebalances)",
                p_name,
                len(sim_df),
                start_val,
                end_val,
                rebal_count,
            )

    return {
        "status": "SUCCESS",
        "total_rows_inserted": total_inserted,
        "trading_days": len(prices_df),
        "portfolios": results_summary,
    }
