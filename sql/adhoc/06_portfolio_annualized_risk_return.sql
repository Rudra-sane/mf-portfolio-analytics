-- sql/adhoc/06_portfolio_annualized_risk_return.sql
-- Question: What is the risk-return efficiency (Sharpe ratio and return per unit of volatility) for each portfolio?
-- Context: Quantitative asset allocation comparison for investment policy statements (IPS).

SET search_path TO analytics, public;

SELECT
    portfolio_name,
    ROUND((cagr * 100)::numeric, 2) AS cagr_pct,
    ROUND((annualized_volatility * 100)::numeric, 2) AS ann_volatility_pct,
    ROUND((max_drawdown * 100)::numeric, 2) AS max_drawdown_pct,
    ROUND(sharpe_ratio::numeric, 2) AS sharpe_ratio,
    ROUND((cagr / NULLIF(annualized_volatility, 0))::numeric, 2) AS return_to_risk_ratio,
    ROUND((excess_cagr_vs_benchmark * 100)::numeric, 2) AS excess_cagr_pct
FROM v_portfolio_summary
ORDER BY sharpe_ratio DESC;
