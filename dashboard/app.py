"""
dashboard/app.py: Streamlit Multi-Page Portfolio Analytics Dashboard.

Enforces Project Design & UI Guidelines:
  - Soft warm canvas theme (canvas background #e6e2b8, crisp white container cards)
  - Container depth with soft shadows and borders for scorecards, tables, and charts
  - Top horizontal navigation bar using st.tabs with deep teal accent (#1e4d58)
  - High-contrast dark typography (#0f172a / #1e293b)
  - Relocated contextual metadata (Analysis Horizon, Rebalancing, Risk-Free Rate, Capital)
  - Clean secrets handling with environment fallback (zero red error banners)
  - Four distinct views:
      1. Portfolio Summary
      2. Risk & Fund Drill-Down
      3. Pipeline Observability
      4. Monthly SIP Simulator
"""
from __future__ import annotations

import os
import pathlib
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text

from pipeline.config import get_schema, load_config, load_env

# -------------------------------------------------------------
# Configuration & Theme
# -------------------------------------------------------------
st.set_page_config(
    page_title="MF Portfolio Analytics",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Custom CSS for soft canvas, card depth, typography, and navigation
st.markdown(
    """
    <style>
    /* Main canvas background */
    .stApp {
        background-color: #e6e2b8 !important;
    }
    header[data-testid="stHeader"] {
        background-color: #e6e2b8 !important;
    }

    /* Completely hide sidebar and collapse toggle */
    [data-testid="stSidebar"], section[data-testid="stSidebar"] {
        display: none !important;
    }
    [data-testid="collapsedControl"] {
        display: none !important;
    }

    /* Main container padding adjustments */
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        padding-left: 2.5rem;
        padding-right: 2.5rem;
        max-width: 1400px;
    }

    /* Typography & Contrast */
    h1, h2, h3, h4, h5, h6 {
        color: #0f172a !important;
        font-weight: 700 !important;
        letter-spacing: -0.01em;
    }
    p, span, label {
        color: #1e293b;
    }

    /* Contextual metadata banner floating card */
    .context-banner {
        background-color: #ffffff;
        border: 1px solid rgba(0, 0, 0, 0.08);
        border-radius: 8px;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
        padding: 12px 20px;
        margin-top: 0.5rem;
        margin-bottom: 1.25rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
        font-size: 0.88rem;
        color: #334155;
    }
    .context-item {
        display: flex;
        align-items: center;
        gap: 6px;
    }
    .context-label {
        font-weight: 700;
        color: #0f172a;
    }

    /* Top horizontal navigation tabs styling */
    .stTabs [data-baseweb="tab-list"] {
        background-color: #ffffff !important;
        border-radius: 8px !important;
        padding: 6px !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04) !important;
        border: 1px solid rgba(0, 0, 0, 0.08) !important;
        gap: 6px !important;
        margin-bottom: 1.5rem !important;
    }
    .stTabs [data-baseweb="tab"] {
        height: 40px;
        white-space: pre-wrap;
        background-color: transparent !important;
        border-radius: 6px !important;
        color: #334155 !important;
        font-weight: 600 !important;
        font-size: 0.92rem !important;
        padding: 6px 18px !important;
        border-bottom: none !important;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1e4d58 !important;
        color: #ffffff !important;
    }
    .stTabs [aria-selected="true"] p {
        color: #ffffff !important;
    }

    /* Container depth: floating white cards with soft shadows */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff !important;
        border: 1px solid rgba(0, 0, 0, 0.08) !important;
        border-radius: 8px !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04) !important;
        padding: 14px 18px !important;
    }

    /* Floating white card for tables */
    [data-testid="stDataFrame"] {
        background-color: #ffffff !important;
        border: 1px solid rgba(0, 0, 0, 0.08) !important;
        border-radius: 8px !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04) !important;
        padding: 8px !important;
    }

    /* Floating white card for charts */
    div.stPlotlyChart {
        background-color: #ffffff !important;
        border: 1px solid rgba(0, 0, 0, 0.08) !important;
        border-radius: 8px !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04) !important;
        padding: 12px !important;
    }

    /* Metric values & labels */
    div[data-testid="stMetricValue"] {
        color: #0f172a !important;
        font-weight: 700 !important;
    }
    div[data-testid="stMetricLabel"] {
        color: #334155 !important;
        font-weight: 600 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -------------------------------------------------------------
# Database Engine Initialization (Clean Secrets Handling)
# -------------------------------------------------------------
@st.cache_resource
def get_db_engine():
    """Initializes SQLAlchemy Engine reading from st.secrets or local .env with fallback."""
    load_env()
    db_url = None

    # Check Streamlit secrets first (safely without triggering UI error banner)
    try:
        if hasattr(st.secrets, "load_if_toml_exists"):
            if st.secrets.load_if_toml_exists() and "DATABASE_URL" in st.secrets:
                db_url = st.secrets["DATABASE_URL"]
        else:
            cwd_secrets = pathlib.Path(".streamlit/secrets.toml")
            user_secrets = pathlib.Path.home() / ".streamlit" / "secrets.toml"
            if cwd_secrets.exists() or user_secrets.exists():
                if "DATABASE_URL" in st.secrets:
                    db_url = st.secrets["DATABASE_URL"]
    except Exception:
        pass

    # Fallback to environment variable
    if not db_url:
        db_url = os.environ.get("DATABASE_URL")

    if not db_url:
        raise ValueError(
            "DATABASE_URL not found. Configure it in .env locally or in Streamlit Cloud secrets."
        )

    # Normalize url driver
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif db_url.startswith("postgresql://") and not db_url.startswith("postgresql+psycopg://"):
        db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

    schema = os.environ.get("MF_SCHEMA", "analytics")
    try:
        cfg = load_config()
        schema = get_schema(cfg)
    except Exception:
        pass

    engine = create_engine(
        db_url,
        pool_size=2,
        max_overflow=1,
        pool_pre_ping=True,
        connect_args={"options": f"-c search_path={schema},public"},
    )
    return engine


# -------------------------------------------------------------
# Cached Query Helpers
# -------------------------------------------------------------
@st.cache_data(ttl=3600)
def load_portfolio_summary():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_portfolio_summary ORDER BY portfolio_id"), conn)


@st.cache_data(ttl=3600)
def load_daily_returns():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_portfolio_daily_returns ORDER BY value_date, portfolio_id"), conn)


@st.cache_data(ttl=3600)
def load_drawdowns():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_portfolio_drawdown ORDER BY value_date, portfolio_id"), conn)


@st.cache_data(ttl=3600)
def load_rolling_returns():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_portfolio_rolling_returns ORDER BY value_date, portfolio_id"), conn)


@st.cache_data(ttl=3600)
def load_calendar_year_returns():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_portfolio_calendar_year_returns ORDER BY cal_year, portfolio_id"), conn)


@st.cache_data(ttl=3600)
def load_stress_period():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_stress_period_performance ORDER BY portfolio_id"), conn)


@st.cache_data(ttl=3600)
def load_sip_simulation():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_sip_simulation ORDER BY simulation_type DESC, id ASC"), conn)


@st.cache_data(ttl=3600)
def load_data_health():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(text("SELECT * FROM v_data_health_latest"), conn)


@st.cache_data(ttl=3600)
def load_fund_counts():
    engine = get_db_engine()
    with engine.connect() as conn:
        return pd.read_sql(
            text(
                """
                SELECT f.fund_id, f.scheme_code, f.scheme_name, f.asset_class,
                       COUNT(nh.nav_date) AS total_rows,
                       MIN(nh.nav_date) AS min_date,
                       MAX(nh.nav_date) AS max_date
                FROM funds f
                LEFT JOIN nav_history nh ON f.fund_id = nh.fund_id
                GROUP BY f.fund_id, f.scheme_code, f.scheme_name, f.asset_class
                ORDER BY f.fund_id;
                """
            ),
            conn,
        )


# Muted, professional institutional palette
COLOR_MAP = {
    "Conservative": "#1e4d58",  # Deep Teal
    "Balanced": "#2e6b56",      # Muted Forest Pine
    "Aggressive": "#a63a2a",    # Terra Cotta Rust
    "Benchmark": "#52525b",     # Charcoal Slate
}

# -------------------------------------------------------------
# Top Header & Relocated Contextual Metadata
# -------------------------------------------------------------
st.title("Mutual Fund Portfolio Analytics")
st.caption("Quantitative Multi-Asset Portfolio Allocation & Performance Attribution Engine")

# Relocated Contextual Project Information
st.markdown(
    """
    <div class="context-banner">
        <div class="context-item"><span class="context-label">Analysis Horizon:</span> 2019-09-11 to 2026-11-09 (1,767 Trading Days)</div>
        <div class="context-item"><span class="context-label">Rebalancing:</span> Quarterly (1st Trading Day of Jan / Apr / Jul / Oct)</div>
        <div class="context-item"><span class="context-label">Risk-Free Rate:</span> 5.50% p.a.</div>
        <div class="context-item"><span class="context-label">Initial Capital:</span> ₹1,00,000</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# -------------------------------------------------------------
# Top Horizontal Navigation Tabs
# -------------------------------------------------------------
tab_summary, tab_risk, tab_observability, tab_sip = st.tabs(
    [
        "Portfolio Summary",
        "Risk & Fund Drill-Down",
        "Pipeline Observability",
        "Monthly SIP Simulator",
    ]
)

# =============================================================
# TAB 1: PORTFOLIO SUMMARY
# =============================================================
with tab_summary:
    st.subheader("Portfolio Summary & Benchmark Comparison")
    st.markdown(
        "Performance scorecard comparing the three quarterly-rebalanced multi-asset model "
        "portfolios against the 100% Nifty 50 Index Fund benchmark from common inception (`2019-09-11`)."
    )

    summary_df = load_portfolio_summary()

    # KPI Scorecard Cards
    cols = st.columns(4)
    for idx, row in summary_df.iterrows():
        with cols[idx]:
            with st.container(border=True):
                p_name = row["portfolio_name"]
                cagr = float(row["cagr"]) * 100.0
                vol = float(row["annualized_volatility"]) * 100.0
                mdd = float(row["max_drawdown"]) * 100.0
                sharpe = float(row["sharpe_ratio"])
                excess = float(row["excess_cagr_vs_benchmark"]) * 100.0

                st.metric(
                    label=f"**{p_name}**",
                    value=f"₹{float(row['end_value']):,.0f}",
                    delta=f"{excess:+.2f}% vs Bmk",
                )
                st.caption(
                    f"**CAGR**: {cagr:.2f}% | **Vol**: {vol:.2f}%\n\n"
                    f"**Max DD**: {mdd:.2f}% | **Sharpe**: {sharpe:.2f}"
                )

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Growth of ₹100,000 Chart
    st.subheader("Growth of ₹1,00,000 Since Inception")
    daily_df = load_daily_returns()
    daily_df["value_date"] = pd.to_datetime(daily_df["value_date"])

    fig_growth = px.line(
        daily_df,
        x="value_date",
        y="portfolio_value",
        color="portfolio_name",
        labels={"value_date": "Date", "portfolio_value": "Portfolio Value (₹)", "portfolio_name": "Portfolio"},
        title="Historical Portfolio Value (Base ₹1,00,000 on 2019-09-11)",
        color_discrete_map=COLOR_MAP,
        template="plotly_white",
    )
    fig_growth.update_layout(
        hovermode="x unified",
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a"),
        xaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
        yaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=50, b=20),
    )
    st.plotly_chart(fig_growth, use_container_width=True)

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Detailed Summary Table
    st.subheader("Performance & Risk Metrics Table")
    display_df = summary_df.copy()
    display_df["Start Value"] = display_df["start_value"].apply(lambda v: f"₹{float(v):,.2f}")
    display_df["End Value"] = display_df["end_value"].apply(lambda v: f"₹{float(v):,.2f}")
    display_df["Total Return"] = display_df["total_return"].apply(lambda v: f"{float(v)*100:+.2f}%")
    display_df["CAGR"] = display_df["cagr"].apply(lambda v: f"{float(v)*100:.2f}%")
    display_df["Ann Volatility"] = display_df["annualized_volatility"].apply(lambda v: f"{float(v)*100:.2f}%")
    display_df["Max Drawdown"] = display_df["max_drawdown"].apply(lambda v: f"{float(v)*100:.2f}%")
    display_df["Sharpe Ratio"] = display_df["sharpe_ratio"].apply(lambda v: f"{float(v):.2f}")
    display_df["Excess CAGR"] = display_df["excess_cagr_vs_benchmark"].apply(lambda v: f"{float(v)*100:+.2f}%")

    out_cols = [
        "portfolio_name",
        "trading_days",
        "Start Value",
        "End Value",
        "Total Return",
        "CAGR",
        "Ann Volatility",
        "Max Drawdown",
        "max_drawdown_date",
        "Sharpe Ratio",
        "Excess CAGR",
    ]
    st.dataframe(
        display_df[out_cols].rename(
            columns={
                "portfolio_name": "Portfolio",
                "trading_days": "Trading Days",
                "max_drawdown_date": "Max DD Date",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


# =============================================================
# TAB 2: RISK & FUND DRILL-DOWN
# =============================================================
with tab_risk:
    st.subheader("Risk & Fund Drill-Down")
    st.markdown(
        "Examines drawdown dynamics, rolling 1-year returns, annual calendar breakdowns, "
        "and portfolio behavior during historical stress regimes."
    )

    sub_tab1, sub_tab2, sub_tab3, sub_tab4 = st.tabs(
        ["Underwater Drawdown", "Rolling 1Y Returns", "Calendar-Year Returns", "Stress Period"]
    )

    with sub_tab1:
        st.subheader("Historical Underwater Drawdown Curve")
        dd_df = load_drawdowns()
        dd_df["value_date"] = pd.to_datetime(dd_df["value_date"])
        dd_df["drawdown_pct"] = dd_df["drawdown"].astype(float) * 100.0

        fig_dd = px.line(
            dd_df,
            x="value_date",
            y="drawdown_pct",
            color="portfolio_name",
            labels={"value_date": "Date", "drawdown_pct": "Drawdown (%)", "portfolio_name": "Portfolio"},
            title="Portfolio Underwater Drawdown Curve (From Rolling Peak)",
            color_discrete_map=COLOR_MAP,
            template="plotly_white",
        )
        fig_dd.update_layout(
            hovermode="x unified",
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a"),
            xaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
            yaxis=dict(ticksuffix="%", gridcolor="#f1f5f9", linecolor="#cbd5e1"),
            margin=dict(l=20, r=20, t=50, b=20),
        )
        st.plotly_chart(fig_dd, use_container_width=True)

    with sub_tab2:
        st.subheader("Rolling 1-Year (252 Trading Days) Return Distribution")
        roll_df = load_rolling_returns().dropna(subset=["return_1y"]).copy()
        roll_df["value_date"] = pd.to_datetime(roll_df["value_date"])
        roll_df["return_1y_pct"] = roll_df["return_1y"].astype(float) * 100.0

        fig_roll = px.line(
            roll_df,
            x="value_date",
            y="return_1y_pct",
            color="portfolio_name",
            labels={"value_date": "Date", "return_1y_pct": "1-Year Rolling Return (%)", "portfolio_name": "Portfolio"},
            title="Rolling 252-Trading-Day Return Horizons",
            color_discrete_map=COLOR_MAP,
            template="plotly_white",
        )
        fig_roll.add_hline(y=0.0, line_dash="dash", line_color="#52525b")
        fig_roll.update_layout(
            hovermode="x unified",
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a"),
            xaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
            yaxis=dict(ticksuffix="%", gridcolor="#f1f5f9", linecolor="#cbd5e1"),
            margin=dict(l=20, r=20, t=50, b=20),
        )
        st.plotly_chart(fig_roll, use_container_width=True)

    with sub_tab3:
        st.subheader("Calendar-Year Returns with Inception & Partial Labels")
        cal_df = load_calendar_year_returns().copy()
        cal_df["calendar_year_return_pct"] = cal_df["calendar_year_return"].astype(float) * 100.0

        fig_cal = px.bar(
            cal_df,
            x="cal_year",
            y="calendar_year_return_pct",
            color="portfolio_name",
            barmode="group",
            labels={"cal_year": "Calendar Year", "calendar_year_return_pct": "Return (%)", "portfolio_name": "Portfolio"},
            title="Annual Calendar Return Comparison (2019 and 2026 flagged as Partial Years)",
            color_discrete_map=COLOR_MAP,
            template="plotly_white",
        )
        fig_cal.update_layout(
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a"),
            xaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
            yaxis=dict(ticksuffix="%", gridcolor="#f1f5f9", linecolor="#cbd5e1"),
            margin=dict(l=20, r=20, t=50, b=20),
        )
        st.plotly_chart(fig_cal, use_container_width=True)

        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

        display_cal = cal_df[[
            "portfolio_name", "cal_year", "year_start_date", "year_end_date", "closing_value", "calendar_year_return_pct", "is_partial_year", "period_label"
        ]].copy()
        display_cal["closing_value"] = display_cal["closing_value"].apply(lambda v: f"₹{float(v):,.2f}")
        display_cal["calendar_year_return_pct"] = display_cal["calendar_year_return_pct"].apply(lambda v: f"{v:+.2f}%")
        st.dataframe(display_cal, use_container_width=True, hide_index=True)

    with sub_tab4:
        st.subheader("COVID-19 Fall Stress Period (2020-02-19 to 2020-03-23)")
        stress_df = load_stress_period().copy()
        stress_df["Start Value"] = stress_df["start_value"].apply(lambda v: f"₹{float(v):,.2f}")
        stress_df["End Value"] = stress_df["end_value"].apply(lambda v: f"₹{float(v):,.2f}")
        stress_df["Trough Value"] = stress_df["trough_value"].apply(lambda v: f"₹{float(v):,.2f}")
        stress_df["Period Return"] = stress_df["period_return"].apply(lambda v: f"{float(v)*100:.2f}%")
        stress_df["Max Stress Drawdown"] = stress_df["max_stress_drawdown"].apply(lambda v: f"{float(v)*100:.2f}%")

        st.dataframe(
            stress_df[[
                "portfolio_name", "stress_event", "start_date", "end_date", "Start Value", "End Value", "Trough Value", "Period Return", "Max Stress Drawdown"
            ]],
            use_container_width=True,
            hide_index=True,
        )


# =============================================================
# TAB 3: PIPELINE OBSERVABILITY
# =============================================================
with tab_observability:
    st.subheader("Pipeline Observability & Data Quality Log")
    st.markdown(
        "Real-time pipeline monitoring tracking automated quality gates, "
        "reconciliation status, and schema row count integrity."
    )

    health_df = load_data_health()
    counts_df = load_fund_counts()

    # Pipeline Run Status Banner Cards
    if not health_df.empty:
        latest_run_id = health_df.iloc[0]["latest_run_id"]
        run_status = health_df.iloc[0]["run_status"]
        rows_inserted = health_df.iloc[0]["rows_inserted"]
        run_time = health_df.iloc[0]["run_finished_at"]

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            with st.container(border=True):
                st.metric("Latest Run ID", str(latest_run_id) if pd.notnull(latest_run_id) else "None")
        with col2:
            with st.container(border=True):
                st.metric("Run Status", str(run_status))
        with col3:
            with st.container(border=True):
                st.metric("Rows Ingested", f"{int(rows_inserted):,}" if pd.notnull(rows_inserted) else "0")
        with col4:
            with st.container(border=True):
                st.metric("Last Completed", str(run_time)[:19] if pd.notnull(run_time) else "N/A")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Data Quality Checks Table
    st.subheader("Data Quality Audit Log (v_data_health_latest)")
    if not health_df.empty and health_df["check_name"].notnull().any():
        dq_display = health_df[[
            "check_name", "severity", "check_status", "check_message", "checked_at"
        ]].dropna(subset=["check_name"]).copy()

        def style_status(val):
            if val == "PASS":
                return "background-color: #d4edda; color: #155724; font-weight: bold;"
            elif val == "WARN":
                return "background-color: #fff3cd; color: #856404; font-weight: bold;"
            elif val == "FAIL":
                return "background-color: #f8d7da; color: #721c24; font-weight: bold;"
            return "background-color: #e2e3e5; color: #383d41;"

        st.dataframe(
            dq_display.style.map(style_status, subset=["check_status"]),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No data quality checks currently logged.")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # In-Window Row Count per Fund
    st.subheader("Production Fund Row Counts & Range")
    st.dataframe(
        counts_df[[
            "scheme_code", "asset_class", "scheme_name", "total_rows", "min_date", "max_date"
        ]],
        use_container_width=True,
        hide_index=True,
    )


# =============================================================
# TAB 4: MONTHLY SIP SIMULATOR
# =============================================================
with tab_sip:
    st.subheader("Monthly SIP Simulator")
    st.markdown(
        "Simulates a monthly systematic investment executed on the first trading day "
        "of each calendar month across model portfolios and constituent asset classes."
    )

    sip_df = load_sip_simulation().copy()

    st.subheader("Cumulative SIP Simulation Results (₹10,000 / Month)")
    sip_display = sip_df.copy()
    sip_display["Total Invested"] = sip_display["total_invested"].apply(lambda v: f"₹{float(v):,.2f}")
    sip_display["Current Value"] = sip_display["current_sip_value"].apply(lambda v: f"₹{float(v):,.2f}")
    sip_display["Absolute Gain"] = sip_display["absolute_gain"].apply(lambda v: f"₹{float(v):,.2f}")
    sip_display["Absolute Return"] = sip_display["absolute_return"].apply(lambda v: f"{float(v)*100:+.2f}%")
    sip_display["Cumulative Units"] = sip_display["cumulative_units"].apply(lambda v: f"{float(v):,.4f}")
    sip_display["Latest Unit Price"] = sip_display["latest_unit_price"].apply(lambda v: f"₹{float(v):,.4f}")

    st.dataframe(
        sip_display[[
            "simulation_type", "name", "asset_class", "installments_count", "Total Invested", "Cumulative Units", "Latest Unit Price", "Current Value", "Absolute Gain", "Absolute Return"
        ]].rename(columns={"simulation_type": "Type", "name": "Plan Name", "asset_class": "Asset Class", "installments_count": "Months"}),
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Bar chart of ending value
    fig_sip = px.bar(
        sip_df,
        x="name",
        y="current_sip_value",
        color="simulation_type",
        color_discrete_map={"portfolio": "#1e4d58", "fund": "#a63a2a"},
        labels={"name": "Investment Strategy", "current_sip_value": "Ending SIP Value (₹)", "simulation_type": "Category"},
        title="Comparison of Total Accumulated SIP Wealth (₹8,70,000 Invested over 87 Months)",
        template="plotly_white",
    )
    fig_sip.update_layout(
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a"),
        xaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
        yaxis=dict(gridcolor="#f1f5f9", linecolor="#cbd5e1"),
        margin=dict(l=20, r=20, t=50, b=20),
    )
    st.plotly_chart(fig_sip, use_container_width=True)
