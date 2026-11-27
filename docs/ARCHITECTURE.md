# System Architecture & Pipeline Design

This document details the end-to-end quantitative data architecture, schema structure, data quality enforcement, and automation framework powering the **MF Portfolio Analytics** platform.

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart TD
    subgraph External["External Data Source"]
        API["mfapi.in Open API<br/>(AMFI Daily NAVs)"]
    end

    subgraph Ingestion["Ingestion & Quality Audit"]
        Ingest["pipeline/ingest.py<br/>Incremental Fetcher"]
        DQ["pipeline/quality.py<br/>Automated Quality Engine<br/>(9 Deterministic Checks)"]
        Guard{"Critical<br/>Quality Passed?"}
    end

    subgraph Storage["PostgreSQL Database (analytics schema)"]
        T_Runs[("pipeline_runs")]
        T_DQ[("data_quality_log")]
        T_Funds[("funds & nav_history")]
        T_Port[("portfolios & weights")]
        T_Val[("portfolio_daily_value")]
        V_Views[("11 Analytical Reporting Views<br/>(v_portfolio_summary, v_sip, etc.)")]
    end

    subgraph Engine["Quantitative Portfolio Engine"]
        EngineCalc["pipeline/portfolio_engine.py<br/>Quarterly Rebalancing Engine<br/>(Union Date Spine & Unit Tracking)"]
    end

    subgraph Orchestrator["Pipeline Orchestrator (pipeline/cli.py)"]
        CLI["python -m pipeline.cli run-all<br/>Single Run Tracking & Exit Codes"]
    end

    subgraph Consumption["Analytics & Reporting Layer"]
        Streamlit["dashboard/app.py<br/>Streamlit Multi-Page UI"]
        Excel["pipeline/report.py<br/>Weekly Excel Report (openpyxl)"]
        Exports["exports/*.csv<br/>CSV Data Extracts"]
    end

    API --> Ingest
    Ingest --> T_Funds
    Ingest --> T_Runs
    T_Funds --> DQ
    DQ --> T_DQ
    DQ --> Guard
    Guard -- No (Exit 1) --> Halt["Halt Pipeline & Alert"]
    Guard -- Yes (Exit 0) --> EngineCalc
    T_Funds --> EngineCalc
    T_Port --> EngineCalc
    EngineCalc --> T_Val
    T_Val --> V_Views
    T_Funds --> V_Views
    V_Views --> Streamlit
    V_Views --> Excel
    V_Views --> Exports

    CLI -.-> Ingest
    CLI -.-> DQ
    CLI -.-> EngineCalc
    CLI -.-> Excel
    CLI -.-> Exports
```

---

## 2. Component Breakdown

### 2.1 Ingestion Layer (`pipeline/ingest.py`)
- **Source**: Free public API at `https://api.mfapi.in/mf/{scheme_code}`.
- **Incremental Loading**: Inspects `MAX(nav_date)` per fund in `analytics.nav_history` and only commits newer records.
- **Audit Linking**: Accepts `run_id` to link all row insertion counts to `analytics.pipeline_runs`.
- **Fault Isolation**: If one fund API fails or drops connection, other funds complete successfully.

### 2.2 Quality Assurance Layer (`pipeline/quality.py`)
- Executes 9 deterministic checks across 3 severity tiers:
  1. `api_reachable_and_status_ok` (**CRITICAL**): Live endpoint response and status payload.
  2. `portfolio_weights_sum_to_one` (**CRITICAL**): Asset class allocation sums exactly to 1.0000.
  3. `missing_or_non_positive_nav` (**HIGH**): Assert all NAVs > 0.
  4. `stale_nav` (**HIGH**): Assert latest NAV is within 5 business days of current date.
  5. `duplicate_dates_per_fund` (**HIGH**): Zero duplicate calendar dates.
  6. `portfolio_value_reconciliation` (**HIGH**): Independent mathematical recalculation of portfolio values.
  7. `nav_date_gaps` (**MEDIUM**): Flags calendar gaps > 5 days (real-world AMFI weekend/holiday gaps).
  8. `suspicious_daily_nav_jump` (**MEDIUM**): Flags single-day NAV movements > 10% (corporate actions, bonus units).
  9. `row_count_regression` (**MEDIUM**): Asserts historical rows never decrease across pipeline runs.
- **Fail-Safe Gate**: Any `CRITICAL` failure halts the orchestrator with exit code 1, updating `pipeline_runs.status = 'FAILED'`.

### 2.3 Portfolio Computation Engine (`pipeline/portfolio_engine.py`)
- **Analysis Window**: `2019-09-11` (common inception) to `2026-11-09` (1,767 union trading days).
- **Date Spine**: Built from the union of dates where at least one fund published an NAV.
- **Forward-Fill Alignment**: Missing asset class NAVs forward-filled up to 5 calendar days.
- **Rebalancing Rule**: Reallocates units on the first trading day of January, April, July, and October. Value on rebalance day uses that day's NAV with prior units *before* resetting units for $t+1$.

### 2.4 Database & SQL Views Layer (`sql/01_schema.sql`, `sql/02_views.sql`)
- Dedicated `analytics` schema isolates analytical data from PostgreSQL system tables.
- 11 pre-compiled reporting views compute metrics directly in PostgreSQL, eliminating client-side computation bottlenecks.

### 2.5 Orchestrator & CLI (`pipeline/cli.py`)
- Provides modular subcommands: `check-db`, `init-db`, `ingest`, `quality`, `build-portfolios`, `metrics`, `report`, and `run-all`.
- `run-all` executes the end-to-end pipeline in a single command, tracking execution under a unified `pipeline_runs.run_id`.

### 2.6 Visualization & Delivery
- **Streamlit Dashboard** (`dashboard/app.py`): 4-page interactive quantitative workbench with `@st.cache_data`.
- **Weekly Executive Excel Report** (`pipeline/report.py`): Multi-tab workbook with native conditional formatting and embedded column charts.
- **CSV Data Extracts** (`exports/*.csv`): 6 sanitized CSV files exported automatically on each pipeline run.
