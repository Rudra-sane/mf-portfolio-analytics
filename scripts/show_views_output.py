"""
Executes and displays outputs from the 11 analytical views in PostgreSQL.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text
from pipeline.config import load_env
from pipeline.db import create_db_engine

def main():
    load_env()
    engine = create_db_engine()

    with engine.connect() as conn:
        print("\n" + "=" * 95)
        print("1. v_portfolio_summary (Comprehensive Performance & Risk Metrics)")
        print("=" * 95)
        summary = conn.execute(text("SELECT * FROM v_portfolio_summary")).fetchall()
        print(f"{'Portfolio':<14} {'Days':<6} {'Start Val':<12} {'End Val':<12} {'Total Ret':<10} {'CAGR':<9} {'Vol (Ann)':<10} {'Max DD':<9} {'DD Date':<12} {'Sharpe':<7} {'Excess CAGR'}")
        print("-" * 95)
        for s in summary:
            t_ret = f"{float(s.total_return)*100:.2f}%"
            cagr = f"{float(s.cagr)*100:.2f}%"
            vol = f"{float(s.annualized_volatility)*100:.2f}%"
            mdd = f"{float(s.max_drawdown)*100:.2f}%"
            shp = f"{float(s.sharpe_ratio):.2f}"
            exc = f"{float(s.excess_cagr_vs_benchmark)*100:+.2f}%"
            print(f"{s.portfolio_name:<14} {s.trading_days:<6} ₹{float(s.start_value):<10.0f} ₹{float(s.end_value):<10.0f} {t_ret:<10} {cagr:<9} {vol:<10} {mdd:<9} {str(s.max_drawdown_date):<12} {shp:<7} {exc}")

        print("\n" + "=" * 95)
        print("2. v_portfolio_calendar_year_returns (Year-by-Year with Partial Labels)")
        print("=" * 95)
        cal = conn.execute(text("SELECT * FROM v_portfolio_calendar_year_returns ORDER BY portfolio_id, cal_year")).fetchall()
        print(f"{'Portfolio':<14} {'Year':<6} {'Start Date':<12} {'End Date':<12} {'Close Val':<13} {'Return':<9} {'Period Label'}")
        print("-" * 95)
        for c in cal:
            ret = f"{float(c.calendar_year_return)*100:+.2f}%"
            print(f"{c.portfolio_name:<14} {c.cal_year:<6} {str(c.year_start_date):<12} {str(c.year_end_date):<12} ₹{float(c.closing_value):<11,.2f} {ret:<9} {c.period_label}")

        print("\n" + "=" * 95)
        print("3. v_stress_period_performance (COVID-19 Fall: 2020-02-19 to 2020-03-23)")
        print("=" * 95)
        stress = conn.execute(text("SELECT * FROM v_stress_period_performance")).fetchall()
        print(f"{'Portfolio':<14} {'Start Val':<12} {'End Val':<12} {'Trough Val':<12} {'Period Return':<14} {'Max Stress DD'}")
        print("-" * 95)
        for st in stress:
            p_ret = f"{float(st.period_return)*100:.2f}%"
            s_dd = f"{float(st.max_stress_drawdown)*100:.2f}%"
            print(f"{st.portfolio_name:<14} ₹{float(st.start_value):<10.2f} ₹{float(st.end_value):<10.2f} ₹{float(st.trough_value):<10.2f} {p_ret:<14} {s_dd}")

        print("\n" + "=" * 95)
        print("4. v_sip_simulation (Monthly ₹10,000 SIP on 1st Trading Day of Month)")
        print("=" * 95)
        sip = conn.execute(text("SELECT * FROM v_sip_simulation")).fetchall()
        print(f"{'Type':<10} {'Name':<32} {'Asset Class':<12} {'Months':<8} {'Total Invested':<16} {'Current Value':<16} {'Absolute Gain':<16} {'Abs Return'}")
        print("-" * 125)
        for sp in sip:
            g = f"₹{float(sp.absolute_gain):,.2f}"
            r = f"{float(sp.absolute_return)*100:.2f}%"
            ac = str(sp.asset_class) if sp.asset_class else "-"
            print(f"{sp.simulation_type:<10} {sp.name:<32} {ac:<12} {sp.installments_count:<8} ₹{float(sp.total_invested):<14,.2f} ₹{float(sp.current_sip_value):<14,.2f} {g:<16} {r}")

        print("\n" + "=" * 95)
        print("5. v_data_health_latest (Observability Status)")
        print("=" * 95)
        health = conn.execute(text("SELECT * FROM v_data_health_latest")).fetchall()
        for h in health[:9]:
            print(f"Check: {h.check_name:<32} | Status: [{h.check_status:<5}] | Severity: {h.severity:<8} | Msg: {h.check_message}")
        print()

if __name__ == "__main__":
    main()
