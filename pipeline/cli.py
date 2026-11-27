"""
Command-line interface for MF Portfolio Analytics.

Usage:
    python -m pipeline.cli <command> [options]

Commands (added one phase at a time):
    Phase 0:  check-db
    Phase 1:  find-funds
    Phase 2:  init-db, ingest
    Phase 3:  quality
    Phase 4:  build-portfolios
    Phase 5:  metrics
    Phase 6:  report
    Phase 7:  run-all

Design: each command is a plain function that takes an argparse.Namespace
and returns an integer exit code (0 = success, non-zero = failure).
No frameworks — just argparse, so it works cross-platform without Make.
"""
from __future__ import annotations

import argparse
import logging
import sys

from pipeline.config import load_env

# Configure logging once here, at the top of the entry point.
# Every other module uses logging.getLogger(__name__) and inherits this config.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# =============================================================
# Phase 0: check-db
# =============================================================

def cmd_check_db(args: argparse.Namespace) -> int:
    """
    Verify the database connection and print key facts.

    Use this command every time you switch between local Docker
    and Supabase to confirm you are pointing at the right database.

    Prints:
        - Masked host (password replaced with ***)
        - Database name
        - Schema name (from config.yaml)
        - Postgres version string
    Returns 0 on success, 1 on failure.
    """
    # Import here (not at module top) so the CLI loads fast even if
    # a dependency is missing — the error surfaces only when you run check-db
    from sqlalchemy import text

    from pipeline.config import get_database_url, get_schema, load_config
    from pipeline.db import create_db_engine, get_host_and_db, mask_password

    try:
        raw_url = get_database_url()
        config = load_config()
        schema = get_schema(config)

        host, dbname = get_host_and_db(raw_url)

        # Print the target BEFORE opening the connection so the user
        # knows where we are trying to connect even if it fails
        print()
        print(f"  Target host    : {host}")
        print(f"  Database       : {dbname}")
        print(f"  Schema         : {schema}")
        print(f"  URL (masked)   : {mask_password(raw_url)}")

        engine = create_db_engine(schema=schema)

        with engine.connect() as conn:
            # version() returns e.g. "PostgreSQL 16.3 on x86_64-pc-linux-gnu, ..."
            # We only need the first part before the comma
            full_version: str = conn.execute(text("SELECT version()")).scalar() or ""
            short_version = full_version.split(",")[0]
            print(f"  Postgres       : {short_version}")
            print()
            print("  ✓ Connection successful!")
            print()

        return 0

    except Exception as exc:
        # Show the error clearly without a full traceback — actionable, not scary
        logger.error("Connection failed: %s", exc)
        print()
        print("  ✗ Connection failed.")
        print("    Check:")
        print("    1. Is Docker running?  (docker compose up -d)")
        print("    2. Is DATABASE_URL correct in .env?")
        print("    3. Does the password contain special chars that need URL-encoding?")
        print()
        return 1


# =============================================================
# Phase 1: find-funds
# =============================================================

def cmd_find_funds(args: argparse.Namespace) -> int:
    """
    Search mfapi.in for funds matching a query string.

    Prints matching scheme codes and names. If --detail is passed,
    fetches NAV history for each to show date ranges and row count.
    """
    from pipeline.api_client import get_fund_summary, search_funds

    query = args.query.strip()
    print(f"\nSearching mfapi.in for: '{query}'...")

    try:
        results = search_funds(query)
    except Exception as exc:
        logger.error("Search failed: %s", exc)
        print(f"  ✗ Search failed: {exc}\n")
        return 1

    if not results:
        print("  No funds found matching that query.\n")
        return 0

    top_n = min(len(results), args.top)
    print(f"  Found {len(results)} matches (showing top {top_n}):\n")

    if not args.detail:
        print(f"  {'Scheme Code':<12} {'Scheme Name'}")
        print(f"  {'-'*12} {'-'*60}")
        for item in results[:top_n]:
            code = item.get("schemeCode", "")
            name = item.get("schemeName", "")
            print(f"  {str(code):<12} {name}")
        print("\n  Tip: Run with --detail to see date ranges and row counts.")
        print("  Example: python -m pipeline.cli find-funds \"nifty 50 direct growth\" --detail --top 5\n")
        return 0

    print(f"  {'Code':<8} {'First NAV':<12} {'Latest NAV':<12} {'Rows':<6} {'Category':<22} {'Scheme Name'}")
    print(f"  {'-'*8} {'-'*12} {'-'*12} {'-'*6} {'-'*22} {'-'*40}")

    for item in results[:top_n]:
        code = item.get("schemeCode")
        if not code:
            continue
        try:
            summary = get_fund_summary(code)
            c_code = str(summary["scheme_code"])
            c_first = summary["first_nav_date"]
            c_last = summary["latest_nav_date"]
            c_rows = str(summary["row_count"])
            c_cat = summary["scheme_category"][:20]
            c_name = summary["scheme_name"]
            print(f"  {c_code:<8} {c_first:<12} {c_last:<12} {c_rows:<6} {c_cat:<22} {c_name}")
        except Exception as exc:
            logger.warning("Could not fetch details for %s: %s", code, exc)
            name = item.get("schemeName", "Unknown")
            print(f"  {str(code):<8} {'ERR':<12} {'ERR':<12} {'-':<6} {'-':<22} {name}")

    print()
    return 0


# =============================================================
# Phase 2: init-db and ingest
# =============================================================

def cmd_init_db(args: argparse.Namespace) -> int:
    """
    Initialize database schema (sql/01_schema.sql) and populate funds/portfolios from config.yaml.
    """
    from pipeline.config import load_config
    from pipeline.db import create_db_engine, init_db

    try:
        config = load_config()
        engine = create_db_engine()
        result = init_db(engine, config)
        print("  ✓ Schema and metadata initialized successfully!")
        print(f"    - Funds registered      : {result['funds']}")
        print(f"    - Portfolios registered : {result['portfolios']}")
        print(f"    - Allocations mapped    : {result['allocations']}\n")
        return 0
    except Exception as exc:
        logger.error("Database initialization failed: %s", exc)
        print(f"\n  ✗ Database initialization failed: {exc}\n")
        return 1


def cmd_ingest(args: argparse.Namespace) -> int:
    """
    Fetch NAV history from mfapi.in and incrementally ingest new rows into nav_history.
    """
    from pipeline.db import create_db_engine
    from pipeline.ingest import run_ingest

    try:
        engine = create_db_engine()
        res = run_ingest(engine)
        print("\n" + "=" * 70)
        print(f"NAV Ingestion Summary (Run #{res['run_id']}) — Status: {res['status']}")
        print("=" * 70)
        print(f"  Funds processed : {res['funds_succeeded']}/{res['funds_requested']}")
        print(f"  New rows added  : {res['rows_inserted']}")
        print("\n  Per-Fund Breakdown:")
        print(f"  {'Scheme Code':<12} {'New Rows':<10} {'Total in DB':<12} {'Scheme Name'}")
        print(f"  {'-'*12} {'-'*10} {'-'*12} {'-'*30}")
        for name, info in res.get("funds", {}).items():
            print(f"  {str(info['scheme_code']):<12} {info['new_rows']:<10} {info['total_rows']:<12} {name}")
        print()
        return 0 if res["status"] in ("SUCCESS", "PARTIAL") else 1
    except Exception as exc:
        logger.error("Ingestion failed: %s", exc)
        print(f"\n  ✗ Ingestion failed: {exc}\n")
        return 1


# =============================================================
# Phase 3: quality
# =============================================================

def cmd_quality(args: argparse.Namespace) -> int:
    """
    Execute all 9 data quality assertions and record findings in data_quality_log.
    """
    from pipeline.db import create_db_engine
    from pipeline.quality import run_data_quality_checks

    try:
        engine = create_db_engine()
        print("\nExecuting Data Quality Audit...")
        results = run_data_quality_checks(engine)

        print("\n" + "=" * 85)
        print(f"{'Check Name':<32} {'Severity':<10} {'Status':<8} {'Message'}")
        print("=" * 85)

        critical_failure = False
        has_warnings = False

        for r in results:
            name = r["check_name"]
            sev = r["severity"]
            stat = r["status"]
            msg = r["details"].get("message", "")

            # Highlight status visually
            stat_str = f"[{stat}]"
            print(f"{name:<32} {sev:<10} {stat_str:<8} {msg}")

            if sev == "CRITICAL" and stat == "FAIL":
                critical_failure = True
            if stat == "WARN":
                has_warnings = True

        print("=" * 85)

        # Print detailed breakdown for gaps or jumps if detected
        gaps_check = next((r for r in results if r["check_name"] == "nav_date_gaps"), None)
        if gaps_check and gaps_check["status"] == "WARN":
            print("\n  [!] Honest Data Audit - Real Gaps Detected in NAV History:")
            for g in gaps_check["details"].get("all_gaps", []):
                win_tag = "[IN ANALYSIS WINDOW]" if g.get("in_analysis_window") else "[PRE-ANALYSIS]"
                print(f"      - {g['scheme_name']}: {g['gap_calendar_days']} days gap from {g['from_date']} to {g['to_date']} {win_tag}")
            missing_bdays = gaps_check["details"].get("missing_business_days_in_analysis_window", {})
            if missing_bdays:
                print("\n  [i] Missing Business Days (Mon-Fri) per Fund in Analysis Window:")
                for fund_nm, cnt in missing_bdays.items():
                    print(f"      - {fund_nm}: {cnt} missing business days")

        jumps_check = next((r for r in results if r["check_name"] == "suspicious_daily_nav_jump"), None)
        if jumps_check and jumps_check["status"] == "WARN":
            print("\n  [!] Daily NAV Jumps Exceeding Threshold:")
            for j in jumps_check["details"].get("jumps", []):
                win_tag = "[IN ANALYSIS WINDOW]" if j.get("in_analysis_window") else "[PRE-ANALYSIS]"
                print(f"      - {j['scheme_name']}: {j['move_pct']} move on {j['nav_date']} (from {j['prev_nav']} to {j['nav']}) {win_tag}")

        print()
        if critical_failure:
            print("  ✗ CRITICAL QUALITY FAILURE: Pipeline halted.\n")
            return 1

        print("  ✓ All critical quality checks passed.")
        if has_warnings:
            print("    (Review warnings logged above for real-world AMFI market anomalies)\n")
        else:
            print()
        return 0

    except Exception as exc:
        logger.error("Data quality audit failed: %s", exc)
        print(f"\n  ✗ Quality check execution error: {exc}\n")
        return 1


def cmd_build_portfolios(args: argparse.Namespace) -> int:
    """Subcommand: calculate daily portfolio values and persist to database."""
    from pipeline.config import load_config
    from pipeline.db import create_db_engine
    from pipeline.portfolio_engine import build_all_portfolios

    try:
        engine = create_db_engine()
        config = load_config()

        print("\nCalculating Daily Model Portfolio Valuations...")
        result = build_all_portfolios(engine, config)

        if result.get("status") != "SUCCESS":
            print(f"  ✗ Portfolio valuation failed: {result}")
            return 1

        print("\n" + "=" * 80)
        print("PORTFOLIO VALUATION SUMMARY")
        print("=" * 80)
        print(f"{'Portfolio Name':<20} {'Days':<8} {'Start Val (₹)':<16} {'End Val (₹)':<16} {'Rebalances'}")
        print("-" * 80)
        for name, p in result.get("portfolios", {}).items():
            print(f"{name:<20} {p['days']:<8} ₹{p['start_value']:<15.2f} ₹{p['end_value']:<15.2f} {p['rebalances']}")
        print("=" * 80)
        print(f"  ✓ Successfully persisted {result['total_rows_inserted']} daily valuation records!\n")

        # Re-run Check 9 after build-portfolios
        print("Executing Post-Build Independent Reconciliation (Check 9)...")
        from pipeline.quality import check_portfolio_value_reconciliation
        with engine.connect() as conn:
            chk9 = check_portfolio_value_reconciliation(conn)
        print(f"  {chk9['check_name']:<32} {chk9['severity']:<8} [{chk9['status']:<4}] {chk9.get('details', {}).get('message', '')}\n")
        if chk9["status"] == "FAIL":
            return 1
        return 0

    except Exception as exc:
        logger.error("Portfolio valuation calculation failed: %s", exc)
        print(f"\n  ✗ Portfolio valuation error: {exc}\n")
        return 1


# =============================================================
# Phase 5: metrics
# =============================================================

def cmd_metrics(args: argparse.Namespace) -> int:
    """
    Execute Phase 5 reporting views, display summary KPIs, and export CSVs.

    Outputs key analytical views to console and persists dashboard-ready CSV
    extracts into the exports/ directory for Streamlit, Power BI, and Excel.
    """
    from pathlib import Path
    import pandas as pd
    from sqlalchemy import text
    from pipeline.config import get_schema, load_config
    from pipeline.db import create_db_engine, init_db

    try:
        config = load_config()
        schema = get_schema(config)
        engine = create_db_engine(schema=schema)

        # Ensure schema views are compiled and up to date
        init_db(engine, config)

        project_root = Path(__file__).resolve().parent.parent
        exports_dir = project_root / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)

        print("\n" + "=" * 90)
        print("PORTFOLIO PERFORMANCE & RISK METRICS (v_portfolio_summary)")
        print("=" * 90)
        with engine.connect() as conn:
            summary_df = pd.read_sql(text("SELECT * FROM v_portfolio_summary"), conn)
            print(summary_df.to_string(index=False))
            summary_df.to_csv(exports_dir / "portfolio_summary.csv", index=False)

            print("\n" + "=" * 90)
            print("CALENDAR YEAR RETURNS (v_portfolio_calendar_year_returns)")
            print("=" * 90)
            cal_df = pd.read_sql(text("SELECT * FROM v_portfolio_calendar_year_returns"), conn)
            print(cal_df.to_string(index=False))
            cal_df.to_csv(exports_dir / "portfolio_calendar_year_returns.csv", index=False)

            print("\n" + "=" * 90)
            print("STRESS PERIOD PERFORMANCE (v_stress_period_performance)")
            print("=" * 90)
            stress_df = pd.read_sql(text("SELECT * FROM v_stress_period_performance"), conn)
            print(stress_df.to_string(index=False))
            stress_df.to_csv(exports_dir / "stress_period_performance.csv", index=False)

            print("\n" + "=" * 90)
            print("SIP SIMULATION (v_sip_simulation)")
            print("=" * 90)
            sip_df = pd.read_sql(text("SELECT * FROM v_sip_simulation"), conn)
            print(sip_df.to_string(index=False))
            sip_df.to_csv(exports_dir / "sip_simulation.csv", index=False)

            # Export daily series and health logs for dashboard consumption
            daily_df = pd.read_sql(text("SELECT * FROM v_portfolio_daily_returns"), conn)
            daily_df.to_csv(exports_dir / "portfolio_daily_returns.csv", index=False)

            health_df = pd.read_sql(text("SELECT * FROM v_data_health_latest"), conn)
            health_df.to_csv(exports_dir / "data_health_latest.csv", index=False)

        print("\n" + "=" * 90)
        print(f"  ✓ Exported 6 dashboard-ready CSVs to: {exports_dir}")
        print("=" * 90 + "\n")
        return 0

    except Exception as exc:
        logger.error("Metrics execution failed: %s", exc)
        print(f"\n  ✗ Metrics error: {exc}\n")
        return 1


# =============================================================
# Phase 6: report
# =============================================================

def cmd_report(args: argparse.Namespace) -> int:
    """
    Generate formatted weekly Excel report with Summary, Returns, Risk,
    Calendar Years, Data Health, and Assumptions sheets in reports/.
    """
    from pipeline.report import generate_weekly_report

    try:
        out_path = generate_weekly_report()
        print(f"\n  ✓ Successfully generated weekly Excel report at: {out_path}\n")
        return 0
    except Exception as exc:
        logger.error("Weekly report generation failed: %s", exc)
        print(f"\n  ✗ Weekly report error: {exc}\n")
        return 1


# =============================================================
# Phase 7: run-all
# =============================================================

def cmd_run_all(args: argparse.Namespace) -> int:
    """
    Orchestrate full pipeline end-to-end:
      1. Ingest (incremental NAV loading)
      2. Quality (all 9 data quality audits) - halts on CRITICAL failure
      3. Build Portfolios (rebalancing engine & daily valuations)
      4. Metrics (compile views & export CSVs to exports/)
      5. Report (generate weekly Excel workbook in reports/)

    Single Run Record:
      Creates a single pipeline_runs entry at the start and links both
      ingest and quality checks to that exact run_id.
    """
    from datetime import datetime
    from sqlalchemy import text
    from pipeline.config import get_schema, load_config
    from pipeline.db import create_db_engine, init_db
    from pipeline.ingest import run_ingest
    from pipeline.quality import run_data_quality_checks
    from pipeline.portfolio_engine import build_all_portfolios
    from pipeline.report import generate_weekly_report

    config = load_config()
    schema = get_schema(config)
    engine = create_db_engine(schema=schema)

    # 1. Initialize single pipeline_runs record
    with engine.begin() as conn:
        run_res = conn.execute(
            text(
                """
                INSERT INTO pipeline_runs (started_at, status, funds_requested)
                VALUES (NOW(), 'RUNNING', :f_req)
                RETURNING run_id;
                """
            ),
            {"f_req": len(config.get("funds", []))},
        )
        run_id: int = run_res.scalar_one()

    print("\n" + "=" * 90)
    print(f"PIPELINE RUN-ALL ORCHESTRATOR [Run #{run_id}]")
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 90)

    try:
        # Step 1: Ingest
        print(f"\n[Step 1/5] Incremental NAV Ingestion (Run #{run_id})...")
        ingest_res = run_ingest(engine, run_id=run_id)
        print(f"  ✓ Ingested {ingest_res['rows_inserted']} new rows across {ingest_res['funds_succeeded']}/{ingest_res['funds_requested']} funds.")

        # Step 2: Quality Audit (linked to run_id)
        print(f"\n[Step 2/5] Automated Data Quality Audit (Run #{run_id})...")
        dq_results = run_data_quality_checks(engine, run_id=run_id)
        has_critical_failure = False
        for chk in dq_results:
            name = chk["check_name"]
            sev = chk["severity"]
            stat = chk["status"]
            msg = chk.get("details", {}).get("message", "")
            status_tag = f"[{stat:<4}]"
            print(f"  {name:<32} {sev:<8} {status_tag} {msg}")
            if sev == "CRITICAL" and stat == "FAIL":
                has_critical_failure = True

        if has_critical_failure:
            err_msg = "Critical Data Quality check failed. Halting pipeline execution."
            logger.critical(err_msg)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        UPDATE pipeline_runs
                        SET finished_at = NOW(), status = 'FAILED', error_message = :err
                        WHERE run_id = :id;
                        """
                    ),
                    {"err": err_msg, "id": run_id},
                )
            print(f"\n  ✗ CRITICAL FAILURE: {err_msg}\n")
            return 1

        # Step 3: Build Portfolios
        print("\n[Step 3/5] Portfolio Engine Valuation & Quarterly Rebalancing...")
        port_res = build_all_portfolios(engine, config)
        print(f"  ✓ Persisted {port_res['total_rows_inserted']} daily valuations across {len(port_res['portfolios'])} portfolios.")

        # Step 3b: Post-Valuation Mathematical Reconciliation (Re-run Check 9)
        print("\n[Step 3b] Post-Valuation Independent Reconciliation (Check 9)...")
        from pipeline.quality import check_portfolio_value_reconciliation
        with engine.connect() as conn:
            chk9 = check_portfolio_value_reconciliation(conn)
        stat9 = chk9["status"]
        sev9 = chk9["severity"]
        name9 = chk9["check_name"]
        msg9 = chk9.get("details", {}).get("message", "")
        print(f"  {name9:<32} {sev9:<8} [{stat9:<4}] {msg9}")
        if stat9 == "FAIL":
            err_msg = f"Check 9 failed post-build reconciliation: {msg9}"
            logger.critical(err_msg)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        UPDATE pipeline_runs
                        SET finished_at = NOW(), status = 'FAILED', error_message = :err
                        WHERE run_id = :id;
                        """
                    ),
                    {"err": err_msg, "id": run_id},
                )
            print(f"\n  ✗ CRITICAL RECONCILIATION FAILURE: {err_msg}\n")
            return 1

        # Step 4: Metrics Views & CSV Exports
        print("\n[Step 4/5] Analytical Reporting Views & Dashboard CSV Exports...")
        init_db(engine, config)
        cmd_metrics(args)

        # Step 5: Weekly Excel Report
        print("\n[Step 5/5] Generating Weekly Formatted Excel Report...")
        excel_path = generate_weekly_report()
        print(f"  ✓ Report saved to: {excel_path}")

        # Complete run record
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE pipeline_runs
                    SET finished_at = NOW(),
                        status = 'SUCCESS',
                        funds_succeeded = :succ,
                        rows_inserted = :rows
                    WHERE run_id = :id;
                    """
                ),
                {
                    "succ": ingest_res["funds_succeeded"],
                    "rows": ingest_res["rows_inserted"],
                    "id": run_id,
                },
            )

        print("\n" + "=" * 90)
        print(f"  ✓ Pipeline Run #{run_id} completed successfully with exit code 0!")
        print("=" * 90 + "\n")
        return 0

    except Exception as exc:
        logger.error("Pipeline run-all failed: %s", exc)
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE pipeline_runs
                    SET finished_at = NOW(), status = 'FAILED', error_message = :err
                    WHERE run_id = :id;
                    """
                ),
                {"err": str(exc), "id": run_id},
            )
        print(f"\n  ✗ Pipeline run-all failed: {exc}\n")
        return 1


# =============================================================
# Parser
# =============================================================

def build_parser() -> argparse.ArgumentParser:
    """Build and return the top-level argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.cli",
        description="MF Portfolio Analytics Pipeline — data engineering project",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -m pipeline.cli check-db\n"
            "  python -m pipeline.cli find-funds 'nifty 50'\n"
            "  python -m pipeline.cli run-all\n"
        ),
    )

    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    subparsers.required = True

    # --- Phase 0: check-db ---
    p_check = subparsers.add_parser(
        "check-db",
        help="Verify the database connection and print Postgres version.",
    )
    p_check.set_defaults(func=cmd_check_db)

    # --- Phase 1: find-funds ---
    p_find = subparsers.add_parser(
        "find-funds",
        help="Search mfapi.in for funds by name. Use quotes for multi-word queries.",
    )
    p_find.add_argument(
        "query",
        help='Search text, e.g. "nifty 50 index direct growth"',
    )
    p_find.add_argument(
        "--detail",
        action="store_true",
        help=(
            "Also fetch NAV history for the top results and show "
            "first/latest date and row count. Slower (one API call per fund)."
        ),
    )
    p_find.add_argument(
        "--top",
        type=int,
        default=10,
        metavar="N",
        help="Maximum number of results to show (default: 10).",
    )
    p_find.set_defaults(func=cmd_find_funds)

    # --- Phase 2: init-db ---
    p_init = subparsers.add_parser(
        "init-db",
        help="Create analytics schema tables and load funds/portfolios from config.yaml.",
    )
    p_init.set_defaults(func=cmd_init_db)

    # --- Phase 2: ingest ---
    p_ingest = subparsers.add_parser(
        "ingest",
        help="Fetch NAVs from mfapi.in and incrementally load into nav_history.",
    )
    p_ingest.set_defaults(func=cmd_ingest)

    # --- Phase 3: quality ---
    p_quality = subparsers.add_parser(
        "quality",
        help="Run all 9 data quality checks and log results to data_quality_log.",
    )
    p_quality.set_defaults(func=cmd_quality)

    # --- Phase 4: build-portfolios ---
    p_portfolios = subparsers.add_parser(
        "build-portfolios",
        help="Compute daily portfolio valuations and persist to portfolio_daily_value.",
    )
    p_portfolios.set_defaults(func=cmd_build_portfolios)

    # --- Phase 5: metrics ---
    p_metrics = subparsers.add_parser(
        "metrics",
        help="Execute Phase 5 reporting views, print summary KPIs, and export CSVs to exports/.",
    )
    p_metrics.set_defaults(func=cmd_metrics)

    # --- Phase 6: report ---
    p_report = subparsers.add_parser(
        "report",
        help="Generate formatted weekly Excel workbook in reports/.",
    )
    p_report.set_defaults(func=cmd_report)

    # --- Phase 7: run-all ---
    p_run_all = subparsers.add_parser(
        "run-all",
        help="Execute full pipeline end-to-end (ingest, quality, build-portfolios, metrics, report).",
    )
    p_run_all.set_defaults(func=cmd_run_all)

    return parser


# =============================================================
# Entry point
# =============================================================

def main() -> None:
    """Main entry point. Loads .env, parses args, runs the chosen command."""
    load_env()          # Load .env before reading DATABASE_URL or config
    parser = build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
