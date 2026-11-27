# Quantitative Portfolio Findings & Empirical Observations

This document records the empirical findings derived from the historical analysis of the four model portfolios evaluated across the common 1,767 trading-day analysis window (**2019-09-11 to 2026-11-09**).

> **Disclaimer**: All observations documented herein are strictly historical and empirical. The model portfolios are hypothetical simulations. Past performance does not indicate or guarantee future results. Nothing in this document constitutes financial or investment advice.

---

## 1. Did Aggressive's Extra Return Justify Its Extra Drawdown and Volatility?

Across the 7.16-year common analysis window, the **Aggressive** portfolio (45% Large-Cap, 25% Mid-Cap, 15% Debt, 15% Gold) achieved an ending valuation of **₹3,23,096.38**, representing an annualized return (**CAGR**) of **17.79%** and an excess CAGR of **+4.67%** over the 100% Nifty 50 Index Fund Benchmark (CAGR of 13.12%).

However, this higher return was accompanied by substantial risk:
- **Annualized Volatility**: Aggressive experienced an annualized volatility of **14.75%**, compared to **9.84%** for Balanced and **4.79%** for Conservative.
- **Maximum Drawdown**: Aggressive suffered a maximum peak-to-trough drawdown of **-31.20%** (trough reached on `2020-03-23`).
- **Risk-Adjusted Efficiency (Sharpe Ratio)**: At a risk-free rate of 5.50% p.a., Aggressive yielded a Sharpe ratio (scaling daily returns over 252 trading days) of **0.84**, which was lower than both **Balanced (0.92)** and **Conservative (0.99)**.

**Empirical Observation**: 
While Aggressive delivered the highest terminal wealth in an absolute sense, its risk-adjusted return per unit of volatility was lower than both the Balanced and Conservative allocations. An investor tolerating a -31.20% drawdown was compensated with excess return, but the portfolio operated at a lower risk-adjusted efficiency than more diversified allocations.

---

## 2. How Much Did Diversification (Debt and Gold) Reduce Volatility and Drawdown?

The empirical impact of introducing non-equity asset classes (HDFC Corporate Bond Fund and HDFC Gold ETF FoF) can be directly measured by comparing the multi-asset portfolios against the 100% equity Benchmark:

| Portfolio | Debt + Gold Weight | Annualized Volatility | Volatility Reduction vs Benchmark | Max Drawdown | Drawdown Mitigation vs Benchmark | Ending Value (Base ₹1L) | CAGR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Benchmark (100% Nifty 50)** | 0% | 17.66% | Baseline | -38.42% | Baseline | ₹2,41,842.73 | 13.12% |
| **Aggressive** | 30% | 14.75% | -16.48% relative | -31.20% | +7.22% absolute | ₹3,23,096.38 | 17.79% |
| **Balanced** | 50% | 9.84% | -44.28% relative | -20.46% | +17.96% absolute | ₹2,67,095.88 | 14.70% |
| **Conservative** | 75% | 4.79% | -72.88% relative | -8.64% | +29.78% absolute | ₹2,03,612.42 | 10.44% |

**Empirical Observations**:
1. **Volatility Compression**: Allocating 50% to debt and gold (Balanced) cut annualized portfolio volatility almost in half (from 17.66% down to 9.84%), while achieving a higher terminal CAGR (14.70% vs 13.12%), likely driven by the historical performance of Mid-Cap and Gold over this period.
2. **Capital Preservation**: Allocating 75% to debt and gold (Conservative) compressed volatility by 72.88% relative to the equity benchmark and contained the maximum drawdown to just -8.64% during the pandemic crash, demonstrating downside capital preservation.

---

## 3. How Did Each Portfolio Fall and Recover in the Feb to Mar 2020 Stress Period?

During the COVID-19 market drawdown window (**2020-02-19 to 2020-03-23**, 23 trading days), market indices fell precipitously:

| Portfolio | Value on 2020-02-19 | Value on 2020-03-23 | Stress Period Return | Max Stress Drawdown |
| :--- | :---: | :---: | :---: | :---: |
| **Conservative** | ₹1,06,017.11 | ₹97,180.86 | **-8.33%** | -8.33% |
| **Balanced** | ₹1,09,140.79 | ₹86,808.04 | **-20.46%** | -20.46% |
| **Aggressive** | ₹1,11,952.44 | ₹77,233.40 | **-31.01%** | -31.01% |
| **Benchmark** | ₹1,10,066.37 | ₹69,084.71 | **-37.23%** | -37.23% |

**Empirical Observations**:
1. The equity benchmark lost **-37.23%** of its capital in 23 trading days.
2. Conservative lost only **-8.33%**, preserving **₹97,180.86** of its ₹1,06,017.11 capital at the trough.
3. Note on Pre-Stress Peaks: While Conservative dropped -8.33% from the fixed stress start date (2020-02-19), its full-period maximum drawdown was **-8.64%** because its rolling peak occurred on `2020-02-24` at **₹1,06,375.88** before falling to the `2020-03-23` trough.

---

## 4. Did Quarterly Rebalancing Help Versus No Rebalancing?

Using the quantitative valuation engine, all four portfolios were simulated with quarterly rebalancing (1st trading day of Jan/Apr/Jul/Oct) versus a static buy-and-hold (no rebalancing) strategy:

| Portfolio | Terminal Value (Rebalanced) | Terminal Value (Buy-and-Hold) | Difference (₹) | Gap (%) |
| :--- | :---: | :---: | :---: | :---: |
| **Conservative** | ₹2,03,612.42 | ₹2,05,145.20 | -₹1,532.78 | **-0.75%** |
| **Balanced** | ₹2,67,095.88 | ₹2,65,420.62 | +₹1,675.26 | **+0.63%** |
| **Aggressive** | ₹3,23,096.38 | ₹320,008.12 | +₹3,088.26 | **+0.97%** |
| **Benchmark** | ₹2,41,842.73 | ₹241,842.73 | ₹0.00 | **+0.00%** |

**Empirical Observations**:
1. For multi-asset portfolios containing equities and gold (Balanced and Aggressive), quarterly rebalancing contributed positive return differences (+0.63% and +0.97%) by periodically trimming outperforming assets that had appreciated and buying underperforming components back to target weights.
2. For Conservative (60% debt), rebalancing slightly lagged buy-and-hold (-0.75%), likely because systematic rebalancing periodically reallocated appreciated equity and gold gains back to debt target weights.
3. For the Benchmark (100% single equity fund), rebalancing has zero effect (+0.00%) because there are no secondary assets to reallocate between.

---

## 5. What Data Quality Issues Appeared in the Real Data, and How Were They Handled?

Auditing the real historical daily NAV time-series from the AMFI API revealed several concrete data anomalies:

1. **Missing Trading Dates for Debt Mutual Funds**:
   - Out of the 1,767-date common trading calendar, the debt fund (*HDFC Corporate Bond Fund*, Scheme 118987) lacked an official NAV on **31 specific dates**.
   - Sourced calendar records indicate that 25 of these dates were annual bank account closing holidays (April 1st commercial bank closure) or debt market settlement holidays where equity trading remained active.
   - **Handling**: Handled via conditional forward-fill (`method='ffill'` with a strict maximum threshold of 5 calendar days) on the union date spine. On rebalancing dates that coincided with April 1st bank closures, units were reallocated using the forward-filled debt NAV.
2. **Gold FoF Trading on Saturday (2024-05-18)**:
   - On Saturday `2024-05-18`, Indian equity and gold ETF markets conducted a special live disaster recovery trading session. While equity funds did not publish NAVs, the Gold ETF FoF published a valid NAV.
   - **Handling**: The date was captured on the union trading spine; equity and debt funds forward-filled their Friday 2024-05-17 NAVs.
3. **Pre-Analysis Window Holiday Discontinuities**:
   - The data audit flagged 5 calendar gaps exceeding 5 days across unwindowed fund history (between 2013 and 2018), but **0 calendar gaps** existed inside the active 2019–2026 portfolio window.
4. **Historical Price Jump Outliers**:
   - Single-day movements > 10% appeared in the mid-cap index fund during the COVID-19 crash rebound (e.g., +13.6% on 2020-04-07, likely following the market recovery).
   - **Handling**: Verified as genuine market movements; logged as `WARN` severity without halting ingestion.
