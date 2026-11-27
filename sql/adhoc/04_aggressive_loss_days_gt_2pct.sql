-- sql/adhoc/04_aggressive_loss_days_gt_2pct.sql
-- Question: On how many days did the Aggressive portfolio lose more than 2.0% in a single day, and what were the 5 worst single-day drops?
-- Context: Tail-risk and Value-at-Risk (VaR) compliance monitoring for aggressive growth mandates.

SET search_path TO analytics, public;

-- 1. Total count of days with daily loss > 2%
SELECT
    portfolio_name,
    COUNT(*) AS days_with_loss_gt_2pct,
    ROUND(AVG(daily_return * 100)::numeric, 2) AS avg_loss_on_such_days_pct,
    ROUND(MIN(daily_return * 100)::numeric, 2) AS worst_single_day_pct
FROM v_portfolio_daily_returns
WHERE portfolio_name = 'Aggressive' AND daily_return < -0.02
GROUP BY portfolio_name;

-- 2. Detail of top 5 worst single-day drops
SELECT
    portfolio_name,
    value_date,
    ROUND(portfolio_value, 2) AS portfolio_value,
    ROUND((daily_return * 100)::numeric, 2) AS daily_return_pct
FROM v_portfolio_daily_returns
WHERE portfolio_name = 'Aggressive'
ORDER BY daily_return ASC
LIMIT 5;
