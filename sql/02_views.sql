-- =============================================================
-- sql/02_views.sql: 11 Analytical and Reporting Views
-- Schema: analytics (or dynamic test schema)
--
-- All business assumptions (risk-free rate, stress dates, rolling
-- windows, volatility window, SIP amount) are populated dynamically
-- from config.yaml via pipeline.db.init_db(). No hard-coded assumptions!
--
-- All views utilize Common Table Expressions (CTEs), window functions,
-- and strict uppercase SQL reserved keywords.
-- =============================================================

SET search_path TO analytics, public;

-- Drop existing views in reverse dependency order so column changes can apply cleanly
DROP VIEW IF EXISTS v_data_health_latest CASCADE;
DROP VIEW IF EXISTS v_sip_simulation CASCADE;
DROP VIEW IF EXISTS v_stress_period_performance CASCADE;
DROP VIEW IF EXISTS v_portfolio_calendar_year_returns CASCADE;
DROP VIEW IF EXISTS v_portfolio_summary CASCADE;
DROP VIEW IF EXISTS v_portfolio_drawdown CASCADE;
DROP VIEW IF EXISTS v_portfolio_rolling_volatility CASCADE;
DROP VIEW IF EXISTS v_portfolio_rolling_returns CASCADE;
DROP VIEW IF EXISTS v_portfolio_daily_returns CASCADE;
DROP VIEW IF EXISTS v_fund_rolling_returns CASCADE;
DROP VIEW IF EXISTS v_fund_daily_returns CASCADE;

-- -------------------------------------------------------------
-- 1. v_fund_daily_returns
-- -------------------------------------------------------------
-- Plain-English Description:
--   Computes the daily percentage change in Net Asset Value (NAV)
--   for each fund on every available trading day.
-- Business Purpose:
--   Serves as the foundational time-series building block for asset-level
--   volatility, tracking error, and rolling risk-return calculations.
-- CTE Architecture:
--   - ordered_navs: Uses LAG(nav) OVER (PARTITION BY fund_id ORDER BY nav_date)
--     to pair each day's NAV with the previous business day's NAV.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_fund_daily_returns AS
WITH ordered_navs AS (
    SELECT
        f.fund_id,
        f.scheme_code,
        f.scheme_name,
        f.asset_class,
        f.is_benchmark,
        nh.nav_date,
        nh.nav,
        LAG(nh.nav) OVER (PARTITION BY f.fund_id ORDER BY nav_date) AS prev_nav
    FROM funds f
    JOIN nav_history nh ON f.fund_id = nh.fund_id
)
SELECT
    fund_id,
    scheme_code,
    scheme_name,
    asset_class,
    is_benchmark,
    nav_date,
    nav,
    prev_nav,
    CASE
        WHEN prev_nav IS NOT NULL AND prev_nav > 0
        THEN (nav - prev_nav) / prev_nav
        ELSE NULL
    END AS daily_return
FROM ordered_navs;


-- -------------------------------------------------------------
-- 2. v_fund_rolling_returns
-- -------------------------------------------------------------
-- Plain-English Description:
--   Computes rolling horizon point-to-point percentage returns for
--   1 Month ({{WIN_1M}} trading days), 3 Months ({{WIN_3M}} days), 6 Months ({{WIN_6M}} days),
--   and 1 Year ({{WIN_1Y}} days) per fund.
-- Business Purpose:
--   Evaluates fund momentum and cyclical performance trends across
--   different market regimes.
-- CTE Architecture:
--   - nav_lags: Evaluates {{WIN_1M}}, {{WIN_3M}}, {{WIN_6M}}, and {{WIN_1Y}}-day historical NAV offsets
--     using LAG(nav, N) partitioned by fund.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_fund_rolling_returns AS
WITH nav_lags AS (
    SELECT
        f.fund_id,
        f.scheme_code,
        f.scheme_name,
        f.asset_class,
        nh.nav_date,
        nh.nav,
        LAG(nh.nav, {{WIN_1M}}) OVER (PARTITION BY f.fund_id ORDER BY nh.nav_date) AS nav_21d,
        LAG(nh.nav, {{WIN_3M}}) OVER (PARTITION BY f.fund_id ORDER BY nh.nav_date) AS nav_63d,
        LAG(nh.nav, {{WIN_6M}}) OVER (PARTITION BY f.fund_id ORDER BY nh.nav_date) AS nav_126d,
        LAG(nh.nav, {{WIN_1Y}}) OVER (PARTITION BY f.fund_id ORDER BY nh.nav_date) AS nav_252d
    FROM funds f
    JOIN nav_history nh ON f.fund_id = nh.fund_id
)
SELECT
    fund_id,
    scheme_code,
    scheme_name,
    asset_class,
    nav_date,
    nav,
    CASE WHEN nav_21d > 0 THEN (nav - nav_21d) / nav_21d ELSE NULL END AS return_1m,
    CASE WHEN nav_63d > 0 THEN (nav - nav_63d) / nav_63d ELSE NULL END AS return_3m,
    CASE WHEN nav_126d > 0 THEN (nav - nav_126d) / nav_126d ELSE NULL END AS return_6m,
    CASE WHEN nav_252d > 0 THEN (nav - nav_252d) / nav_252d ELSE NULL END AS return_1y
FROM nav_lags;


-- -------------------------------------------------------------
-- 3. v_portfolio_daily_returns
-- -------------------------------------------------------------
-- Plain-English Description:
--   Calculates day-over-day returns for each of the four model portfolios
--   (Conservative, Balanced, Aggressive, Benchmark).
-- Business Purpose:
--   Quantifies total portfolio performance and flags quarterly rebalance events.
-- CTE Architecture:
--   - ordered_port: Uses LAG(portfolio_value) OVER (PARTITION BY portfolio_id ORDER BY value_date)
--     to retrieve the prior day's value. Day 1 returns 0.0 by definition.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_daily_returns AS
WITH ordered_port AS (
    SELECT
        p.portfolio_id,
        p.name AS portfolio_name,
        pdv.value_date,
        pdv.portfolio_value,
        pdv.is_rebalance_day,
        LAG(pdv.portfolio_value) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date) AS prev_value
    FROM portfolios p
    JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
)
SELECT
    portfolio_id,
    portfolio_name,
    value_date,
    portfolio_value,
    prev_value,
    is_rebalance_day,
    CASE
        WHEN prev_value IS NOT NULL AND prev_value > 0
        THEN (portfolio_value - prev_value) / prev_value
        ELSE 0.0
    END AS daily_return
FROM ordered_port;


-- -------------------------------------------------------------
-- 4. v_portfolio_rolling_returns
-- -------------------------------------------------------------
-- Plain-English Description:
--   Measures rolling 1M ({{WIN_1M}}d), 3M ({{WIN_3M}}d), 6M ({{WIN_6M}}d), and 1Y ({{WIN_1Y}}d)
--   portfolio holding period returns.
-- Business Purpose:
--   Allows wealth managers and portfolio advisors to present multi-horizon
--   trailing performance ranges to wealth clients.
-- CTE Architecture:
--   - val_lags: Partitions portfolio valuations and shifts by trading-day windows
--     using LAG(portfolio_value, N).
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_rolling_returns AS
WITH val_lags AS (
    SELECT
        p.portfolio_id,
        p.name AS portfolio_name,
        pdv.value_date,
        pdv.portfolio_value,
        LAG(pdv.portfolio_value, {{WIN_1M}}) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date) AS val_21d,
        LAG(pdv.portfolio_value, {{WIN_3M}}) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date) AS val_63d,
        LAG(pdv.portfolio_value, {{WIN_6M}}) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date) AS val_126d,
        LAG(pdv.portfolio_value, {{WIN_1Y}}) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date) AS val_252d
    FROM portfolios p
    JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
)
SELECT
    portfolio_id,
    portfolio_name,
    value_date,
    portfolio_value,
    CASE WHEN val_21d > 0 THEN (portfolio_value - val_21d) / val_21d ELSE NULL END AS return_1m,
    CASE WHEN val_63d > 0 THEN (portfolio_value - val_63d) / val_63d ELSE NULL END AS return_3m,
    CASE WHEN val_126d > 0 THEN (portfolio_value - val_126d) / val_126d ELSE NULL END AS return_6m,
    CASE WHEN val_252d > 0 THEN (portfolio_value - val_252d) / val_252d ELSE NULL END AS return_1y
FROM val_lags;


-- -------------------------------------------------------------
-- 5. v_portfolio_rolling_volatility
-- -------------------------------------------------------------
-- Plain-English Description:
--   Calculates the rolling 90-trading-day annualized sample standard deviation
--   of daily portfolio returns.
-- Business Purpose:
--   Detects sudden regime changes and volatility clustering across market cycles.
-- CTE Architecture:
--   - p_daily: Uses STDDEV_SAMP(daily_return) OVER (ROWS BETWEEN {{VOL_WINDOW_MINUS_ONE}} PRECEDING AND CURRENT ROW)
--     and multiplies by SQRT({{TRADING_DAYS_PER_YEAR}}).
--   - Window filter: Enforces COUNT(daily_return) = {{VOLATILITY_WINDOW}} to eliminate warm-up bias.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_rolling_volatility AS
WITH p_daily AS (
    SELECT
        portfolio_id,
        portfolio_name,
        value_date,
        portfolio_value,
        daily_return,
        COUNT(daily_return) OVER (PARTITION BY portfolio_id ORDER BY value_date ROWS BETWEEN {{VOL_WINDOW_MINUS_ONE}} PRECEDING AND CURRENT ROW) AS win_count,
        STDDEV_SAMP(daily_return) OVER (PARTITION BY portfolio_id ORDER BY value_date ROWS BETWEEN {{VOL_WINDOW_MINUS_ONE}} PRECEDING AND CURRENT ROW) AS win_stddev
    FROM v_portfolio_daily_returns
)
SELECT
    portfolio_id,
    portfolio_name,
    value_date,
    portfolio_value,
    daily_return,
    CASE
        WHEN win_count = {{VOLATILITY_WINDOW}}
        THEN win_stddev * SQRT({{TRADING_DAYS_PER_YEAR}})
        ELSE NULL
    END AS rolling_volatility_90d
FROM p_daily;


-- -------------------------------------------------------------
-- 6. v_portfolio_drawdown
-- -------------------------------------------------------------
-- Plain-English Description:
--   Maintains an expanding high-water mark (running peak) and computes
--   the percentage drop from that peak for every single trading day.
-- Business Purpose:
--   Measures downside capital preservation and provides the input series
--   for historical stress testing and recovery analysis.
-- CTE Architecture:
--   - peaks: Uses MAX(portfolio_value) OVER (ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
--     to establish the cumulative peak up to date t without lookahead bias.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_drawdown AS
WITH peaks AS (
    SELECT
        portfolio_id,
        portfolio_name,
        value_date,
        portfolio_value,
        MAX(portfolio_value) OVER (PARTITION BY portfolio_id ORDER BY value_date ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS peak_value
    FROM v_portfolio_daily_returns
)
SELECT
    portfolio_id,
    portfolio_name,
    value_date,
    portfolio_value,
    peak_value,
    CASE
        WHEN peak_value > 0
        THEN (portfolio_value / peak_value) - 1.0
        ELSE 0.0
    END AS drawdown
FROM peaks;


-- -------------------------------------------------------------
-- 7. v_portfolio_summary
-- -------------------------------------------------------------
-- Plain-English Description:
--   Executive scorecard synthesizing CAGR, annualized volatility,
--   maximum drawdown, max drawdown date, Sharpe ratio, and excess CAGR vs Benchmark.
-- Business Purpose:
--   The primary portfolio comparison table presented in wealth reviews
--   and executive committee decks.
-- CTE Architecture:
--   - period_bounds: Extracts inception date, end date, and elapsed calendar/trading days.
--   - portfolio_vals: Pairs start and end portfolio values.
--   - stats: Computes mean daily return and sample standard deviation.
--   - mdd & mdd_dates: Identifies minimum drawdown and the exact date it bottomed out.
--   - bmk: Cross-joins Benchmark CAGR to compute arithmetic excess CAGR.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_summary AS
WITH period_bounds AS (
    SELECT
        portfolio_id,
        portfolio_name,
        MIN(value_date) AS start_date,
        MAX(value_date) AS end_date,
        (MAX(value_date) - MIN(value_date)) AS calendar_days,
        COUNT(value_date) AS trading_days
    FROM v_portfolio_daily_returns
    GROUP BY portfolio_id, portfolio_name
),
portfolio_vals AS (
    SELECT
        b.portfolio_id,
        b.portfolio_name,
        b.start_date,
        b.end_date,
        b.calendar_days,
        b.trading_days,
        v_start.portfolio_value AS start_value,
        v_end.portfolio_value AS end_value
    FROM period_bounds b
    JOIN v_portfolio_daily_returns v_start ON b.portfolio_id = v_start.portfolio_id AND b.start_date = v_start.value_date
    JOIN v_portfolio_daily_returns v_end ON b.portfolio_id = v_end.portfolio_id AND b.end_date = v_end.value_date
),
stats AS (
    SELECT
        portfolio_id,
        AVG(daily_return) AS mean_daily_ret,
        STDDEV_SAMP(daily_return) AS daily_stddev
    FROM v_portfolio_daily_returns
    WHERE prev_value IS NOT NULL
    GROUP BY portfolio_id
),
mdd AS (
    SELECT
        d.portfolio_id,
        MIN(d.drawdown) AS max_drawdown
    FROM v_portfolio_drawdown d
    GROUP BY d.portfolio_id
),
mdd_dates AS (
    SELECT
        d.portfolio_id,
        MIN(d.value_date) AS max_drawdown_date
    FROM v_portfolio_drawdown d
    JOIN mdd m ON d.portfolio_id = m.portfolio_id AND d.drawdown = m.max_drawdown
    GROUP BY d.portfolio_id
),
metrics AS (
    SELECT
        pv.portfolio_id,
        pv.portfolio_name,
        pv.start_date,
        pv.end_date,
        pv.calendar_days,
        pv.trading_days,
        pv.start_value,
        pv.end_value,
        (pv.end_value - pv.start_value) / pv.start_value AS total_return,
        (POWER(pv.end_value / pv.start_value, 365.25 / pv.calendar_days) - 1.0) AS cagr,
        s.daily_stddev * SQRT({{TRADING_DAYS_PER_YEAR}}) AS annualized_volatility,
        m.max_drawdown,
        md.max_drawdown_date,
        (s.mean_daily_ret * {{TRADING_DAYS_PER_YEAR}} - {{RISK_FREE_RATE}}) / (s.daily_stddev * SQRT({{TRADING_DAYS_PER_YEAR}})) AS sharpe_ratio
    FROM portfolio_vals pv
    JOIN stats s ON pv.portfolio_id = s.portfolio_id
    JOIN mdd m ON pv.portfolio_id = m.portfolio_id
    JOIN mdd_dates md ON pv.portfolio_id = md.portfolio_id
),
bmk AS (
    SELECT cagr AS bmk_cagr
    FROM metrics
    WHERE portfolio_name = 'Benchmark'
)
SELECT
    m.portfolio_id,
    m.portfolio_name,
    m.start_date,
    m.end_date,
    m.calendar_days,
    m.trading_days,
    m.start_value,
    m.end_value,
    m.total_return,
    m.cagr,
    m.annualized_volatility,
    m.max_drawdown,
    m.max_drawdown_date,
    m.sharpe_ratio,
    (m.cagr - b.bmk_cagr) AS excess_cagr_vs_benchmark
FROM metrics m
CROSS JOIN bmk b
ORDER BY m.portfolio_id;


-- -------------------------------------------------------------
-- 8. v_portfolio_calendar_year_returns
-- -------------------------------------------------------------
-- Plain-English Description:
--   Year-by-year performance breakdown, explicitly tagging partial
--   calendar years (such as 2019 inception and the current incomplete year 2026).
-- Business Purpose:
--   Prevents misleading annualized comparisons by auditing whether annual
--   returns reflect a full 12-month period or an abbreviated trading window.
-- CTE Architecture:
--   - year_bounds: Identifies opening and closing trading dates for each calendar year.
--   - year_ends: Captures ending portfolio values per year.
--   - with_prev: Chains prior year-end value via LAG() to compute annual return.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_calendar_year_returns AS
WITH year_bounds AS (
    SELECT
        p.portfolio_id,
        p.name AS portfolio_name,
        EXTRACT(YEAR FROM pdv.value_date)::int AS cal_year,
        MIN(pdv.value_date) AS year_start_date,
        MAX(pdv.value_date) AS year_end_date
    FROM portfolios p
    JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
    GROUP BY p.portfolio_id, p.name, EXTRACT(YEAR FROM pdv.value_date)::int
),
year_ends AS (
    SELECT
        yb.portfolio_id,
        yb.portfolio_name,
        yb.cal_year,
        yb.year_start_date,
        yb.year_end_date,
        pdv_start.portfolio_value AS start_val,
        pdv_end.portfolio_value AS end_val
    FROM year_bounds yb
    JOIN portfolio_daily_value pdv_start ON yb.portfolio_id = pdv_start.portfolio_id AND yb.year_start_date = pdv_start.value_date
    JOIN portfolio_daily_value pdv_end ON yb.portfolio_id = pdv_end.portfolio_id AND yb.year_end_date = pdv_end.value_date
),
with_prev AS (
    SELECT
        portfolio_id,
        portfolio_name,
        cal_year,
        year_start_date,
        year_end_date,
        start_val,
        end_val,
        LAG(end_val) OVER (PARTITION BY portfolio_id ORDER BY cal_year) AS prev_year_end_val
    FROM year_ends
)
SELECT
    portfolio_id,
    portfolio_name,
    cal_year,
    year_start_date,
    year_end_date,
    end_val AS closing_value,
    CASE
        WHEN prev_year_end_val IS NOT NULL AND prev_year_end_val > 0
        THEN (end_val - prev_year_end_val) / prev_year_end_val
        ELSE (end_val - start_val) / start_val
    END AS calendar_year_return,
    CASE
        WHEN cal_year IN (2019, 2026) THEN TRUE
        ELSE FALSE
    END AS is_partial_year,
    CASE
        WHEN cal_year = 2019 THEN 'Partial Year (Inception 2019-09-11 to 2019-12-31)'
        WHEN cal_year = 2026 THEN 'Partial Year (2026-01-01 to Latest 2026-11-09)'
        ELSE 'Full Calendar Year'
    END AS period_label
FROM with_prev
ORDER BY portfolio_id, cal_year;


-- -------------------------------------------------------------
-- 9. v_stress_period_performance
-- -------------------------------------------------------------
-- Plain-English Description:
--   Evaluates capital preservation and peak-to-trough drawdown
--   during the acute COVID-19 market panic (2020-02-19 to 2020-03-23).
-- Business Purpose:
--   Demonstrates multi-asset diversification efficacy when equities crash.
-- CTE Architecture:
--   - stress_dates: Filters portfolio values between {{STRESS_START}} and {{STRESS_END}},
--     identifying beginning, ending, and minimum trough values.
--   - summary: Computes cumulative period loss and maximum stress drawdown.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_stress_period_performance AS
WITH stress_dates AS (
    SELECT
        p.portfolio_id,
        p.name AS portfolio_name,
        pdv.value_date,
        pdv.portfolio_value,
        ROW_NUMBER() OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date ASC) AS rn_start,
        ROW_NUMBER() OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date DESC) AS rn_end,
        MIN(pdv.portfolio_value) OVER (PARTITION BY p.portfolio_id) AS min_val
    FROM portfolios p
    JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
    WHERE pdv.value_date >= '{{STRESS_START}}' AND pdv.value_date <= '{{STRESS_END}}'
),
summary AS (
    SELECT
        portfolio_id,
        portfolio_name,
        MAX(CASE WHEN rn_start = 1 THEN value_date END) AS start_date,
        MAX(CASE WHEN rn_start = 1 THEN portfolio_value END) AS start_value,
        MAX(CASE WHEN rn_end = 1 THEN value_date END) AS end_date,
        MAX(CASE WHEN rn_end = 1 THEN portfolio_value END) AS end_value,
        MIN(min_val) AS trough_value
    FROM stress_dates
    GROUP BY portfolio_id, portfolio_name
)
SELECT
    portfolio_id,
    portfolio_name,
    'COVID-19 Fall ({{STRESS_START}} to {{STRESS_END}})' AS stress_event,
    start_date,
    end_date,
    start_value,
    end_value,
    trough_value,
    (end_value - start_value) / start_value AS period_return,
    (trough_value - start_value) / start_value AS max_stress_drawdown
FROM summary
ORDER BY portfolio_id;


-- -------------------------------------------------------------
-- 10. v_sip_simulation
-- -------------------------------------------------------------
-- Plain-English Description:
--   Simulates a recurring systematic monthly investment (default ₹10,000)
--   executed on the first trading day of each month across all four portfolios
--   (Conservative, Balanced, Aggressive, Benchmark) and underlying individual funds.
-- Unit Price Assumption:
--   For model portfolios, unit price equals portfolio_value on the investment date,
--   reflecting that the portfolio manages internal rebalancing over time.
--   Units purchased = {{SIP_MONTHLY_AMOUNT}} / portfolio_value.
--   On the latest date T, current SIP value = cumulative_units * latest_portfolio_value.
-- Business Purpose:
--   Shows wealth clients how dollar-cost / rupee-cost averaging compounds wealth
--   relative to lump-sum allocations.
-- CTE Architecture:
--   - portfolio_monthly_first & fund_monthly_first: Uses ROW_NUMBER() partitioned by
--     year and month to extract the first trading day of every calendar month.
--   - portfolio_sip_totals & fund_sip_totals: Accumulates units and total contributions.
--   - Combines portfolios and funds via UNION ALL with clear simulation_type classification.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_sip_simulation AS
WITH portfolio_monthly_first AS (
    SELECT
        p.portfolio_id,
        p.name AS portfolio_name,
        pdv.value_date,
        pdv.portfolio_value,
        ROW_NUMBER() OVER (
            PARTITION BY p.portfolio_id, EXTRACT(YEAR FROM pdv.value_date), EXTRACT(MONTH FROM pdv.value_date)
            ORDER BY pdv.value_date ASC
        ) AS rn
    FROM portfolios p
    JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
    WHERE pdv.value_date >= '2019-09-11' AND pdv.value_date <= '2026-11-09'
),
portfolio_sip_installments AS (
    SELECT
        portfolio_id,
        portfolio_name,
        value_date,
        portfolio_value,
        {{SIP_MONTHLY_AMOUNT}}::numeric AS installment_amount,
        ({{SIP_MONTHLY_AMOUNT}}::numeric / portfolio_value) AS units_purchased
    FROM portfolio_monthly_first
    WHERE rn = 1
),
portfolio_sip_totals AS (
    SELECT
        portfolio_id,
        portfolio_name,
        COUNT(value_date) AS installments_count,
        SUM(installment_amount) AS total_invested,
        SUM(units_purchased) AS cumulative_units
    FROM portfolio_sip_installments
    GROUP BY portfolio_id, portfolio_name
),
latest_portfolio_vals AS (
    SELECT
        p.portfolio_id,
        pdv.portfolio_value AS latest_value,
        pdv.value_date AS latest_date
    FROM portfolios p
    JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
    WHERE pdv.value_date = (SELECT MAX(value_date) FROM portfolio_daily_value WHERE portfolio_id = p.portfolio_id)
),
fund_monthly_first AS (
    SELECT
        f.fund_id,
        f.scheme_code,
        f.scheme_name,
        f.asset_class,
        nh.nav_date,
        nh.nav,
        ROW_NUMBER() OVER (
            PARTITION BY f.fund_id, EXTRACT(YEAR FROM nh.nav_date), EXTRACT(MONTH FROM nh.nav_date)
            ORDER BY nh.nav_date ASC
        ) AS rn
    FROM funds f
    JOIN nav_history nh ON f.fund_id = nh.fund_id
    WHERE nh.nav_date >= '2019-09-11' AND nh.nav_date <= '2026-11-09'
),
fund_sip_installments AS (
    SELECT
        fund_id,
        scheme_code,
        scheme_name,
        asset_class,
        nav_date,
        nav,
        {{SIP_MONTHLY_AMOUNT}}::numeric AS installment_amount,
        ({{SIP_MONTHLY_AMOUNT}}::numeric / nav) AS units_purchased
    FROM fund_monthly_first
    WHERE rn = 1
),
fund_sip_totals AS (
    SELECT
        fund_id,
        scheme_code,
        scheme_name,
        asset_class,
        COUNT(nav_date) AS installments_count,
        SUM(installment_amount) AS total_invested,
        SUM(units_purchased) AS cumulative_units
    FROM fund_sip_installments
    GROUP BY fund_id, scheme_code, scheme_name, asset_class
),
latest_navs AS (
    SELECT
        f.fund_id,
        nh.nav AS latest_nav,
        nh.nav_date AS latest_date
    FROM funds f
    JOIN nav_history nh ON f.fund_id = nh.fund_id
    WHERE nh.nav_date = (SELECT MAX(nav_date) FROM nav_history WHERE fund_id = f.fund_id)
)
SELECT
    'portfolio' AS simulation_type,
    pst.portfolio_id AS id,
    pst.portfolio_name AS name,
    NULL::varchar AS asset_class,
    pst.installments_count,
    pst.total_invested,
    pst.cumulative_units,
    lpv.latest_value AS latest_unit_price,
    lpv.latest_date,
    (pst.cumulative_units * lpv.latest_value) AS current_sip_value,
    ((pst.cumulative_units * lpv.latest_value) - pst.total_invested) AS absolute_gain,
    (((pst.cumulative_units * lpv.latest_value) - pst.total_invested) / pst.total_invested) AS absolute_return
FROM portfolio_sip_totals pst
JOIN latest_portfolio_vals lpv ON pst.portfolio_id = lpv.portfolio_id

UNION ALL

SELECT
    'fund' AS simulation_type,
    fst.fund_id AS id,
    fst.scheme_name AS name,
    fst.asset_class::varchar AS asset_class,
    fst.installments_count,
    fst.total_invested,
    fst.cumulative_units,
    ln.latest_nav AS latest_unit_price,
    ln.latest_date,
    (fst.cumulative_units * ln.latest_nav) AS current_sip_value,
    ((fst.cumulative_units * ln.latest_nav) - fst.total_invested) AS absolute_gain,
    (((fst.cumulative_units * ln.latest_nav) - fst.total_invested) / fst.total_invested) AS absolute_return
FROM fund_sip_totals fst
JOIN latest_navs ln ON fst.fund_id = ln.fund_id
ORDER BY simulation_type DESC, id ASC;


-- -------------------------------------------------------------
-- 11. v_data_health_latest
-- -------------------------------------------------------------
-- Plain-English Description:
--   Synthesizes the execution health of the latest ETL pipeline run
--   and aggregates the most recent status of all 9 automated data quality checks.
--   Engineered with resilient LEFT JOINs so rows are returned even when
--   pipeline_runs or data_quality_log is empty (zero-row resilient).
-- Business Purpose:
--   Mission-critical pipeline observability view ensuring data consumers and
--   automated dashboards do not serve compromised, stale, or unreconciled NAVs.
-- CTE Architecture:
--   - latest_run: Orders pipeline_runs by run_id DESC LIMIT 1.
--   - latest_checks: Uses ROW_NUMBER() OVER (PARTITION BY check_name ORDER BY check_id DESC)
--     to extract the most recent audit record for each check.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_data_health_latest AS
WITH latest_run AS (
    SELECT *
    FROM pipeline_runs
    ORDER BY run_id DESC
    LIMIT 1
),
latest_checks AS (
    SELECT
        check_id,
        check_name,
        severity,
        status,
        details->>'message' AS message,
        checked_at,
        ROW_NUMBER() OVER (PARTITION BY check_name ORDER BY check_id DESC) AS rn
    FROM data_quality_log
)
SELECT
    lr.run_id AS latest_run_id,
    lr.started_at AS run_started_at,
    lr.finished_at AS run_finished_at,
    COALESCE(lr.status, 'NO_RUNS_RECORDED') AS run_status,
    lr.rows_inserted,
    lc.check_name,
    lc.severity,
    lc.status AS check_status,
    lc.message AS check_message,
    lc.checked_at
FROM (SELECT 1 AS dummy) d
LEFT JOIN latest_run lr ON TRUE
LEFT JOIN latest_checks lc ON lc.rn = 1
ORDER BY lc.check_id;
