"""
Database engine factory for MF Portfolio Analytics.

This module has one job: produce a SQLAlchemy Engine from DATABASE_URL.

Key design decisions:
  - Password is NEVER printed; mask_password() replaces it with ***
  - search_path is set on every new connection so queries can say
    'SELECT * FROM funds' instead of 'SELECT * FROM analytics.funds'
  - pool_pre_ping=True reconnects automatically after idle periods
    (important for the free Supabase tier which can pause)
"""
from __future__ import annotations

import logging
from decimal import Decimal
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

from pipeline.config import get_database_url, get_schema, load_config

logger = logging.getLogger(__name__)


def mask_password(url: str) -> str:
    """
    Replace the password in a database URL with '***' for safe logging.

    Example:
        postgresql+psycopg://user:s3cr3t@host/db
        ->  postgresql+psycopg://user:***@host/db
    """
    # Regex: match text between the last ':' before '@' and the '@' itself
    return re.sub(r"(?<=:)[^:/@]+(?=@)", "***", url)


def get_host_and_db(url: str) -> tuple[str, str]:
    """
    Parse a database URL and return (hostname, database_name).

    The password is not returned.
    """
    parsed = urlparse(url)
    host = parsed.hostname or "unknown"
    dbname = parsed.path.lstrip("/") or "unknown"
    return host, dbname


def create_db_engine(schema: str | None = None) -> Engine:
    """
    Create and return a SQLAlchemy Engine connected to DATABASE_URL.

    The engine sets search_path to <schema> on every connection so
    table names work without a schema prefix throughout the codebase.

    Args:
        schema: Override the schema name. If None, reads from config.yaml.

    Returns:
        A configured SQLAlchemy Engine. The connection is NOT opened yet;
        it is opened lazily on the first query.
    """
    raw_url = get_database_url()

    # Determine schema from config if not provided by the caller
    if schema is None:
        config = load_config()
        schema = get_schema(config)

    logger.info("Engine target: %s", mask_password(raw_url))

    engine = create_engine(
        raw_url,
        # Small pool: free Supabase has a connection limit of ~20 direct connections
        pool_size=3,
        max_overflow=2,
        # Test the connection before handing it back from the pool.
        # This catches stale connections after Supabase pauses.
        pool_pre_ping=True,
        # Sets search_path at PostgreSQL connection handshake level
        connect_args={"options": f"-c search_path={schema},public"},
    )

    # Capture schema in a local variable so the event listener closure is safe
    _schema = schema

    @event.listens_for(engine, "connect")
    def _set_search_path(dbapi_conn, connection_record) -> None:  # type: ignore[no-untyped-def]
        """
        Set search_path on every new physical connection.

        Why: search_path tells Postgres which schema to look in first,
        so 'SELECT * FROM funds' resolves to 'analytics.funds' automatically.
        Adding 'public' at the end keeps built-in functions accessible.
        """
        cursor = dbapi_conn.cursor()
        cursor.execute(f"SET search_path TO {_schema}, public")
        cursor.close()

    return engine


def init_db(engine: Engine, config: dict[str, Any] | None = None) -> dict[str, int]:
    """
    Initialize database schema and populate funds, portfolios, and allocations from config.

    Idempotent: Safe to re-run without dropping tables or duplicating data.
    Prints the masked target host before touching anything.
    """
    if config is None:
        config = load_config()

    raw_url = get_database_url()
    host, dbname = get_host_and_db(raw_url)
    schema = get_schema(config)

    print("\nInitializing Database:")
    print(f"  Target Host : {host}")
    print(f"  Database    : {dbname}")
    print(f"  Schema      : {schema}")
    print(f"  URL (masked): {mask_password(raw_url)}\n")

    # 1. Execute DDL from sql/01_schema.sql
    project_root = Path(__file__).resolve().parent.parent
    schema_sql_path = project_root / "sql" / "01_schema.sql"

    if not schema_sql_path.exists():
        raise FileNotFoundError(f"Schema file not found at {schema_sql_path}")

    with schema_sql_path.open("r", encoding="utf-8") as f:
        schema_sql = f.read()

    if schema != "analytics":
        schema_sql = schema_sql.replace("analytics", schema)

    with engine.begin() as conn:
        logger.info("Applying schema DDL from %s (schema: %s)...", schema_sql_path.name, schema)
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema};"))
        conn.execute(text(f"SET search_path TO {schema}, public;"))
        conn.execute(text(schema_sql))
        # Ensure status check constraint allows 'SKIPPED' if table existed previously
        conn.execute(
            text(
                f"""
                DO $$
                BEGIN
                    ALTER TABLE {schema}.data_quality_log DROP CONSTRAINT IF EXISTS data_quality_log_status_check;
                    ALTER TABLE {schema}.data_quality_log ADD CONSTRAINT data_quality_log_status_check
                        CHECK (status IN ('PASS', 'WARN', 'FAIL', 'SKIPPED'));
                EXCEPTION
                    WHEN OTHERS THEN NULL;
                END $$;
                """
            )
        )

    # 2. Sync funds
    funds_cfg = config.get("funds", [])
    fund_code_to_id: dict[int, int] = {}

    with engine.begin() as conn:
        logger.info("Syncing %d funds from config...", len(funds_cfg))
        for f in funds_cfg:
            res = conn.execute(
                text(
                    """
                    INSERT INTO funds (scheme_code, scheme_name, fund_house, scheme_category, asset_class, is_benchmark)
                    VALUES (:scheme_code, :scheme_name, :fund_house, :scheme_category, :asset_class, :is_benchmark)
                    ON CONFLICT (scheme_code) DO UPDATE SET
                        scheme_name = EXCLUDED.scheme_name,
                        fund_house = EXCLUDED.fund_house,
                        scheme_category = EXCLUDED.scheme_category,
                        asset_class = EXCLUDED.asset_class,
                        is_benchmark = EXCLUDED.is_benchmark
                    RETURNING fund_id, scheme_code
                    """
                ),
                {
                    "scheme_code": f["scheme_code"],
                    "scheme_name": f["scheme_name"],
                    "fund_house": f.get("fund_house", "Unknown"),
                    "scheme_category": f.get("scheme_category", "Unknown"),
                    "asset_class": f["asset_class"],
                    "is_benchmark": f.get("is_benchmark", False),
                },
            )
            row = res.fetchone()
            if row:
                fund_code_to_id[row.scheme_code] = row.fund_id

    # 3. Sync portfolios and allocations
    portfolios_cfg = config.get("portfolios", [])
    allocations_count = 0

    with engine.begin() as conn:
        logger.info("Syncing %d portfolios from config...", len(portfolios_cfg))
        for p in portfolios_cfg:
            res = conn.execute(
                text(
                    """
                    INSERT INTO portfolios (name, description, initial_amount, rebalance_frequency)
                    VALUES (:name, :description, :initial_amount, :rebalance_frequency)
                    ON CONFLICT (name) DO UPDATE SET
                        description = EXCLUDED.description,
                        initial_amount = EXCLUDED.initial_amount,
                        rebalance_frequency = EXCLUDED.rebalance_frequency
                    RETURNING portfolio_id
                    """
                ),
                {
                    "name": p["name"],
                    "description": p.get("description", ""),
                    "initial_amount": Decimal(str(p.get("initial_amount", 100000))),
                    "rebalance_frequency": p.get("rebalance_frequency", "quarterly"),
                },
            )
            portfolio_id = res.scalar_one()

            # Insert/update allocations
            for alloc in p.get("allocations", []):
                code = alloc["scheme_code"]
                fund_id = fund_code_to_id.get(code)
                if not fund_id:
                    raise ValueError(
                        f"Portfolio '{p['name']}' references scheme code {code} "
                        "which is not listed in the funds config."
                    )
                target_weight = Decimal(str(alloc["target_weight"]))
                conn.execute(
                    text(
                        """
                        INSERT INTO portfolio_allocations (portfolio_id, fund_id, target_weight)
                        VALUES (:pid, :fid, :weight)
                        ON CONFLICT (portfolio_id, fund_id) DO UPDATE SET
                            target_weight = EXCLUDED.target_weight
                        """
                    ),
                    {"pid": portfolio_id, "fid": fund_id, "weight": target_weight},
                )
                allocations_count += 1

    # 4. Apply reporting views from sql/02_views.sql
    views_sql_path = project_root / "sql" / "02_views.sql"
    if views_sql_path.exists():
        with views_sql_path.open("r", encoding="utf-8") as f:
            views_sql = f.read()

        if schema != "analytics":
            views_sql = views_sql.replace("analytics", schema)

        # Dynamic injection of business assumptions from config.yaml (Zero hard-coded SQL constants)
        rf = str(config.get("risk_free_rate", 0.055))
        stress_cfg = config.get("stress_period", {})
        stress_start = str(stress_cfg.get("start", "2020-02-19"))
        stress_end = str(stress_cfg.get("end", "2020-03-23"))
        vol_window = int(config.get("analysis", {}).get("volatility_window_days", 90))
        vol_prev = str(vol_window - 1)
        trading_days = str(config.get("analysis", {}).get("trading_days_per_year", 252))
        sip_amount = str(config.get("sip", {}).get("monthly_amount", 10000.0))
        rolling_windows = config.get("analysis", {}).get("rolling_windows_trading_days")
        if not isinstance(rolling_windows, list) or len(rolling_windows) != 4:
            raise ValueError(
                f"Configuration error in config.yaml: 'analysis.rolling_windows_trading_days' "
                f"must be a list of exactly 4 integers (mapping to 1M, 3M, 6M, 1Y horizons). Found: {rolling_windows}"
            )

        views_sql = (
            views_sql.replace("{{RISK_FREE_RATE}}", rf)
            .replace("{{STRESS_START}}", stress_start)
            .replace("{{STRESS_END}}", stress_end)
            .replace("{{VOLATILITY_WINDOW}}", str(vol_window))
            .replace("{{VOL_WINDOW_MINUS_ONE}}", vol_prev)
            .replace("{{TRADING_DAYS_PER_YEAR}}", trading_days)
            .replace("{{SIP_MONTHLY_AMOUNT}}", sip_amount)
            .replace("{{WIN_1M}}", str(rolling_windows[0]))
            .replace("{{WIN_3M}}", str(rolling_windows[1]))
            .replace("{{WIN_6M}}", str(rolling_windows[2]))
            .replace("{{WIN_1Y}}", str(rolling_windows[3]))
        )

        with engine.begin() as conn:
            logger.info("Applying analytical views from %s (schema: %s)...", views_sql_path.name, schema)
            conn.execute(text(f"SET search_path TO {schema}, public;"))
            conn.execute(text(views_sql))

    return {
        "funds": len(funds_cfg),
        "portfolios": len(portfolios_cfg),
        "allocations": allocations_count,
    }

