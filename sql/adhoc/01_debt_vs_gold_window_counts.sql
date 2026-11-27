-- =============================================================
-- sql/adhoc/01_debt_vs_gold_window_counts.sql
-- TYPE: Audit Script (Data Quality / Alignment Verification)
-- Exact analysis window trading day counts for all tracked funds
-- Common Analysis Window: 2019-09-11 to 2026-11-09
-- =============================================================

SET search_path TO analytics, public;

-- 1. In-Window NAV Counts per Fund
SELECT
    f.fund_id,
    f.scheme_code,
    f.asset_class,
    f.scheme_name,
    COUNT(nh.nav_date) AS window_rows,
    MIN(nh.nav_date) AS min_window_date,
    MAX(nh.nav_date) AS max_window_date
FROM funds f
JOIN nav_history nh ON f.fund_id = nh.fund_id
WHERE nh.nav_date >= '2019-09-11' AND nh.nav_date <= '2026-11-09'
GROUP BY f.fund_id, f.scheme_code, f.asset_class, f.scheme_name
ORDER BY f.fund_id;

-- 2. Dates in Analysis Window where Gold published an NAV but Corporate Bond did not
SELECT
    g.nav_date,
    TO_CHAR(g.nav_date, 'Day') AS day_of_week,
    g.nav AS gold_nav
FROM nav_history g
JOIN funds fg ON g.fund_id = fg.fund_id AND fg.scheme_code = 119132
LEFT JOIN nav_history d ON g.nav_date = d.nav_date AND d.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 118987)
WHERE g.nav_date >= '2019-09-11' AND g.nav_date <= '2026-11-09'
  AND d.nav_date IS NULL
ORDER BY g.nav_date;
