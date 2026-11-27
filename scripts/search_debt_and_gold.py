"""
Search and inspect active Direct Plan Growth schemes for Debt and Gold.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.api_client import get_fund_summary, search_funds

def inspect_search(label: str, query: str, limit: int = 5):
    print(f"\nSearching for {label}: '{query}'")
    results = search_funds(query)
    direct_growth = [
        r
        for r in results
        if "direct" in r["schemeName"].lower() and "growth" in r["schemeName"].lower()
    ]
    print(f"Found {len(direct_growth)} Direct Growth matches. Inspecting top {limit}...")
    print(f"  {'Code':<8} {'First Date':<12} {'Latest Date':<12} {'Rows':<6} {'Category':<24} {'Scheme Name'}")
    print(f"  {'-'*8} {'-'*12} {'-'*12} {'-'*6} {'-'*24} {'-'*35}")
    for item in direct_growth[:limit]:
        code = item["schemeCode"]
        try:
            summary = get_fund_summary(code)
            print(f"  {summary['scheme_code']:<8} {summary['first_nav_date']:<12} {summary['latest_nav_date']:<12} {summary['row_count']:<6} {summary['scheme_category'][:22]:<24} {summary['scheme_name']}")
        except Exception as e:
            print(f"  {code:<8} Error: {e}")

if __name__ == "__main__":
    inspect_search("Debt - Corporate Bond", "corporate bond direct growth", limit=4)
    inspect_search("Debt - Short Duration", "short term direct growth", limit=4)
    inspect_search("Gold - FoF / Savings", "gold direct growth", limit=5)
