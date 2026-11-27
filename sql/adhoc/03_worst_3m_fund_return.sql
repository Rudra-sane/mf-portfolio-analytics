-- sql/adhoc/03_worst_3m_fund_return.sql
-- Question: Which fund had the worst 3-month (63 trading days) rolling return, on what date, and how severe was the loss?
-- Date Scope: Restricted to the Common Portfolio Analysis Window (2019-09-11 to 2026-11-09).
-- Note on Date Scope: If evaluated across full unwindowed fund history (since 2013), HDFC Corporate Bond Fund
-- experienced its worst 3M return (-3.82%) on 2013-08-19 (likely, unsourced).
-- Within the 2019-2026 analysis window, the debt fund's worst 3M return was on 2026-10-28 (-1.06%); on 2020-03-23 its 3M return was +0.36%.

SET search_path TO analytics, public;

WITH fund_ranks AS (
    SELECT
        fund_id,
        scheme_code,
        scheme_name,
        asset_class,
        nav_date,
        nav,
        return_3m,
        ROW_NUMBER() OVER (PARTITION BY fund_id ORDER BY return_3m ASC NULLS LAST) AS rn
    FROM v_fund_rolling_returns
    WHERE return_3m IS NOT NULL
      AND nav_date >= '2019-09-11' AND nav_date <= '2026-11-09'
)
SELECT
    scheme_code,
    asset_class,
    scheme_name,
    nav_date AS worst_date,
    ROUND(nav, 4) AS nav_on_date,
    ROUND((return_3m * 100)::numeric, 2) AS worst_3m_return_pct
FROM fund_ranks
WHERE rn = 1
ORDER BY worst_3m_return_pct ASC;
