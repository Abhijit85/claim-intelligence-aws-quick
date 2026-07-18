"""Render dashboard/claims_360.html from the current claims data + template.

Reads live analytics from the ClaimsStore (Atlas if configured, else local
synthetic data) and injects them into the self-contained HTML template.
    python scripts/build_dashboard.py
"""
from __future__ import annotations
import json, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.config import load_project_env  # noqa: E402
from src.claims.store import ClaimsStore  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    load_project_env()
    s = ClaimsStore()
    claims = s._live_claims()
    data = {"kpis": s.claims_360(), "by_state": s.claims_by_state(),
            "trends": s.monthly_trends(), "top_claims": s.top_claims(limit=8)}
    tt = defaultdict(lambda: defaultdict(int))
    for c in claims:
        tt[c.get("filed_month") or c.get("filed_date", "")[:7]][c["claim_type"]] += 1
    months = sorted(m for m in tt if m)
    data["trends_by_type"] = {"months": months,
        "Life": [tt[m]["Life"] for m in months],
        "Short-Term Disability": [tt[m]["Short-Term Disability"] for m in months],
        "Long-Term Disability": [tt[m]["Long-Term Disability"] for m in months]}
    tpl = open(os.path.join(ROOT, "dashboard", "claims_360_template.html")).read()
    out = tpl.replace("__DATA__", json.dumps(data))
    open(os.path.join(ROOT, "dashboard", "claims_360.html"), "w").write(out)
    print(f"Built dashboard/claims_360.html from {len(claims)} claims ({s.backend}).")


if __name__ == "__main__":
    main()
