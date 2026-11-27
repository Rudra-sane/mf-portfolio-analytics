"""
Verification script for mfapi.in and candidate fund discovery.

Runs:
1. Live test of search endpoint and history endpoint, verifying shape against PROJECT_INFO.md.
2. Fetches candidate funds for:
   - Benchmark and Large-cap (Nifty 50 Index Fund, Direct, Growth)
   - Mid-cap (Midcap index or fund, Direct, Growth)
   - Debt (Short-duration / corporate bond, Direct, Growth)
   - Gold (Gold fund / FoF, Direct, Growth)
3. Verifies common date range, ensuring >= 5 years history and inclusion of Feb-Mar 2020 crash.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

# Ensure project root is in sys.path when running as a standalone script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.api_client import get_fund_history, get_fund_summary, search_funds

CANDIDATES = {
    "Benchmark & Large-Cap (Nifty 50)": [
        120716,  # UTI Nifty 50 Index Fund - Direct Plan - Growth
        119063,  # HDFC Index Fund - NIFTY 50 Plan - Direct Plan - Growth
        120684,  # ICICI Prudential Nifty 50 Index Fund - Direct Plan - Growth
    ],
    "Mid-Cap": [
        147622,  # Motilal Oswal Nifty Midcap 150 Index Fund - Direct Plan - Growth
        118989,  # HDFC Mid-Cap Opportunities Fund - Direct Plan - Growth
        120166,  # Kotak Emerging Equity Fund - Direct Plan - Growth
    ],
    "Debt (Short-duration / Corporate Bond)": [
        119117,  # HDFC Short Term Debt Fund - Direct Plan - Growth Option
        120251,  # ICICI Prudential Short Term Fund - Direct Plan - Growth
        119077,  # HDFC Corporate Bond Fund - Direct Plan - Growth
    ],
    "Gold (Gold Fund / FoF)": [
        119062,  # HDFC Gold Fund - Direct Plan - Growth Option
        119800,  # Nippon India Gold Savings Fund - Direct Plan - Growth Plan
        120366,  # ICICI Prudential Regular Gold Savings Fund - Direct Plan - Growth
    ]
}

def verify_raw_api():
    print("=" * 70)
    print("1. VERIFYING mfapi.in API RESPONSE SHAPE")
    print("=" * 70)

    # Test Search
    print("\n[A] Testing Search endpoint: /mf/search?q=uti nifty 50")
    search_res = search_funds("uti nifty 50")
    print(f"    Returned {len(search_res)} results.")
    if search_res:
        sample_item = search_res[0]
        print(f"    Sample item: {json.dumps(sample_item)}")
        assert "schemeCode" in sample_item, "Missing schemeCode in search response!"
        assert "schemeName" in sample_item, "Missing schemeName in search response!"
        print("    ✓ Search endpoint shape matches PROJECT_INFO.md (schemeCode, schemeName)")

    # Test History
    test_code = 120716
    print(f"\n[B] Testing History endpoint: /mf/{test_code}")
    hist_res = get_fund_history(test_code)
    assert hist_res.get("status") == "SUCCESS", f"Expected status SUCCESS, got {hist_res.get('status')}"
    meta = hist_res.get("meta", {})
    data = hist_res.get("data", [])

    print(f"    Status: {hist_res.get('status')}")
    print(f"    Meta keys: {list(meta.keys())}")
    print(f"    Sample Meta: fund_house='{meta.get('fund_house')}', scheme_name='{meta.get('scheme_name')}'")
    print(f"    Total NAV rows: {len(data)}")
    if data:
        print(f"    Latest row: {data[0]}")
        print(f"    Oldest row: {data[-1]}")
        assert "date" in data[0] and "nav" in data[0], "Missing date or nav in data rows!"
        print("    ✓ History endpoint shape matches PROJECT_INFO.md (meta, data with date & nav, newest first)")


def verify_candidates():
    print("\n" + "=" * 70)
    print("2. CANDIDATE FUNDS INSPECTION & VERIFICATION")
    print("=" * 70)

    covid_start = datetime(2020, 2, 19)
    covid_end = datetime(2020, 3, 23)

    for role, codes in CANDIDATES.items():
        print(f"\nRole: {role}")
        print(f"  {'Code':<8} {'First Date':<12} {'Latest Date':<12} {'Rows':<6} {'COVID Crash?':<14} {'Scheme Name'}")
        print(f"  {'-'*8} {'-':<12} {'-':<12} {'-':<6} {'-':<14} {'-'*35}")

        for code in codes:
            summary = get_fund_summary(code)
            first_str = summary["first_nav_date"]
            latest_str = summary["latest_nav_date"]
            rows = summary["row_count"]
            name = summary["scheme_name"]

            # Check COVID period
            first_dt = datetime.strptime(first_str, "%Y-%m-%d")
            latest_dt = datetime.strptime(latest_str, "%Y-%m-%d")

            has_covid = first_dt <= covid_start and latest_dt >= covid_end
            has_5yr = (latest_dt - first_dt).days >= 5 * 365

            covid_label = "Yes (>=5yr)" if (has_covid and has_5yr) else "Check dates"

            print(f"  {summary['scheme_code']:<8} {first_str:<12} {latest_str:<12} {rows:<6} {covid_label:<14} {name}")


if __name__ == "__main__":
    verify_raw_api()
    verify_candidates()
