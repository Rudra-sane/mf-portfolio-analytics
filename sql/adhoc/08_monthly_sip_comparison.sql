-- sql/adhoc/08_monthly_sip_comparison.sql
-- Question: Compare portfolio SIP simulation results against total invested across all model portfolios.
-- Context: Retail wealth systematic investment planning (SIP) client advisory.

SET search_path TO analytics, public;

SELECT
    simulation_type,
    name,
    installments_count,
    ROUND(total_invested, 2) AS total_invested_inr,
    ROUND(cumulative_units, 4) AS cumulative_units,
    ROUND(latest_unit_price, 4) AS latest_unit_price,
    ROUND(current_sip_value, 2) AS current_sip_value_inr,
    ROUND(absolute_gain, 2) AS absolute_gain_inr,
    ROUND((absolute_return * 100)::numeric, 2) AS absolute_return_pct
FROM v_sip_simulation
ORDER BY simulation_type DESC, current_sip_value DESC;
