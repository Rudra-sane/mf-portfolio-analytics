# Mutual Fund Portfolio Analytics Pipeline

[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/)
[![PostgreSQL 16](https://img.shields.io/badge/postgresql-16-blue.svg)](https://www.postgresql.org/)
[![Lint: Ruff](https://img.shields.io/badge/lint-ruff-000000.svg)](https://github.com/astral-sh/ruff)

A mutual fund portfolio analytics pipeline built to practise wealth management analytics, using real public NAV data and hypothetical model portfolios.

## What this project does

- **Ingests** daily NAV data for four Direct-Growth mutual funds (large-cap, mid-cap, debt, gold) from the public mfapi.in API. Loading is incremental and idempotent, and every run is logged in a `pipeline_runs` table.
- **Validates** the data with 9 automated quality checks (duplicates, gaps, stale data, suspicious jumps, weight sums and portfolio reconciliation). Critical failures stop the pipeline.
- **Builds** three model portfolios (Conservative, Balanced, Aggressive) plus a Nifty 50 benchmark, with quarterly rebalancing based on units held.
- **Reports** with 11 SQL views (window functions and CTEs) for returns, rolling returns, volatility, drawdown, Sharpe ratio, calendar-year returns, a COVID stress period and SIP simulation. Each metric is cross-checked against an independent pandas calculation.
- **Delivers** a 4-page Streamlit dashboard, a formatted weekly Excel report and 6 CSV extracts.
- **Is tested** with automated tests that run in an isolated schema and refuse to touch a non-local database.
- **Documents** its architecture, data dictionary, metric formulas and scheduling in `docs/`.

*All data is historical and public. The portfolios are hypothetical, with no costs or taxes. This is not investment advice.*

---

## 1. Quantitative Performance Summary (2019-09-11 to 2026-11-09)

Across 1,767 unified trading days (7.16 calendar years from common inception), model portfolios evolved from ₹100,000 initial capital:

| Portfolio | Asset Allocation (L/M/D/G) | End Valuation (₹) | CAGR | Volatility (Ann.) | Max Drawdown | Sharpe ($R_f=5.5\%$) | Excess CAGR vs Bmk |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Conservative** | 20% / 0% / 65% / 15% | **₹203,612.42** | **10.44%** | **4.79%** | **-8.64%** | **0.99** | -2.69% |
| **Balanced** | 35% / 20% / 30% / 15% | **₹267,095.88** | **14.70%** | **9.84%** | **-20.46%** | **0.92** | +1.58% |
| **Aggressive** | 40% / 45% / 5% / 10% | **₹323,096.38** | **17.79%** | **14.75%** | **-31.20%** | **0.84** | +4.67% |
| **Benchmark** | 100% Large Cap | **₹241,842.73** | **13.12%** | **17.66%** | **-38.42%** | **0.49** | 0.00% |

*Constituent Funds*:
- **Large Cap**: UTI Nifty 50 Index Fund Direct-Growth (`120716`)
- **Mid Cap**: Motilal Oswal Nifty Midcap 150 Index Fund Direct-Growth (`147622`)
- **Debt**: HDFC Corporate Bond Fund Direct-Growth (`118987`)
- **Gold**: HDFC Gold ETF Fund of Fund Direct-Growth (`119132`)

---

## 2. Quickstart Guide (Fresh Clone Setup)

### 2.1 Prerequisites
- **Python**: Version `3.11.x`
- **Docker**: Docker Desktop with Linux containers enabled
- **Git**: Installed and available in PATH

### 2.2 Setup Environment
```bash
# 1. Clone repository (replace <your-username> with your actual GitHub username)
git clone https://github.com/<your-username>/mf-portfolio-analytics.git
cd mf-portfolio-analytics

# 2. Create and activate virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

# 3. Install dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

### 2.3 Configure Database
```bash
# 1. Copy sample environment file
cp .env.example .env

# 2. Start PostgreSQL 16 container via Docker Compose
docker compose up -d

# 3. Verify database connectivity
python -m pipeline.cli check-db
```
The local database password `postgres` is for local development only. Use a strong, secret password for any real database.
Docker maps container port 5432 to host port 5433 bound to `127.0.0.1` (`127.0.0.1:5433:5432`) so the database only accepts connections from the local machine.

### 2.4 Initialize Schema & Run Pipeline
```bash
# Initialize schema, funds, and analytical views
python -m pipeline.cli init-db

# Run full end-to-end pipeline (Ingest -> Quality -> Engine -> Views -> Excel)
python -m pipeline.cli run-all
```

### 2.5 Run Automated Verification & Linting
```bash
# Execute complete unit and integration test suite (41 tests)
pytest -v

# Run linting check
ruff check .
```

### 2.6 Launch Streamlit Analytics Dashboard
```bash
streamlit run dashboard/app.py
```
Open [http://localhost:8501](http://localhost:8501) in your browser to view the 4-page dashboard:
1. **Portfolio Summary**: Scorecard cards, Growth-of-₹100,000 interactive chart, and excess return matrix.
2. **Risk & Fund Drill-Down**: Underwater drawdown charts, rolling 90-day volatility, stress period performance, and calendar-year returns.
3. **Pipeline Observability**: Latest ETL run audit status, 9 data quality check badges, and fund freshness.
4. **Monthly SIP Simulator**: ₹10,000 monthly SIP simulation across multi-asset strategies vs individual funds.

---

## 3. CLI Subcommands Reference

The unified CLI entry point is `pipeline/cli.py`:

```bash
python -m pipeline.cli --help

# Individual lifecycle commands:
python -m pipeline.cli check-db        # Test PostgreSQL connection & print target host
python -m pipeline.cli init-db         # Apply DDL schema and compile 11 SQL reporting views
python -m pipeline.cli ingest          # Incrementally fetch latest daily NAVs from mfapi.in
python -m pipeline.cli quality         # Execute 9 deterministic data quality checks
python -m pipeline.cli build-portfolios # Run quarterly rebalancing simulation engine
python -m pipeline.cli metrics         # Export 6 reporting CSV extracts to exports/
python -m pipeline.cli report          # Generate executive formatted Excel report in reports/
python -m pipeline.cli run-all         # Execute full end-to-end orchestrator with single run ID
```

---

## 4. Key Quantitative Engineering Features

1. **Deterministic Data Quality Gate**: 9 automated assertion checks evaluate live endpoint reachability, calendar gaps, non-positive NAVs, allocation weight sums, and row count regressions. Critical failures immediately halt the pipeline with exit code 1.
2. **Independent Mathematical Reconciliation (Check 9)**: Recomputes each portfolio's value from fund NAV ratios since the last rebalance, independently of the engine's unit tracking.
3. **Union Date Spine & Forward Fill**: Robust date alignment across Indian market holidays and weekend closes with strict 5-day forward fill caps.
4. **Isolated Test Framework**: Pytest runs exclusively in a sandboxed `analytics_test` schema against localhost, refusing any cloud host and ensuring zero production schema pollution.

---

## 5. Technical Documentation Index

- [System Architecture & Component Diagram](docs/ARCHITECTURE.md)
- [Data Dictionary & Schema Specification](docs/DATA_DICTIONARY.md)
- [Metric Definitions & Worked Quantitative Calculations](docs/METRICS.md)
- [Quantitative Portfolio Findings](docs/FINDINGS.md)
- [Job Scheduling & Operational Runbook](docs/SCHEDULING.md)
- [JIRA Agile Backlog Import](docs/jira_backlog.csv)

---

## Disclaimer

This project is for educational and portfolio demonstration purposes for wealth management quantitative analytics. Model portfolios are hypothetical strategies. Past performance does not indicate future results. Nothing herein constitutes investment advice. Data is sourced from public AMFI records via `mfapi.in`.
