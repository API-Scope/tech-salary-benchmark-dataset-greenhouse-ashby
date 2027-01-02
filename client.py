#!/usr/bin/env python3
"""Live USD Salary Quantile Calculator (P25 / Median / P75) from Greenhouse, Ashby & Lever.

Usage:
    export APIFY_TOKEN="apify_api_..."
    python client.py --query "staff engineer" --workplace remote --limit 200
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import urllib.request
from typing import Any

STANDBY_URL = "https://api.apify.com/v2/acts/api_scope~career-site-ats-jobs-api/run-sync-get-dataset-items"


def quantile(vals: list[float], q: float) -> float:
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, int(round((len(s) - 1) * q))))
    return s[idx]


def fetch_salary_jobs(token: str, query: str, workplace: str, providers: list[str], limit: int) -> list[dict[str, Any]]:
    payload = {
        "mode": "jobs",
        "query": query,
        "workplace_type": workplace,
        "providers": providers,
        "only_with_salary": True,
        "min_salary_usd": 20000,
        "limit": limit,
    }
    req = urllib.request.Request(
        STANDBY_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, list) else (data.get("items") or [])


def main() -> None:
    ap = argparse.ArgumentParser(description="Compute live P25/Median/P75 USD salary bands from ATS postings.")
    ap.add_argument("--query", default="software engineer")
    ap.add_argument("--workplace", default="", choices=["", "remote", "hybrid", "onsite"])
    ap.add_argument("--providers", default="greenhouse,ashby,lever,workable")
    ap.add_argument("--max-usd", type=float, default=800000.0, help="Trim outlier/fellowship stipends")
    ap.add_argument("--limit", type=int, default=200)
    args = ap.parse_args()

    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set APIFY_TOKEN first (free trial: https://apify.com/api_scope/career-site-ats-jobs-api)")

    provs = [p.strip().lower() for p in args.providers.split(",") if p.strip()]
    jobs = fetch_salary_jobs(token, args.query, args.workplace, provs, args.limit)
    mids: list[float] = []
    by_wp: dict[str, list[float]] = {}
    for j in jobs:
        lo = j.get("salaryAnnualUsdMin") or j.get("salary_annual_usd_min")
        hi = j.get("salaryAnnualUsdMax") or j.get("salary_annual_usd_max") or lo
        if not lo:
            continue
        mid = (float(lo) + float(hi)) / 2.0
        if 20000 <= mid <= args.max_usd:
            mids.append(mid)
            by_wp.setdefault(j.get("workplaceType") or "unknown", []).append(mid)

    if not mids:
        raise SystemExit("No salary postings matched that filter.")

    print(f"Query: {args.query!r} | Sample n={len(mids)} (outliers >${args.max_usd:,.0f} trimmed)")
    print(f"  Overall  P25=${quantile(mids, 0.25):,.0f} | Median=${statistics.median(mids):,.0f} | P75=${quantile(mids, 0.75):,.0f}")
    for wp, vals in sorted(by_wp.items(), key=lambda kv: -len(kv[1])):
        print(f"  {wp:<8} n={len(vals):<4} Median=${statistics.median(vals):,.0f}")


if __name__ == "__main__":
    main()
