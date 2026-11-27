"""
tests/test_dashboard_apptest.py: Streamlit AppTest for the horizontal multi-tab analytics dashboard.

Validates:
1. Dashboard loads cleanly without .streamlit/secrets.toml using environment fallback.
2. Uses the isolated, seeded analytics_test schema fixture so tests NEVER touch production data.
3. Renders all 4 horizontal views without exceptions:
   - Portfolio Summary
   - Risk & Fund Drill-Down
   - Pipeline Observability
   - Monthly SIP Simulator
"""
from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

from pipeline.config import load_env

load_env()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_PATH = str(PROJECT_ROOT / "dashboard" / "app.py")


def test_dashboard_starts_without_secrets_toml(seeded_views_engine, monkeypatch):
    """Confirms get_db_engine handles absence of secrets.toml gracefully using test schema."""
    monkeypatch.setenv("MF_SCHEMA", "analytics_test")
    from dashboard.app import get_db_engine
    get_db_engine.clear()
    engine = get_db_engine()
    assert engine is not None


def test_dashboard_all_four_pages(seeded_views_engine, monkeypatch):
    """
    Runs Streamlit AppTest across the entire multi-tab dashboard against seeded analytics_test schema,
    asserting zero exceptions, zero dependency on production data, and successful rendering of all 4 views.
    """
    monkeypatch.setenv("MF_SCHEMA", "analytics_test")
    from dashboard.app import get_db_engine
    get_db_engine.clear()

    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    assert not at.exception, f"Dashboard raised exception: {at.exception}"
    # Verify that all 4 main tabs are present
    assert len(at.tabs) >= 4, f"Expected at least 4 tabs, found {len(at.tabs)}"
