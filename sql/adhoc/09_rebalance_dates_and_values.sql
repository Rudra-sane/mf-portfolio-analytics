-- sql/adhoc/09_rebalance_dates_and_values.sql
-- Question: On which quarterly dates did rebalancing occur, and what was each portfolio's value at reset?
-- Context: Governance audit of portfolio allocation adherence and valuation at rebalance reset.
-- Note: Reports quarterly values at reset; does not claim to isolate rebalancing effect from asset price returns.

SET search_path TO analytics, public;

SELECT
    p.name AS portfolio_name,
    pdv.value_date AS rebalance_date,
    TO_CHAR(pdv.value_date, 'Dy') AS day_of_week,
    ROUND(pdv.portfolio_value, 2) AS portfolio_value_at_rebalance,
    LAG(pdv.portfolio_value) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date) AS prev_rebalance_value,
    ROUND(
        (
            (pdv.portfolio_value - LAG(pdv.portfolio_value) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date))
            / NULLIF(LAG(pdv.portfolio_value) OVER (PARTITION BY p.portfolio_id ORDER BY pdv.value_date), 0) * 100
        )::numeric, 2
    ) AS quarterly_growth_pct
FROM portfolios p
JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
WHERE pdv.is_rebalance_day = TRUE AND p.name != 'Benchmark'
ORDER BY pdv.value_date ASC, p.portfolio_id ASC;
