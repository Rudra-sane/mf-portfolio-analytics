"""
Pytest configuration and test isolation fixtures.

Enforces strict safety guards:
  1. Tests may ONLY run against localhost / 127.0.0.1. Refuses any cloud/remote host.
  2. Database tests run in an isolated 'analytics_test' schema, completely separate
     from the production 'analytics' schema.
  3. Automatically creates 'analytics_test' at session start and drops it at teardown.
  4. Provides seeded_views_engine fixture so tests never depend on production data.
"""
from __future__ import annotations

import copy
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, text

from pipeline.config import get_database_url, load_config, load_env
from pipeline.db import get_host_and_db, init_db
from pipeline.portfolio_engine import build_all_portfolios

TEST_SCHEMA = "analytics_test"


@pytest.fixture(scope="session")
def test_pg_engine():
    """
    Session-level PostgreSQL engine pointing to the isolated 'analytics_test' schema.

    Guards:
      - Validates that host is localhost/127.0.0.1.
      - Refuses execution if host is remote or points to Supabase.
      - Creates and populates 'analytics_test' from sql/01_schema.sql.
      - Drops 'analytics_test' on session completion.
    """
    load_env()
    raw_url = get_database_url()
    host, dbname = get_host_and_db(raw_url)

    # 1. Host & Schema Safety Guards
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    if host not in allowed_hosts:
        raise RuntimeError(
            f"SAFETY GUARD ACTIVATED: Pytest is strictly forbidden from running against "
            f"non-local host '{host}'. Tests must run only on local Docker."
        )
    if TEST_SCHEMA == "analytics":
        raise RuntimeError(
            "SAFETY GUARD ACTIVATED: Test schema cannot be 'analytics' (production). "
            "Tests must execute exclusively in isolated 'analytics_test'."
        )

    # 2. Create isolated test engine
    engine = create_engine(
        raw_url,
        pool_pre_ping=True,
        connect_args={"options": f"-c search_path={TEST_SCHEMA},public"},
    )

    # 3. Create schema and apply DDL
    schema_file = Path(__file__).resolve().parent.parent / "sql" / "01_schema.sql"
    with schema_file.open("r", encoding="utf-8") as f:
        schema_sql = f.read()

    # Replace 'analytics' with 'analytics_test' in DDL
    test_ddl = schema_sql.replace("analytics", TEST_SCHEMA)

    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {TEST_SCHEMA};"))
        conn.execute(text(f"SET search_path TO {TEST_SCHEMA}, public;"))
        conn.execute(text(test_ddl))

    yield engine

    # 4. Teardown: Cleanly wipe the test schema
    with engine.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE;"))


@pytest.fixture
def seeded_views_engine(test_pg_engine):
    """
    Sets up isolated analytics_test schema with a 270-trading-day price series and builds portfolios
    so all views (including 252d rolling, stress period, monthly SIP, and dashboard AppTest)
    can be executed cleanly without touching production data.
    Order-invariant: reseeds if previous tests altered or truncated nav_history.
    """
    config = copy.deepcopy(load_config())
    config["database"]["schema"] = TEST_SCHEMA
    init_db(test_pg_engine, config)

    with test_pg_engine.connect() as conn:
        cnt = conn.execute(
            text("SELECT COUNT(*) FROM nav_history WHERE source = 'view_fixture';")
        ).scalar_one()

    if cnt != 270 * 4:
        with test_pg_engine.begin() as conn:
            conn.execute(text("TRUNCATE TABLE nav_history, portfolio_daily_value CASCADE;"))

        # Seed 270 days of synthetic trading dates starting from 2019-09-11
        # Guarantees coverage for 21d, 63d, 126d, 252d windows, COVID stress dates, and monthly SIPs
        dates = pd.date_range(start="2019-09-11", periods=270, freq="B").date
        with test_pg_engine.begin() as conn:
            for f_id in [1, 2, 3, 4]:
                base_nav = 50.0 * f_id
                for idx, d in enumerate(dates):
                    # Smooth curve with gentle upward drift and oscillations
                    sim_nav = base_nav + (idx * 0.15 * f_id) + (np.sin(idx / 5.0) * 2.0)
                    conn.execute(
                        text(
                            """
                            INSERT INTO nav_history (fund_id, nav_date, nav, source)
                            VALUES (:f_id, :d, :nav, 'view_fixture')
                            ON CONFLICT (fund_id, nav_date) DO UPDATE SET nav = EXCLUDED.nav;
                            """
                        ),
                        {"f_id": f_id, "d": d, "nav": Decimal(f"{sim_nav:.6f}")},
                    )

        build_all_portfolios(test_pg_engine, config)

        # Seed pipeline_runs and data_quality_log so observability views have records to query
        with test_pg_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO pipeline_runs (started_at, finished_at, status, rows_inserted)
                    VALUES (NOW() - INTERVAL '1 hour', NOW(), 'SUCCESS', 1080);
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO data_quality_log (check_name, severity, status, details, checked_at)
                    VALUES
                        ('api_reachable_and_status_ok', 'CRITICAL', 'PASS', '{"message": "All fund APIs reachable"}', NOW()),
                        ('duplicate_dates_per_fund', 'HIGH', 'PASS', '{"message": "Zero duplicate dates"}', NOW()),
                        ('missing_or_non_positive_nav', 'HIGH', 'PASS', '{"message": "All NAVs positive"}', NOW());
                    """
                )
            )

    return test_pg_engine
