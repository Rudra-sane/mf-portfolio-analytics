-- =============================================================
-- 01_schema.sql: Core schema for MF Portfolio Analytics
-- =============================================================
-- Dedicated schema for analytics: isolates reporting tables from public,
-- and prevents auto-exposure on Supabase Data API.
-- All table definitions use strict constraints, foreign keys, and indexes.

CREATE SCHEMA IF NOT EXISTS analytics;
SET search_path TO analytics, public;

-- -------------------------------------------------------------
-- 1. funds: Master table for tracked mutual fund schemes
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS funds (
    fund_id SERIAL PRIMARY KEY,
    scheme_code INTEGER NOT NULL UNIQUE,
    scheme_name TEXT NOT NULL,
    fund_house TEXT NOT NULL,
    scheme_category TEXT NOT NULL,
    asset_class TEXT NOT NULL CHECK (asset_class IN ('large_cap', 'mid_cap', 'debt', 'gold')),
    is_benchmark BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -------------------------------------------------------------
-- 2. nav_history: Daily Net Asset Value (NAV) records
-- Note: NUMERIC(18,6) accommodates the 5 decimal places observed in real AMFI data
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS nav_history (
    fund_id INTEGER NOT NULL REFERENCES funds(fund_id) ON DELETE CASCADE,
    nav_date DATE NOT NULL,
    nav NUMERIC(18,6) NOT NULL CHECK (nav > 0),
    source TEXT NOT NULL DEFAULT 'mfapi.in',
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (fund_id, nav_date)
);

-- -------------------------------------------------------------
-- 3. portfolios: Defined model portfolio strategies
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS portfolios (
    portfolio_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    initial_amount NUMERIC(18,4) NOT NULL CHECK (initial_amount > 0),
    rebalance_frequency TEXT NOT NULL CHECK (rebalance_frequency IN ('none', 'monthly', 'quarterly', 'yearly')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -------------------------------------------------------------
-- 4. portfolio_allocations: Target asset weights per model portfolio
-- Strict CHECK ensuring weights are non-negative and <= 1.0 (100%)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS portfolio_allocations (
    portfolio_id INTEGER NOT NULL REFERENCES portfolios(portfolio_id) ON DELETE CASCADE,
    fund_id INTEGER NOT NULL REFERENCES funds(fund_id) ON DELETE CASCADE,
    target_weight NUMERIC(5,4) NOT NULL CHECK (target_weight >= 0 AND target_weight <= 1),
    PRIMARY KEY (portfolio_id, fund_id)
);

-- -------------------------------------------------------------
-- 5. portfolio_daily_value: Daily marked-to-market portfolio value
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS portfolio_daily_value (
    portfolio_id INTEGER NOT NULL REFERENCES portfolios(portfolio_id) ON DELETE CASCADE,
    value_date DATE NOT NULL,
    portfolio_value NUMERIC(18,6) NOT NULL CHECK (portfolio_value >= 0),
    is_rebalance_day BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (portfolio_id, value_date)
);

-- -------------------------------------------------------------
-- 6. pipeline_runs: Observability log for ETL pipeline runs
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id SERIAL PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED', 'PARTIAL')),
    funds_requested INTEGER NOT NULL DEFAULT 0,
    funds_succeeded INTEGER NOT NULL DEFAULT 0,
    rows_inserted INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

-- -------------------------------------------------------------
-- 7. data_quality_log: Audit trail of data quality assertions
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS data_quality_log (
    check_id SERIAL PRIMARY KEY,
    run_id INTEGER REFERENCES pipeline_runs(run_id) ON DELETE SET NULL,
    check_name TEXT NOT NULL,
    fund_id INTEGER REFERENCES funds(fund_id) ON DELETE SET NULL,
    severity TEXT NOT NULL CHECK (severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')),
    status TEXT NOT NULL CHECK (status IN ('PASS', 'WARN', 'FAIL', 'SKIPPED')),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -------------------------------------------------------------
-- Indexes for query optimization
-- -------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_nav_history_date ON nav_history(nav_date);
CREATE INDEX IF NOT EXISTS idx_nav_history_fund_date ON nav_history(fund_id, nav_date DESC);
CREATE INDEX IF NOT EXISTS idx_portfolio_daily_value_date ON portfolio_daily_value(value_date);
