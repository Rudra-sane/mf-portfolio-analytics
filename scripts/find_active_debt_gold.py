"""
Find active Debt and Gold funds from major AMCs with continuous history.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.api_client import get_fund_summary, search_funds

AMC_QUERIES = [
    # Debt: Corporate Bond & Short Term
    ("Debt - HDFC Corp Bond", "HDFC Corporate Bond Fund - Direct Plan"),
    ("Debt - ICICI Corp Bond", "ICICI Prudential Corporate Bond Fund - Direct Plan - Growth"),
    ("Debt - SBI Corp Bond", "SBI Corporate Bond Fund - Direct Plan - Growth"),
    ("Debt - HDFC Short Term", "HDFC Short Term Debt Fund - Direct Plan"),
    ("Debt - ICICI Short Term", "ICICI Prudential Short Term Fund - Direct Plan - Growth"),
    ("Debt - Kotak Corporate Bond", "Kotak Corporate Bond Fund - Direct Plan - Growth"),
    # Gold: Gold Savings / FoF
    ("Gold - SBI", "SBI Gold Fund - Direct Plan - Growth"),
    ("Gold - HDFC", "HDFC Gold Fund - Direct Plan"),
    ("Gold - ICICI", "ICICI Prudential Regular Gold Savings Fund - Direct Plan"),
    ("Gold - Nippon", "Nippon India Gold Savings Fund - Direct Plan"),
    ("Gold - Kotak", "Kotak Gold Fund - Direct Plan - Growth"),
    ("Gold - Axis", "Axis Gold Fund - Direct Plan - Growth"),
]

def main():
    print(f"{'Role/Query':<28} {'Code':<8} {'First Date':<12} {'Latest Date':<12} {'Rows':<6} {'Scheme Name'}")
    print(f"{'-'*28} {'-'*8} {'-'*12} {'-'*12} {'-'*6} {'-'*45}")

    for label, q in AMC_QUERIES:
        matches = search_funds(q)
        # Filter for Direct & Growth
        matches = [
            m
            for m in matches
            if "direct" in m["schemeName"].lower() and "growth" in m["schemeName"].lower()
        ]
        for m in matches[:2]:
            code = m["schemeCode"]
            try:
                s = get_fund_summary(code)
                # Only show if still active in 2026
                if s["latest_nav_date"].startswith("2026"):
                    print(f"{label:<28} {s['scheme_code']:<8} {s['first_nav_date']:<12} {s['latest_nav_date']:<12} {s['row_count']:<6} {s['scheme_name']}")
            except Exception:
                pass

if __name__ == "__main__":
    main()
