-- sql/adhoc/07_max_drawdown_recovery_analysis.sql
-- Question: On what dates did each portfolio reach its maximum drawdown, what was the peak value prior, and how many days did it take to recover?
-- Context: Wealth management stress and drawdown duration analysis.

SET search_path TO analytics, public;

WITH mdd_info AS (
    SELECT
        portfolio_id,
        portfolio_name,
        max_drawdown,
        max_drawdown_date
    FROM v_portfolio_summary
),
trough_details AS (
    SELECT
        m.portfolio_id,
        m.portfolio_name,
        m.max_drawdown_date,
        d.portfolio_value AS trough_value,
        d.peak_value AS pre_crash_peak,
        m.max_drawdown
    FROM mdd_info m
    JOIN v_portfolio_drawdown d ON m.portfolio_id = d.portfolio_id AND m.max_drawdown_date = d.value_date
),
recovery AS (
    SELECT
        t.portfolio_id,
        MIN(d.value_date) AS recovered_date
    FROM trough_details t
    JOIN v_portfolio_drawdown d ON t.portfolio_id = d.portfolio_id
    WHERE d.value_date > t.max_drawdown_date AND d.portfolio_value >= t.pre_crash_peak
    GROUP BY t.portfolio_id
)
SELECT
    t.portfolio_name,
    ROUND(t.pre_crash_peak, 2) AS pre_crash_peak_val,
    t.max_drawdown_date AS trough_date,
    ROUND(t.trough_value, 2) AS trough_value,
    ROUND((t.max_drawdown * 100)::numeric, 2) AS max_drawdown_pct,
    r.recovered_date,
    (r.recovered_date - t.max_drawdown_date) AS calendar_days_to_recover
FROM trough_details t
LEFT JOIN recovery r ON t.portfolio_id = r.portfolio_id
ORDER BY t.portfolio_id;
