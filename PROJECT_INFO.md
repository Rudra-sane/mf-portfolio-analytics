# Model Portfolio Analytics Pipeline: Project Information

> Put this file in the root of your repo. It is the single source of truth for scope, data, formulas, schema and requirements.

---

## 1. One-line summary

An automated pipeline that pulls **real, live Indian mutual fund NAV data** from a free API, stores it in **PostgreSQL**, checks the **data quality**, calculates **return / risk / benchmark metrics in SQL**, and publishes **dashboards and a weekly Excel report** for three hypothetical model portfolios (Conservative, Balanced, Aggressive). It is built and tested locally using Docker Compose (PostgreSQL), with automated quality audits, unit and integration tests, and interactive dashboard views.

## 3. Plain-language glossary

- **Mutual fund:** a shared basket of investments run by an expert.
- **NAV (Net Asset Value):** the price of one unit (slice) of the fund, published once per business day.
- **Portfolio:** all the funds someone holds together.
- **Model portfolio:** a ready-made recipe of funds and percentages (for example Conservative, Balanced, Aggressive).
- **Asset class:** the type of investment (large-cap equity, mid-cap equity, debt, gold).
- **Return:** percentage growth over a period.
- **CAGR:** the average yearly growth rate over several years.
- **Volatility:** how bumpy the ride is (standard deviation of daily returns, annualised).
- **Drawdown:** the fall from the highest value so far. **Max drawdown** is the worst such fall.
- **Sharpe ratio:** return earned per unit of risk, after subtracting a "safe" return.
- **Benchmark:** the yardstick you compare against (for example Nifty 50).
- **Rebalancing:** resetting the portfolio back to its target percentages.
- **SIP:** a fixed amount invested every month.
- **AUM:** total money managed. Here it is represented by the notional portfolio value.
- **ETL:** extract (fetch from the API), transform (clean and calculate), load (store in the database).
- **CI/CD:** automatic checks and automatic runs of code. Here, GitHub Actions tests the code on pull requests and commits.
- **Managed database:** a database run by a provider, so you do not install or maintain the server yourself.
- **Secret:** a password or connection string that must never be committed to the repo. Stored in `.env` locally.

## 4. Scope

**In scope**
- Live ingestion of daily NAVs for about 5 to 6 funds plus one benchmark
- PostgreSQL schema, views, an incremental load and run logging
- Data quality checks with a log table
- Three model portfolios with a quarterly rebalancing engine
- Metrics: returns, volatility, drawdown, Sharpe, CAGR, benchmark comparison, calendar-year returns, SIP simulation
- Streamlit dashboard, dashboard-ready CSV extracts
- Weekly Excel report
- Tests, README, requirements and user stories

**Out of scope**
- Investment advice, fund recommendations or predictions
- Real client data
- Taxes, exit loads and transaction costs (documented as assumptions)
- Live trading
- Paid hosting, servers or commercial infrastructure

## 5. Data sources

### 5.1 Fund NAVs: mfapi.in (free, no API key)
- Search by name: `GET https://api.mfapi.in/mf/search?q=<text>` returns a list of `{schemeCode, schemeName}`.
- Full history: `GET https://api.mfapi.in/mf/<schemeCode>` returns `{ "meta": {fund_house, scheme_type, scheme_category, scheme_code, scheme_name, ...}, "data": [ {"date": "DD-MM-YYYY", "nav": "123.4567"}, ... ], "status": "SUCCESS" }`.
- The `data` list is **newest first**. Dates are text in `DD-MM-YYYY` and NAVs are text. Convert both.
- Source data is based on AMFI. The API is community-run and unofficial, so **verify the response shape and terms of use at the start**, cache results, retry with backoff, and handle failure gracefully.
- Use **Growth** option funds (not IDCW or Dividend), so NAV growth approximates total return. Prefer **Direct** plans.

### 5.2 Benchmark
- Default: a **Nifty 50 index fund (Direct, Growth)** NAV from mfapi.in as a benchmark proxy. This avoids a second fragile data source.
- Optional extra: Nifty 50 index level via `yfinance` (ticker `^NSEI`). yfinance is unofficial, so make it optional and cache the data.

### 5.3 Risk-free rate
- A configurable annual rate in `config.yaml` (suggested starting value is about 6.5%). It is an **assumption**; the user should check a current figure (for example the 91-day T-bill yield or the repo rate) and state the value and date in the README.

## 6. Model portfolios (assumptions: edit in `config.yaml`)

| Asset class | Conservative | Balanced | Aggressive |
|---|---|---|---|
| Large-cap (Nifty 50 index fund) | 20% | 35% | 40% |
| Mid-cap (Nifty Midcap 150 index fund or a mid-cap fund) | 0% | 20% | 45% |
| Debt (short-duration, corporate bond or gilt fund) | 65% | 30% | 5% |
| Gold (gold fund or gold FoF) | 15% | 15% | 10% |

- Each asset class maps to **one** fund (4 funds) plus the benchmark. The agent proposes candidate funds with codes, and **the user approves them**.
- Starting amount: ₹1,00,000. Rebalancing: **quarterly** on the first trading day of Jan/Apr/Jul/Oct (configurable: `none`, `monthly`, `quarterly`, `yearly`).
- **Known Assumption (April 1 Rebalance):** On 1 April in 2020, 2021, 2022, 2024, 2025, and 2026 (Annual Bank Account Closing Day), Indian debt funds publish no NAV while equity and gold funds trade. Under the default date-alignment rule, the portfolio engine rebalances on 1 April using a forward-filled debt NAV from 31 March.
  *Proposed Alternative for Production:* Rebalance on the *first calendar day of the quarter on which all constituent funds publish native (non-forward-filled) NAVs* (e.g. April 2 or 3), or on the final universal trading day of the preceding quarter (e.g. March 31).
- No costs or taxes. Weights must sum to 1.0 for each portfolio (a data quality check).
- A fifth "portfolio" called **Benchmark** holds 100% in the benchmark fund so everything compares in one table.
- The analysis start date is the **latest launch date among the selected funds**, or a `analysis_start_date` in config if later. Aim for **5 or more years** of common history so that the COVID-19 fall (Feb to Mar 2020) is included.

## 7. Date alignment rules

- NAVs exist only on business days, and funds can differ on holidays.
- Build a price table on the **union of dates** where at least one tracked fund published an NAV on or after the common start date.
- The union-of-dates spine includes dates where only some funds published (for example, equity/commodity exchange trading days when debt clearing was closed), so other tracked funds are forward-filled on those dates if their gap is **up to 5 calendar days**.
- Universal non-trading weekends (Saturday and Sunday) are not trading days for any fund and are excluded from the calendar spine.
- Any longer gap (> 5 calendar days) is **not** filled and is **logged as a data quality issue**.
- Drop any date before all funds have started.
- Use 252 trading days per year for annualisation and state that in the README.

## 8. Metric definitions (the code and SQL must match these)

| Metric | Definition |
|---|---|
| Daily return | `value_t / value_(t-1) - 1` |
| Rolling return (1M / 3M / 6M / 1Y) | `value_t / value_(t-N) - 1` with N = 21 / 63 / 126 / 252 trading days |
| CAGR | `(end / start) ^ (365.25 / calendar_days) - 1` |
| Annualised volatility | `stddev_samp(daily_return) * sqrt(252)` (full period and rolling 90-day) |
| Drawdown | `value_t / max(value up to t) - 1` |
| Max drawdown | minimum drawdown over the period, plus its date |
| Sharpe ratio | `(mean(daily_return) * 252 - risk_free) / (stddev_samp(daily_return) * sqrt(252))` |
| Excess return vs benchmark | `portfolio CAGR - benchmark CAGR` |
| Calendar-year return | last value of the year divided by the last value of the previous year, minus 1 |
| SIP value | monthly amount (default ₹10,000) invested on the first trading day of each month; units = amount / NAV; value = cumulative units x latest NAV; also report total invested and absolute gain |

**Validation rule:** every SQL metric must be cross-checked in a pytest test against an independent pandas calculation (tolerance of 1e-6).

## 9. Database design (PostgreSQL)

**Schema namespace:** all tables and views live in a dedicated schema (default name `analytics`, set in `config.yaml`), not in `public`. This keeps the project tidy. The table names below are written without the prefix.

**Tables**
- `funds(fund_id PK, scheme_code UNIQUE, scheme_name, fund_house, scheme_category, asset_class, is_benchmark, created_at)`
- `nav_history(fund_id FK, nav_date, nav NUMERIC(18,6), source, fetched_at, PRIMARY KEY(fund_id, nav_date))`
- `portfolios(portfolio_id PK, name UNIQUE, description, initial_amount, rebalance_frequency)`
- `portfolio_allocations(portfolio_id FK, fund_id FK, target_weight NUMERIC(5,4) CHECK (target_weight >= 0 AND target_weight <= 1), PRIMARY KEY(portfolio_id, fund_id))`
- `portfolio_daily_value(portfolio_id FK, value_date, portfolio_value NUMERIC(18,6), is_rebalance_day BOOLEAN, PRIMARY KEY(portfolio_id, value_date))`
- `pipeline_runs(run_id PK, started_at, finished_at, status, funds_requested, funds_succeeded, rows_inserted, error_message)`
- `data_quality_log(check_id PK, run_id FK, check_name, fund_id NULL, severity, status, details JSONB, checked_at)` [status: PASS, WARN, FAIL, SKIPPED]
*(Note: NAV and portfolio value precision widened to NUMERIC(18,6) because real mfapi.in feed data carries up to 5 decimal places).*

**Views** (the reporting layer, written with CTEs and window functions)
- `v_fund_daily_returns`
- `v_fund_rolling_returns` (1M, 3M, 6M, 1Y using `LAG`)
- `v_portfolio_daily_returns`
- `v_portfolio_rolling_returns`
- `v_portfolio_rolling_volatility` (90-day)
- `v_portfolio_drawdown` (running peak and drawdown)
- `v_portfolio_summary` (CAGR, volatility, max drawdown, Sharpe, excess return vs benchmark)
- `v_portfolio_calendar_year_returns`
- `v_stress_period_performance` (COVID fall 2020-02-19 to 2020-03-23, with the dates configurable)
- `v_sip_simulation`
- `v_data_health_latest` (latest run status and open data quality issues)

**Indexes:** `nav_history(nav_date)`, `portfolio_daily_value(value_date)`.

**Ad-hoc query library** (`sql/adhoc/`): 10 documented example questions, such as "Which fund had the worst 3-month return?", "On how many days did Aggressive lose more than 2%?" and "What was each portfolio's value on 31 March 2020?".

## 10. Data quality checks

| Check | Severity | Rule |
|---|---|---|
| API reachable and status OK | Critical | HTTP 200 and `status == SUCCESS` |
| Duplicate dates per fund | High | `(fund_id, nav_date)` must be unique |
| Missing or non-positive NAV | High | NAV is null, zero or negative |
| Stale NAV | High | Latest NAV date is more than 5 days old |
| Gaps in dates | Medium | Gap of more than 5 calendar days between consecutive NAVs |
| Suspicious jump | Medium | Absolute daily move above 10% (or a configurable value) |
| Weights sum to 1.0 | Critical | Per portfolio, within 1e-6 |
| Row count regression | Medium | A fund has fewer rows than in the previous run |
| Portfolio value reconciliation | High | Recomputed portfolio value differs from stored value |

Every run writes results (PASS, WARN or FAIL) to `data_quality_log`. The report and dashboard show them.

## 11. Pipeline flow

0. `check-db` confirms the connection and prints the masked host and Postgres version.
1. `init-db` creates the schema and loads the config (funds and portfolios). It prints the masked target host before changing anything.
2. `ingest` fetches NAVs and loads **only new dates** (incremental), with retries and a `pipeline_runs` record.
3. `quality` runs all checks and writes the log.
4. `build-portfolios` computes the daily portfolio values with rebalancing and stores them.
5. `metrics` refreshes views and exports CSV extracts to `exports/`.
6. `report` creates the Excel report in `reports/`.
7. `run-all` runs steps 2 to 6 in order and stops with a clear message on a critical failure.

## 12. Dashboards

**Streamlit** (built by the agent):

- **Page 1, Portfolio summary:** KPI cards (CAGR, volatility, max drawdown, Sharpe) per portfolio, a growth-of-₹1,00,000 line chart against the benchmark, and a table of excess return.
- **Page 2, Risk and fund drill-down:** drawdown chart, rolling 1-year returns, calendar-year returns, stress-period table, and each fund's contribution.
- **Page 3, Data health:** latest run status, quality checks with PASS/WARN/FAIL, the data freshness date, and row counts per fund.
- Optional page: **SIP simulator** (amount, start date, portfolio).

The Streamlit app reads `DATABASE_URL` from the environment (local), and caches queries (`st.cache_data`) to optimize database access.

## 13. Weekly Excel report

A formatted workbook with sheets: **Summary** (KPIs), **Returns**, **Risk**, **Calendar Years**, **Data Health**, **Assumptions** (weights, rebalancing, risk-free rate, disclaimer, run date). Use number formats, frozen header rows, conditional colours for PASS/WARN/FAIL, and a chart on the Summary sheet.

## 14. Requirements and user stories

**Personas**
- **Relationship Manager (RM):** advises clients and needs a simple weekly performance summary.
- **Portfolio Strategist:** designs and monitors model portfolios and cares about risk and benchmark comparison.
- **Data Owner / Analytics Lead:** responsible for data trust and automation.

**User stories (with acceptance criteria)**

1. *As an RM, I want a weekly Excel summary of each model portfolio's returns, so that I can discuss performance with clients.*
   - The report is generated automatically and lists 1M, 3M, 6M, 1Y returns and the benchmark gap. The assumptions sheet and disclaimer are included.
2. *As a Portfolio Strategist, I want to compare each portfolio with the benchmark on return and risk, so that I can judge whether the extra risk was worth it.*
   - The summary view shows CAGR, volatility, max drawdown, Sharpe and excess return side by side.
3. *As a Portfolio Strategist, I want to see how each portfolio behaved in the Feb to Mar 2020 market fall.*
   - The stress-period view lists the fall, and the dashboard shows it.
4. *As an RM, I want to simulate a monthly SIP in a portfolio, so that I can show a client what regular investing would have achieved.*
   - The view reports total invested, current value and absolute gain.
5. *As a Data Owner, I want automated data quality checks, so that I can trust the numbers.*
   - All checks in section 10 run on each load, and results are stored and visible.
6. *As a Data Owner, I want the pipeline to run on a schedule and log every run, so that nobody has to do it by hand.*
   - A scheduler script exists, and every run has a `pipeline_runs` record with its status.
7. *As an analyst, I want to change weights, funds, rebalancing and the risk-free rate in one config file.*
   - Changing `config.yaml` and re-running updates all outputs without code changes.
8. *As a stakeholder, I want a dashboard with a data health page, so that I know when to trust or not trust the numbers.*

**Use cases:** (1) weekly report, (2) portfolio vs benchmark review, (3) stress test review, (4) data issue triage, (5) SIP illustration.

**Non-functional requirements:** reproducible setup (Docker Compose for Postgres plus `requirements.txt`), secrets in `.env` locally (never committed, never logged), idempotent loads, readable code with comments, tests that pass, zero hosting cost.

## 15. Suggested sprints (for JIRA)

| Sprint | Goal |
|---|---|
| 1 | Environment, schema, ingestion, run logging |
| 2 | Data quality checks, portfolio engine |
| 3 | SQL views, validation tests, ad-hoc query library |
| 4 | Dashboards, Excel report, scheduling, README and findings |

`docs/jira_backlog.csv` holds the epics, stories and sprint assignment, ready to import into JIRA.

## 16. Findings to write up (after running on real data)

Answer these in `docs/FINDINGS.md`, using only numbers from the pipeline:
1. Did Aggressive's extra return justify its extra drawdown and volatility?
2. How much did diversification (debt and gold) reduce volatility and drawdown?
3. How did each portfolio fall and recover in the Feb to Mar 2020 stress period?
4. Did quarterly rebalancing help versus no rebalancing? (Run both settings.)
5. What data quality issues appeared in the real data, and how were they handled?

Frame findings as **historical observations**, not predictions or advice.

## 17. Definition of done

- [ ] Pipeline runs end to end from an empty database with documented commands
- [ ] Re-running ingestion adds no duplicates (idempotent)
- [ ] All data quality checks run and are logged
- [ ] SQL metrics match pandas cross-checks in tests
- [ ] Streamlit dashboard works
- [ ] Weekly Excel report is generated
- [ ] README includes the architecture diagram, setup steps, assumptions, the disclaimer and the data source credits
- [ ] FINDINGS.md is based on real output
- [ ] Every formula and query is verified and documented

## 18. Disclaimer (include in the README and the report)

This project is for educational and portfolio purposes. The model portfolios are hypothetical. Past performance does not indicate future results. Nothing here is investment advice. Data is sourced from public AMFI-based data via mfapi.in and may contain errors or delays.

**Honesty rule:** only claim what actually works.
