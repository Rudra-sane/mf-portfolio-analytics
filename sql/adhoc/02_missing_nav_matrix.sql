-- =============================================================
-- sql/adhoc/02_missing_nav_matrix.sql
-- TYPE: Audit Script (Data Quality / Alignment Verification)
-- Identifies all dates in the 1767 union spine where at least one fund has no NAV
-- =============================================================
SET search_path TO analytics, public;


            WITH spine AS (
                SELECT DISTINCT nav_date
                FROM nav_history
                WHERE nav_date >= '2019-09-11' AND nav_date <= '2026-11-09'
            ),
            fund_presence AS (
                SELECT
                    s.nav_date,
                    TO_CHAR(s.nav_date, 'Dy') as day_name,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 120716) THEN 1 ELSE 0 END) as has_large_cap,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 147622) THEN 1 ELSE 0 END) as has_mid_cap,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 118987) THEN 1 ELSE 0 END) as has_debt,
                    MAX(CASE WHEN nh.fund_id = (SELECT fund_id FROM funds WHERE scheme_code = 119132) THEN 1 ELSE 0 END) as has_gold
                FROM spine s
                LEFT JOIN nav_history nh ON s.nav_date = nh.nav_date
                GROUP BY s.nav_date
            )
            SELECT nav_date, day_name, has_large_cap, has_mid_cap, has_debt, has_gold
            FROM fund_presence
            WHERE has_large_cap = 0 OR has_mid_cap = 0 OR has_debt = 0 OR has_gold = 0
            ORDER BY nav_date;
            ;
