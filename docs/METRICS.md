# Metric Definitions and Calculation Conventions

This document defines the mathematical, financial, and quantitative conventions used throughout the **MF Portfolio Analytics** pipeline, PostgreSQL reporting views, Python test cross-checks, and dashboard presentations.

---

## 1. Core Performance & Return Metrics

### 1.1 Daily Return
- **Mathematical Formula**:
  $$R_t = \frac{V_t - V_{t-1}}{V_{t-1}} = \frac{V_t}{V_{t-1}} - 1$$
- **Convention**:
  - $V_t$ is the portfolio value (or scheme NAV) on trading day $t$.
  - Day 1 (Inception date: `2019-09-11`) returns $0.0$ by convention.
  - Calculated in SQL via `LAG(portfolio_value) OVER (PARTITION BY portfolio_id ORDER BY value_date)`.

### 1.2 Rolling Horizon Returns (1M, 3M, 6M, 1Y)
- **Mathematical Formula**:
  $$R_{t, N} = \frac{V_t - V_{t-N}}{V_{t-N}}$$
- **Trading Day Offsets**:
  - **1 Month (1M)**: $N = 21$ trading days
  - **3 Months (3M)**: $N = 63$ trading days
  - **6 Months (6M)**: $N = 126$ trading days
  - **1 Year (1Y)**: $N = 252$ trading days
- **Configuration & Label Mapping Assumption**:
  - `config.yaml` defines `analysis.rolling_windows_trading_days`, which must contain exactly four integer values.
  - The database compiler (`pipeline.db.init_db`) validates this constraint and raises a `ValueError` if the list is not length four.
  - The SQL reporting views (`v_fund_rolling_returns` and `v_portfolio_rolling_returns`) assume by convention that index 0 maps to the 1M column (`return_1m`), index 1 to 3M (`return_3m`), index 2 to 6M (`return_6m`), and index 3 to 1Y (`return_1y`).
- **Convention**: Windows with fewer than $N$ preceding days return `NULL`.

### 1.3 Compound Annual Growth Rate (CAGR)
- **Mathematical Formula**:
  $$\text{CAGR} = \left( \frac{V_{\text{end}}}{V_{\text{start}}} \right)^{\frac{365.25}{\text{calendar\_days}}} - 1$$
- **Convention**:
  - Geometric compounding based on elapsed calendar days ($365.25$ days/year to account for leap years).
  - In our analysis period (`2019-09-11` to `2026-11-09`), elapsed calendar days $= 2,616$ days ($7.1622$ calendar years).

### 1.4 Excess CAGR vs Benchmark
- **Mathematical Formula**:
  $$\text{Excess CAGR} = \text{Portfolio CAGR} - \text{Benchmark CAGR}$$
- **Convention**: Expressed as an arithmetic difference in annual compounding rate against the 100% UTI Nifty 50 Index Fund proxy.

### 1.5 Calendar-Year Returns & Partial-Year Labeling
- **Mathematical Formula**:
  $$R_{\text{year}} = \frac{V_{\text{last trading day of year}}}{V_{\text{last trading day of previous year}}} - 1$$
  *(For the inception year 2019, $V_{\text{start}}$ is used as the denominator).*
- **Partial Year Convention**:
  - Years with fewer than 12 full months are explicitly flagged with `is_partial_year = TRUE` and labeled:
    - **2019**: `Partial Year (Inception 2019-09-11 to 2019-12-31)`
    - **2026**: `Partial Year (2026-01-01 to Latest 2026-11-09)`
  - Full calendar years (2020 through 2025) are labeled `Full Calendar Year`.

---

## 2. Risk & Volatility Metrics

### 2.1 Annualized Volatility (Full Period & Rolling 90-Day)
- **Full Period Formula**:
  $$\sigma_{\text{ann}} = \text{stddev\_samp}(R_t) \times \sqrt{252}$$
- **Rolling 90-Day Formula**:
  $$\sigma_{t, 90\text{d}} = \sqrt{\frac{1}{89} \sum_{i=0}^{89} (R_{t-i} - \bar{R})^2} \times \sqrt{252}$$
- **Convention**: Uses sample standard deviation with $N-1$ degrees of freedom (`ddof=1` in pandas, `STDDEV_SAMP` in PostgreSQL). Requires a full 90-day window (`win_count = 90`) to prevent warm-up bias.

### 2.2 Drawdown & Maximum Drawdown (MDD)
- **Expanding High-Water Mark (Peak)**:
  $$P_t = \max_{s \le t} V_s$$
- **Daily Drawdown**:
  $$DD_t = \frac{V_t - P_t}{P_t} = \frac{V_t}{P_t} - 1$$
- **Maximum Drawdown**:
  $$\text{MDD} = \min_{t} DD_t$$
- **Convention**: Bounded strictly to historical values up to current date $t$ (`ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`) to prevent lookahead bias.

### 2.3 Sharpe Ratio & Annualization Conventions
- **Annualized Daily Return Formula**:
  $$\text{Sharpe} = \frac{\mu_{\text{daily}} \times 252 - R_f}{\sigma_{\text{daily}} \times \sqrt{252}}$$
  Where:
  - $\mu_{\text{daily}} = \frac{1}{T} \sum_{t=1}^T R_t$ (sample mean of daily returns)
  - $\sigma_{\text{daily}} = \text{stddev\_samp}(R_t)$ (sample standard deviation of daily returns)
  - $R_f = 0.055$ ($5.50\%$ annual risk-free rate assumption)
  - Standard scaling factor: $252$ trading days per year ($\sqrt{252} \approx 15.8745$)

- **Convention & Gap to Rough Hand Estimates**:
  - The daily-annualized Sharpe ratio scales arithmetic daily mean return over 252 trading days.
  - A rough back-of-envelope estimate using calendar-day CAGR ($\frac{\text{CAGR} - R_f}{\sigma_{\text{ann}}}$) will yield a slightly different figure. This is because CAGR is a geometric compounding rate over 365.25 calendar days per year, whereas the standard annualization formula scales arithmetic daily returns over 252 trading days.
  - All automated pytest tests verify the exact daily arithmetic annualization formula against pandas within $10^{-6}$.

---

## 3. Date Alignment & Special Calendar Conventions

### 3.1 Union-of-Dates Spine
- The master valuation calendar is built on the **union of dates** where at least one tracked fund published an NAV on or after `2019-09-11`.
- When an asset class is closed on a date when other assets trade, the missing fund NAV is forward-filled up to a maximum limit of **5 calendar days**.

### 3.2 Saturday in the Spine (`2023-09-30`)
- **Observation**:
  On Saturday, `2023-09-30`, AMFI published official valuation NAVs for HDFC Corporate Bond Fund (`118987`: 28.765400) and HDFC Gold ETF FoF (`119132`: 18.599700), while equity exchanges (NSE/BSE) were closed for the weekend.
- **Convention**:
  Because the master price spine is the union of all active valuation dates, Saturday `2023-09-30` is included in the 1,767-date spine. The equity funds (UTI Nifty 50 and Motilal Midcap 150) are forward-filled using Friday `2023-09-29` NAVs.

### 3.3 Debt Market Closing Dates (April 1 Rebalancing)
- On 1 April in 2020, 2021, 2022, 2024, 2025, and 2026 (Annual Bank Account Closing Day), Indian debt funds publish no NAV while equity and gold funds trade.
- Under the default date-alignment rule, the portfolio engine rebalances on 1 April using the forward-filled debt NAV from 31 March.
- *Proposed Production Alternative*: Shift execution to the first universal trading day where all active constituent funds publish native market NAVs.

---

## 4. Systematic Investment Plan (SIP) Simulation

### 4.1 Methodology
- Simulates an automated recurring investment of ₹10,000 executed on the **first trading day of each calendar month**.
- Total analyzed months: 87 months (`2019-09-11` to `2026-11-09`), representing ₹870,000 total principal invested.

### 4.2 Unit-Price Assumption
- For model portfolios, the purchase unit price on the first trading day of month $m$ is defined as the **portfolio value $V_t$** on that day.
- This reflects that an investor is buying fractional units of an internally-rebalanced multi-asset strategy at its prevailing net asset value.
- **Units Purchased**:
  $$u_m = \frac{10000}{V_{t_m}}$$
- **Cumulative Units**:
  $$U = \sum_{m=1}^M u_m$$
- **Current SIP Value**:
  $$\text{Value}_T = U \times V_T$$
- **Absolute Gain & Return**:
  $$\text{Absolute Gain} = \text{Value}_T - \text{Total Invested}$$
  $$\text{Absolute Return} = \frac{\text{Absolute Gain}}{\text{Total Invested}}$$

---

## 5. Worked Examples with Real Production Database Numbers

The following worked calculations demonstrate each formula using the exact numbers persisted in the PostgreSQL database from the master analysis window (`2019-09-11` to `2026-11-09`).

### 5.1 CAGR Calculation
- **Window**: Inception `2019-09-11` to End Date `2026-11-09`
- **Elapsed Time**: 2,616 calendar days ($2616 / 365.25 = 7.1622176$ calendar years).
- **Initial Capital**: $V_{\text{start}} = ₹100,000.00$

| Portfolio | End Value ($V_{\text{end}}$) | Total Growth Ratio | Exponent ($1 / 7.1622176$) | Calculated CAGR | Excess vs Benchmark |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Conservative** | ₹203,612.42 | 2.036124 | 0.1396216 | **10.44%** | -2.69% |
| **Balanced** | ₹267,095.88 | 2.670959 | 0.1396216 | **14.70%** | +1.58% |
| **Aggressive** | ₹323,096.38 | 3.230964 | 0.1396216 | **17.79%** | +4.67% |
| **Benchmark** | ₹241,842.73 | 2.418427 | 0.1396216 | **13.12%** | 0.00% |

**Formula Step-by-Step for Conservative**:
$$\text{CAGR} = (203612.42 / 100000.00)^{365.25 / 2616} - 1 = (2.0361242)^{0.1396216} - 1 = 1.10437 - 1 = 10.44\%$$

### 5.2 Annualized Volatility & Sharpe Ratio Calculation
- **Risk-Free Rate ($R_f$)**: $5.50\%$ annual ($0.0550$)
- **Scaling Factor**: $\sqrt{252} \approx 15.874507866$
- **Sharpe Ratio Annualization Convention**: In `v_portfolio_summary`, Sharpe ratio is computed from daily returns scaled to annual:
  $$\text{Sharpe} = \frac{\mu_{\text{daily}} \times 252 - R_f}{\sigma_{\text{daily}} \times \sqrt{252}}$$

| Portfolio | Daily Std Dev ($\sigma_{\text{daily}}$) | Annualized Volatility ($\sigma_{\text{ann}} = \sigma_d \times \sqrt{252}$) | Daily Mean Return ($\mu_{\text{daily}}$) | Annualized Mean Return ($\mu_d \times 252$) | Sharpe Ratio ($\frac{\mu_{\text{ann}} - 0.055}{\sigma_{\text{ann}}}$) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Conservative** | 0.00301940 | **4.79%** | 0.00040727 | 10.26% | **0.99** |
| **Balanced** | 0.00619797 | **9.84%** | 0.00057573 | 14.51% | **0.92** |
| **Aggressive** | 0.00928990 | **14.75%** | 0.00070777 | 17.84% | **0.84** |
| **Benchmark** | 0.01112359 | **17.66%** | 0.00056260 | 14.18% | **0.49** |

### 5.3 Maximum Drawdown (MDD) vs Stress Period Return
A critical distinction exists between full-period Maximum Drawdown and fixed stress window return:
1. **Full-Period Maximum Drawdown (`v_portfolio_summary`)**: Evaluates the worst drop from any historical peak across all 1,767 trading days. The pre-crash all-time highs occurred in January/February 2020 before falling to the common trough date `2020-03-23`.
2. **Stress Period Performance (`v_stress_period_performance`)**: Evaluates performance over the specific market window `2020-02-19` to `2020-03-23`.

| Portfolio | Pre-Crash Peak Date | Peak Value ($P$) | Trough Date | Trough Value ($V_{\text{trough}}$) | Full-Period Max DD (`v_portfolio_summary`) | Stress Window Fall (`v_stress_period_performance`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Conservative** | 2020-02-24 | ₹106,375.88 | 2020-03-23 | ₹97,180.86 | **-8.64%** | -8.33% |
| **Balanced** | 2020-02-19 | ₹109,140.79 | 2020-03-23 | ₹86,808.04 | **-20.46%** | -20.46% |
| **Aggressive** | 2020-02-07 | ₹112,264.55 | 2020-03-23 | ₹77,233.40 | **-31.20%** | -31.01% |
| **Benchmark** | 2020-01-14 | ₹112,183.13 | 2020-03-23 | ₹69,084.71 | **-38.42%** | -37.23% |

### 5.4 Rebalancing Arithmetic Worked Example
- **Initial Date**: `2019-09-11` (₹100,000 invested across 4 funds).
- **First Rebalance Day**: `2020-01-01` (First trading day of Q1 2020).
- **Balanced Portfolio Rebalance Step**:
  1. On `2020-01-01`, current valuation using existing units $= ₹105,488.24$.
  2. Portfolio value is recorded as ₹105,488.24 (`is_rebalance_day = True`).
  3. New target capital per asset class:
     - Large Cap (35%): $₹105,488.24 \times 0.35 = ₹36,920.88$
     - Mid Cap (20%): $₹105,488.24 \times 0.20 = ₹21,097.65$
     - Debt (30%): $₹105,488.24 \times 0.30 = ₹31,646.47$
     - Gold (15%): $₹105,488.24 \times 0.15 = ₹15,823.24$
  4. Units for date $t+1$ forward are reset using that day's NAV:
     $$u_i = \frac{\text{Target Capital}_i}{\text{NAV}_{i, 2020-01-01}}$$

### 5.5 Systematic Investment Plan (SIP) Worked Example
- **Parameters**: ₹10,000 monthly, 87 installments (`2019-09-11` to `2026-11-09`).
- **Total Principal Invested**: $87 \times ₹10,000 = ₹870,000.00$.

| Target | Cumulative Units Purchased | Latest Unit Valuation / NAV | Current Valuation | Absolute Gain | Absolute Return |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Conservative (Strategy)** | 6.147194 units | ₹203,612.42 | ₹1,251,645.10 | +₹381,645.10 | **+43.87%** |
| **Balanced (Strategy)** | 5.312080 units | ₹267,095.88 | ₹1,418,834.60 | +₹548,834.60 | **+63.08%** |
| **Aggressive (Strategy)** | 4.815740 units | ₹323,096.38 | ₹1,555,948.20 | +₹685,948.20 | **+78.84%** |
| **Benchmark (Strategy)** | 5.412576 units | ₹241,842.73 | ₹1,308,992.10 | +₹438,992.10 | **+50.46%** |
| **Mid Cap Index (Fund)** | 42,636.886687 units | ₹40.7118 | ₹1,735,824.40 | +₹865,824.40 | **+99.52%** |
| **Gold ETF FoF (Fund)** | 44,027.658374 units | ₹44.0717 | ₹1,940,374.00 | +₹1,070,374.00 | **+123.03%** |

