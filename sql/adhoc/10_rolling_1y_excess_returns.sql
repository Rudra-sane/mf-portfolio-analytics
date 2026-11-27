-- sql/adhoc/10_rolling_1y_excess_returns.sql
-- Question: On what percentage of trading days did the Balanced and Aggressive portfolios outperform the Benchmark on a rolling 1-year basis?
-- Context: Quantitative wealth benchmark outperformance (alpha consistency) analysis.
-- Methodological Note on Overlapping Windows:
--   Daily rolling 1-year (252 trading days) return windows share 251 overlapping trading days between consecutive dates.
--   Consequently, the 1,515 observations are strongly autocorrelated and must not be treated as independent statistical samples.
--   They illustrate the historical persistence of outperformance across time, not 1,515 independent bets.

SET search_path TO analytics, public;

WITH port_1y AS (
    SELECT
        portfolio_id,
        portfolio_name,
        value_date,
        return_1y
    FROM v_portfolio_rolling_returns
    WHERE return_1y IS NOT NULL
),
bmk_1y AS (
    SELECT
        value_date,
        return_1y AS bmk_return_1y
    FROM v_portfolio_rolling_returns
    WHERE portfolio_name = 'Benchmark' AND return_1y IS NOT NULL
),
excess AS (
    SELECT
        p.portfolio_name,
        p.value_date,
        p.return_1y,
        b.bmk_return_1y,
        (p.return_1y - b.bmk_return_1y) AS excess_1y_return
    FROM port_1y p
    JOIN bmk_1y b ON p.value_date = b.value_date
    WHERE p.portfolio_name != 'Benchmark'
)
SELECT
    portfolio_name,
    COUNT(*) AS total_rolling_1y_windows,
    COUNT(CASE WHEN excess_1y_return > 0 THEN 1 END) AS outperformance_windows,
    ROUND((COUNT(CASE WHEN excess_1y_return > 0 THEN 1 END)::numeric / COUNT(*) * 100), 2) AS outperformance_win_rate_pct,
    ROUND((AVG(excess_1y_return) * 100)::numeric, 2) AS avg_excess_1y_return_pct,
    ROUND((MAX(excess_1y_return) * 100)::numeric, 2) AS max_excess_1y_return_pct,
    ROUND((MIN(excess_1y_return) * 100)::numeric, 2) AS min_excess_1y_return_pct
FROM excess
GROUP BY portfolio_name
ORDER BY outperformance_win_rate_pct DESC;
