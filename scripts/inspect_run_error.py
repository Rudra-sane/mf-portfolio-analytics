"""
Inspect error messages from pipeline_runs.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text
from pipeline.config import load_env
from pipeline.db import create_db_engine

def main():
    load_env()
    engine = create_db_engine()
    with engine.connect() as conn:
        runs = conn.execute(
            text("SELECT run_id, status, error_message FROM pipeline_runs ORDER BY run_id DESC LIMIT 3")
        ).fetchall()
        for r in runs:
            print(f"\nRun #{r.run_id} ({r.status}):\n{r.error_message}")

if __name__ == "__main__":
    main()
