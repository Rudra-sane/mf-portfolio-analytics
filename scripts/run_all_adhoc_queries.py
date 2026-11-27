"""
scripts/run_all_adhoc_queries.py: Execute all 10 ad-hoc queries and print real output.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
from sqlalchemy import text
from pipeline.config import load_env
from pipeline.db import create_db_engine

def main():
    load_env()
    engine = create_db_engine()
    adhoc_dir = PROJECT_ROOT / "sql" / "adhoc"
    query_files = sorted(adhoc_dir.glob("*.sql"))

    with engine.connect() as conn:
        for q_file in query_files:
            print("\n" + "=" * 90)
            print(f"QUERY: {q_file.name}")
            print("=" * 90)
            sql_text = q_file.read_text(encoding="utf-8")
            # Strip SET search_path lines and comments
            statements = [s.strip() for s in sql_text.split(";") if s.strip()]
            for stmt in statements:
                if stmt.upper().startswith("SET"):
                    continue
                # If there are multiple SELECTs, run the main one
                if "SELECT" in stmt.upper():
                    try:
                        df = pd.read_sql(text(stmt), conn)
                        print(df.head(5).to_string(index=False))
                        print(f"[Total rows returned: {len(df)}]")
                    except Exception as e:
                        print(f"Error running query: {e}")

if __name__ == "__main__":
    main()
