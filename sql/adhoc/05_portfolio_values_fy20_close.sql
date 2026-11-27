-- sql/adhoc/05_portfolio_values_fy20_close.sql
-- Question: What was each portfolio's value on 31 March 2020 (FY20 fiscal year-end close during COVID lockdown) compared to inception (₹100,000)?
-- Context: Fiscal year-end valuation reporting during market disruption.
-- Note: Evaluates fiscal close date 2020-03-31 (distinct from the market trough date 2020-03-23).

SET search_path TO analytics, public;

SELECT
    p.name AS portfolio_name,
    pdv.value_date,
    ROUND(pdv.portfolio_value, 2) AS portfolio_value,
    ROUND(((pdv.portfolio_value - 100000.0) / 100000.0 * 100)::numeric, 2) AS return_since_inception_pct,
    pdv.is_rebalance_day
FROM portfolios p
JOIN portfolio_daily_value pdv ON p.portfolio_id = pdv.portfolio_id
WHERE pdv.value_date = '2020-03-31'
ORDER BY pdv.portfolio_value DESC;
