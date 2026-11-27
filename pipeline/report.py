"""
pipeline/report.py: Automated Weekly Excel Report Generator.

Enforces Project Design (PROJECT_INFO.md Section 13):
  - Sheets: Summary, Returns, Risk, Calendar Years, Data Health, Assumptions
  - Visuals: Embedded native chart on Summary sheet
  - Professional formatting: Frozen header panes, accounting currency formats,
    percentages, conditional cell highlighting (green for PASS, yellow for WARN, red for FAIL),
    and benchmark gap columns on the Returns sheet.
"""
from __future__ import annotations

import datetime
from pathlib import Path
import pandas as pd
from sqlalchemy import text
import xlsxwriter

from pipeline.config import get_schema, load_config, load_env
from pipeline.db import create_db_engine


def generate_weekly_report(output_path: Path | None = None) -> Path:
    """
    Generates a production-quality multi-tab Excel workbook.
    """
    load_env()
    config = load_config()
    schema = get_schema(config)
    engine = create_db_engine(schema=schema)

    project_root = Path(__file__).resolve().parent.parent
    if output_path is None:
        reports_dir = project_root / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        output_path = reports_dir / "mf_portfolio_analytics_weekly_report.xlsx"

    with engine.connect() as conn:
        summary_df = pd.read_sql(text("SELECT * FROM v_portfolio_summary ORDER BY portfolio_id"), conn)
        rolling_df = pd.read_sql(text("SELECT * FROM v_portfolio_rolling_returns ORDER BY value_date, portfolio_id"), conn)
        cal_df = pd.read_sql(text("SELECT * FROM v_portfolio_calendar_year_returns ORDER BY cal_year, portfolio_id"), conn)
        stress_df = pd.read_sql(text("SELECT * FROM v_stress_period_performance ORDER BY portfolio_id"), conn)
        health_df = pd.read_sql(text("SELECT * FROM v_data_health_latest"), conn)
        alloc_df = pd.read_sql(
            text(
                """
                SELECT p.name AS portfolio_name, f.scheme_name, f.asset_class, pa.target_weight
                FROM portfolio_allocations pa
                JOIN portfolios p ON pa.portfolio_id = p.portfolio_id
                JOIN funds f ON pa.fund_id = f.fund_id
                ORDER BY pa.portfolio_id, pa.fund_id;
                """
            ),
            conn,
        )

    # Latest rolling snapshot per portfolio
    latest_rolling = rolling_df.groupby("portfolio_id").last().reset_index()

    # Extract benchmark row to compute benchmark gaps
    bmk_row = latest_rolling[latest_rolling["portfolio_name"] == "Benchmark"]
    b_1m = float(bmk_row["return_1m"].iloc[0]) if not bmk_row.empty and pd.notnull(bmk_row["return_1m"].iloc[0]) else 0.0
    b_3m = float(bmk_row["return_3m"].iloc[0]) if not bmk_row.empty and pd.notnull(bmk_row["return_3m"].iloc[0]) else 0.0
    b_6m = float(bmk_row["return_6m"].iloc[0]) if not bmk_row.empty and pd.notnull(bmk_row["return_6m"].iloc[0]) else 0.0
    b_1y = float(bmk_row["return_1y"].iloc[0]) if not bmk_row.empty and pd.notnull(bmk_row["return_1y"].iloc[0]) else 0.0

    # Build Workbook with xlsxwriter
    workbook = xlsxwriter.Workbook(str(output_path))

    # Formats
    fmt_title = workbook.add_format({
        "bold": True, "font_size": 14, "font_color": "#0B2545", "bottom": 2, "bottom_color": "#0B2545"
    })
    fmt_subtitle = workbook.add_format({
        "italic": True, "font_size": 10, "font_color": "#555555"
    })
    fmt_header = workbook.add_format({
        "bold": True, "bg_color": "#0B2545", "font_color": "#FFFFFF", "border": 1, "align": "center", "valign": "vcenter"
    })
    fmt_text = workbook.add_format({"border": 1, "valign": "vcenter"})
    fmt_text_center = workbook.add_format({"border": 1, "align": "center", "valign": "vcenter"})
    fmt_currency_int = workbook.add_format({"border": 1, "num_format": "₹#,##0", "align": "right", "valign": "vcenter"})
    fmt_pct = workbook.add_format({"border": 1, "num_format": "0.00%", "align": "right", "valign": "vcenter"})
    fmt_pct_signed = workbook.add_format({"border": 1, "num_format": "+0.00%;-0.00%;0.00%", "align": "right", "valign": "vcenter"})
    fmt_num = workbook.add_format({"border": 1, "num_format": "0.00", "align": "right", "valign": "vcenter"})
    fmt_date = workbook.add_format({"border": 1, "num_format": "yyyy-mm-dd", "align": "center", "valign": "vcenter"})

    # Health check status formats
    fmt_pass = workbook.add_format({
        "border": 1, "bg_color": "#D4EDDA", "font_color": "#155724", "bold": True, "align": "center"
    })
    fmt_warn = workbook.add_format({
        "border": 1, "bg_color": "#FFF3CD", "font_color": "#856404", "bold": True, "align": "center"
    })
    fmt_fail = workbook.add_format({
        "border": 1, "bg_color": "#F8D7DA", "font_color": "#721C24", "bold": True, "align": "center"
    })

    # -------------------------------------------------------------
    # 1. Summary Sheet
    # -------------------------------------------------------------
    ws_sum = workbook.add_worksheet("Summary")
    ws_sum.freeze_panes(4, 0)
    ws_sum.set_column(0, 0, 18)
    ws_sum.set_column(1, 12, 15)

    ws_sum.write(0, 0, "Mutual Fund Portfolio Analytics — Weekly Executive Summary", fmt_title)
    ws_sum.write(1, 0, f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')} | Analysis Period: 2019-09-11 to 2026-11-09", fmt_subtitle)

    headers_sum = [
        "Portfolio", "Start Date", "End Date", "Trading Days", "Start Value", "End Value",
        "Total Return", "CAGR", "Ann Volatility", "Max Drawdown", "Max DD Date", "Sharpe", "Excess CAGR"
    ]
    for col_idx, h in enumerate(headers_sum):
        ws_sum.write(3, col_idx, h, fmt_header)

    for r_idx, row in summary_df.iterrows():
        r = r_idx + 4
        ws_sum.write(r, 0, str(row["portfolio_name"]), fmt_text)
        ws_sum.write(r, 1, str(row["start_date"]), fmt_date)
        ws_sum.write(r, 2, str(row["end_date"]), fmt_date)
        ws_sum.write(r, 3, int(row["trading_days"]), fmt_text_center)
        ws_sum.write(r, 4, float(row["start_value"]), fmt_currency_int)
        ws_sum.write(r, 5, float(row["end_value"]), fmt_currency_int)
        ws_sum.write(r, 6, float(row["total_return"]), fmt_pct)
        ws_sum.write(r, 7, float(row["cagr"]), fmt_pct)
        ws_sum.write(r, 8, float(row["annualized_volatility"]), fmt_pct)
        ws_sum.write(r, 9, float(row["max_drawdown"]), fmt_pct)
        ws_sum.write(r, 10, str(row["max_drawdown_date"]), fmt_date)
        ws_sum.write(r, 11, float(row["sharpe_ratio"]), fmt_num)
        ws_sum.write(r, 12, float(row["excess_cagr_vs_benchmark"]), fmt_pct_signed)

    # Chart on Summary Sheet: Ending Portfolio Value
    chart = workbook.add_chart({"type": "column"})
    chart.add_series({
        "name": "=Summary!$F$4",
        "categories": "=Summary!$A$5:$A$8",
        "values": "=Summary!$F$5:$F$8",
        "fill": {"color": "#1B4965"},
    })
    chart.set_title({"name": "Ending Portfolio Value (Base ₹1,00,000 on 2019-09-11)"})
    chart.set_x_axis({"name": "Portfolio"})
    chart.set_y_axis({"name": "Current Value (₹)", "major_gridlines": {"visible": True}})
    chart.set_legend({"none": True})
    chart.set_size({"width": 680, "height": 340})
    ws_sum.insert_chart("A11", chart)

    # -------------------------------------------------------------
    # 2. Returns Sheet (with Benchmark Gap columns)
    # -------------------------------------------------------------
    ws_ret = workbook.add_worksheet("Returns")
    ws_ret.freeze_panes(4, 0)
    ws_ret.set_column(0, 0, 18)
    ws_ret.set_column(1, 10, 15)

    ws_ret.write(0, 0, "Rolling Horizon Portfolio Returns & Benchmark Gap (Latest Snapshot)", fmt_title)
    ws_ret.write(1, 0, "Computed as point-to-point percentage changes across trading-day horizons alongside benchmark gaps", fmt_subtitle)

    headers_ret = [
        "Portfolio", "As of Date", "Current Value",
        "1M (21d)", "3M (63d)", "6M (126d)", "1Y (252d)",
        "1M vs Bmk", "3M vs Bmk", "6M vs Bmk", "1Y vs Bmk"
    ]
    for col_idx, h in enumerate(headers_ret):
        ws_ret.write(3, col_idx, h, fmt_header)

    for r_idx, row in latest_rolling.iterrows():
        r = r_idx + 4
        ret_1m = float(row["return_1m"]) if pd.notnull(row["return_1m"]) else 0.0
        ret_3m = float(row["return_3m"]) if pd.notnull(row["return_3m"]) else 0.0
        ret_6m = float(row["return_6m"]) if pd.notnull(row["return_6m"]) else 0.0
        ret_1y = float(row["return_1y"]) if pd.notnull(row["return_1y"]) else 0.0

        gap_1m = ret_1m - b_1m
        gap_3m = ret_3m - b_3m
        gap_6m = ret_6m - b_6m
        gap_1y = ret_1y - b_1y

        ws_ret.write(r, 0, str(row["portfolio_name"]), fmt_text)
        ws_ret.write(r, 1, str(row["value_date"]), fmt_date)
        ws_ret.write(r, 2, float(row["portfolio_value"]), fmt_currency_int)
        ws_ret.write(r, 3, ret_1m, fmt_pct)
        ws_ret.write(r, 4, ret_3m, fmt_pct)
        ws_ret.write(r, 5, ret_6m, fmt_pct)
        ws_ret.write(r, 6, ret_1y, fmt_pct)
        ws_ret.write(r, 7, gap_1m, fmt_pct_signed)
        ws_ret.write(r, 8, gap_3m, fmt_pct_signed)
        ws_ret.write(r, 9, gap_6m, fmt_pct_signed)
        ws_ret.write(r, 10, gap_1y, fmt_pct_signed)

    # -------------------------------------------------------------
    # 3. Risk Sheet
    # -------------------------------------------------------------
    ws_risk = workbook.add_worksheet("Risk")
    ws_risk.freeze_panes(4, 0)
    ws_risk.set_column(0, 1, 20)
    ws_risk.set_column(2, 8, 16)

    ws_risk.write(0, 0, "Historical Stress Regimes & Downside Risk Analysis", fmt_title)
    ws_risk.write(1, 0, "Peak-to-trough drawdowns and acute COVID-19 fall performance", fmt_subtitle)

    headers_stress = ["Portfolio", "Stress Event", "Start Date", "End Date", "Start Value", "End Value", "Trough Value", "Period Return", "Max Stress DD"]
    for col_idx, h in enumerate(headers_stress):
        ws_risk.write(3, col_idx, h, fmt_header)

    for r_idx, row in stress_df.iterrows():
        r = r_idx + 4
        ws_risk.write(r, 0, str(row["portfolio_name"]), fmt_text)
        ws_risk.write(r, 1, str(row["stress_event"]), fmt_text)
        ws_risk.write(r, 2, str(row["start_date"]), fmt_date)
        ws_risk.write(r, 3, str(row["end_date"]), fmt_date)
        ws_risk.write(r, 4, float(row["start_value"]), fmt_currency_int)
        ws_risk.write(r, 5, float(row["end_value"]), fmt_currency_int)
        ws_risk.write(r, 6, float(row["trough_value"]), fmt_currency_int)
        ws_risk.write(r, 7, float(row["period_return"]), fmt_pct)
        ws_risk.write(r, 8, float(row["max_stress_drawdown"]), fmt_pct)

    # -------------------------------------------------------------
    # 4. Calendar Years Sheet
    # -------------------------------------------------------------
    ws_cal = workbook.add_worksheet("Calendar Years")
    ws_cal.freeze_panes(4, 0)
    ws_cal.set_column(0, 0, 18)
    ws_cal.set_column(1, 4, 14)
    ws_cal.set_column(5, 5, 45)

    ws_cal.write(0, 0, "Annual Calendar Returns & Partial-Year Breakdown", fmt_title)
    ws_cal.write(1, 0, "Audited annual returns explicitly distinguishing partial years (2019, 2026) from full calendar years", fmt_subtitle)

    headers_cal = ["Portfolio", "Calendar Year", "Opening Date", "Closing Date", "Closing Value", "Calendar Return", "Period Classification"]
    for col_idx, h in enumerate(headers_cal):
        ws_cal.write(3, col_idx, h, fmt_header)

    for r_idx, row in cal_df.iterrows():
        r = r_idx + 4
        ws_cal.write(r, 0, str(row["portfolio_name"]), fmt_text)
        ws_cal.write(r, 1, int(row["cal_year"]), fmt_text_center)
        ws_cal.write(r, 2, str(row["year_start_date"]), fmt_date)
        ws_cal.write(r, 3, str(row["year_end_date"]), fmt_date)
        ws_cal.write(r, 4, float(row["closing_value"]), fmt_currency_int)
        ws_cal.write(r, 5, float(row["calendar_year_return"]), fmt_pct)
        ws_cal.write(r, 6, str(row["period_label"]), fmt_text)

    # -------------------------------------------------------------
    # 5. Data Health Sheet
    # -------------------------------------------------------------
    ws_dq = workbook.add_worksheet("Data Health")
    ws_dq.freeze_panes(4, 0)
    ws_dq.set_column(0, 0, 32)
    ws_dq.set_column(1, 2, 14)
    ws_dq.set_column(3, 3, 50)
    ws_dq.set_column(4, 4, 20)

    ws_dq.write(0, 0, "Automated Data Quality Audit Log (v_data_health_latest)", fmt_title)
    ws_dq.write(1, 0, "Production monitoring gate status for pipeline ingestion and reconciliation", fmt_subtitle)

    headers_dq = ["Quality Check Name", "Severity", "Audit Status", "Diagnostic Details", "Checked At"]
    for col_idx, h in enumerate(headers_dq):
        ws_dq.write(3, col_idx, h, fmt_header)

    for r_idx, row in health_df.iterrows():
        r = r_idx + 4
        ws_dq.write(r, 0, str(row["check_name"]), fmt_text)
        ws_dq.write(r, 1, str(row["severity"]), fmt_text_center)

        status_str = str(row["check_status"]).upper()
        if status_str == "PASS":
            ws_dq.write(r, 2, status_str, fmt_pass)
        elif status_str == "WARN":
            ws_dq.write(r, 2, status_str, fmt_warn)
        elif status_str == "FAIL":
            ws_dq.write(r, 2, status_str, fmt_fail)
        else:
            ws_dq.write(r, 2, status_str, fmt_text_center)

        ws_dq.write(r, 3, str(row["check_message"]), fmt_text)
        ws_dq.write(r, 4, str(row["checked_at"])[:19] if pd.notnull(row["checked_at"]) else "N/A", fmt_text_center)

    # -------------------------------------------------------------
    # 6. Assumptions Sheet
    # -------------------------------------------------------------
    ws_assump = workbook.add_worksheet("Assumptions")
    ws_assump.set_column(0, 0, 22)
    ws_assump.set_column(1, 1, 45)
    ws_assump.set_column(2, 3, 16)

    ws_assump.write(0, 0, "Model Portfolio Assumptions & Governance Specifications", fmt_title)
    ws_assump.write(1, 0, "All business assumptions configured centrally via config.yaml", fmt_subtitle)

    ws_assump.write(3, 0, "Portfolio Target Allocations", fmt_title)
    headers_alloc = ["Portfolio", "Scheme Name", "Asset Class", "Target Weight"]
    for col_idx, h in enumerate(headers_alloc):
        ws_assump.write(4, col_idx, h, fmt_header)

    for r_idx, row in alloc_df.iterrows():
        r = r_idx + 5
        ws_assump.write(r, 0, str(row["portfolio_name"]), fmt_text)
        ws_assump.write(r, 1, str(row["scheme_name"]), fmt_text)
        ws_assump.write(r, 2, str(row["asset_class"]), fmt_text_center)
        ws_assump.write(r, 3, float(row["target_weight"]), fmt_pct)

    # Narrative Assumptions
    r_start = len(alloc_df) + 7
    ws_assump.write(r_start, 0, "Key Operational & Modeling Assumptions:", fmt_title)

    assumptions_list = [
        ("Starting Capital", "₹1,00,000 lump sum on common inception date 2019-09-11."),
        ("Rebalance Frequency", "Quarterly on the first trading day of January, April, July, and October."),
        ("Trading Days Convention", "252 trading days per year for annualizing volatility and daily arithmetic Sharpe ratio."),
        ("Risk-Free Rate", "5.50% annual rate based on prevailing RBI policy repo rate benchmark."),
        ("Transaction Costs & Taxes", "Zero transaction friction, exit loads, or capital gains tax modeled (gross total return basis)."),
        ("April 1 Rebalance Assumption", "Indian debt markets close on April 1 (Annual Bank Account Closing Day). Debt NAVs forward-filled from March 31."),
        ("Saturday in Spine", "AMFI published NAVs for Debt and Gold on Saturday 2023-09-30 (half-year close). Equity funds forward-filled from Friday 2023-09-29."),
        ("Regulatory Disclaimer", "For analytical and training purposes only. Past performance is no guarantee of future returns. Not investment advice."),
    ]

    for idx, (param, desc) in enumerate(assumptions_list):
        row_num = r_start + 2 + idx
        ws_assump.write(row_num, 0, param, fmt_header)
        ws_assump.write(row_num, 1, desc, fmt_text)

    workbook.close()
    return output_path


if __name__ == "__main__":
    out = generate_weekly_report()
    print(f"Weekly report generated successfully at: {out}")
