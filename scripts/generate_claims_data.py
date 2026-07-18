"""Generate synthetic **life & disability** insurance claims for the Principal demo.

Tailored for a benefits & protection / retirement-income-solutions audience.
This is the life/disability analogue of the property-casualty Allstate demo:
Life, Short-Term Disability (STD) and Long-Term Disability (LTD) claims with
realistic causes, statuses, benefit amounts, adjuster notes and risk flags —
spread across ~24 months and the US states so the dashboard trends and
"claims by state" views are meaningful.

NO real customer data. Deterministic (seeded) so the dry run and the live
session show identical numbers.

Usage:
    python scripts/generate_claims_data.py --count 800 --out data/claims/claims.json
"""
from __future__ import annotations

import argparse
import json
import os
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 4242

CLAIM_TYPES = ["Life", "Short-Term Disability", "Long-Term Disability"]
TYPE_WEIGHTS = [0.22, 0.40, 0.38]

PRODUCTS = {
    "Life": ["Group Term Life", "Voluntary Life", "Group Universal Life"],
    "Short-Term Disability": ["Group STD", "Voluntary STD"],
    "Long-Term Disability": ["Group LTD", "Individual Disability Income"],
}

STATUSES = ["Submitted", "In Review", "Pending Info", "Approved", "Paid", "Denied", "Closed"]
STATUS_WEIGHTS = [0.10, 0.20, 0.14, 0.16, 0.22, 0.10, 0.08]

DISABILITY_CAUSES = {
    "Musculoskeletal": 0.26, "Mental Health": 0.18, "Cancer": 0.13,
    "Pregnancy": 0.12, "Cardiovascular": 0.10, "Injury": 0.11,
    "Neurological": 0.06, "Other": 0.04,
}
LIFE_CAUSES = {"Natural / Illness": 0.55, "Accident": 0.22, "Cardiovascular": 0.15, "Other": 0.08}

DIAGNOSES = {
    "Musculoskeletal": ["Lumbar disc herniation", "Rotator cuff tear", "Knee osteoarthritis",
                        "Cervical radiculopathy", "Post-surgical recovery (spinal fusion)"],
    "Mental Health": ["Major depressive disorder", "Generalized anxiety disorder",
                     "PTSD", "Bipolar disorder"],
    "Cancer": ["Breast carcinoma", "Colorectal cancer", "Lymphoma", "Prostate cancer"],
    "Pregnancy": ["Complicated pregnancy", "Post-partum recovery", "Gestational complications"],
    "Cardiovascular": ["Myocardial infarction", "Congestive heart failure", "Stroke recovery"],
    "Injury": ["Fracture (lower extremity)", "Traumatic brain injury", "Multiple trauma (MVA)"],
    "Neurological": ["Multiple sclerosis", "Parkinson's disease", "Seizure disorder"],
    "Natural / Illness": ["Terminal illness", "Organ failure", "Complications of diabetes"],
    "Accident": ["Fatal motor-vehicle accident", "Accidental fall", "Occupational accident"],
    "Other": ["Unspecified", "Autoimmune disorder"],
}

OCCUPATION_CLASSES = ["1A (professional/office)", "2A (light manual)",
                      "3A (skilled manual)", "4A (heavy manual)"]

# State weights (roughly population-scaled; a few Principal-heavy states nudged up)
STATE_WEIGHTS = {
    "IA": 6, "CA": 12, "TX": 10, "FL": 8, "NY": 7, "IL": 6, "PA": 5, "OH": 5,
    "GA": 4, "NC": 4, "MI": 4, "NJ": 3, "VA": 3, "WA": 3, "AZ": 3, "MA": 3,
    "TN": 3, "IN": 3, "MO": 3, "MN": 3, "WI": 3, "CO": 2, "MD": 2, "OR": 2,
    "NE": 2, "KS": 2, "SD": 1, "ND": 1,
}

RISK_FLAGS = ["contestable_period", "missing_APS", "high_severity", "duplicate_suspected",
              "occupation_mismatch", "late_filing", "prior_claim_history"]


def _weighted(d: dict):
    keys = list(d.keys())
    weights = list(d.values())
    return random.choices(keys, weights=weights, k=1)[0]


def _benefit_amount(claim_type: str) -> tuple:
    if claim_type == "Life":
        amt = random.choice([50000, 100000, 150000, 250000, 500000, 750000, 1000000])
        return amt, 0
    # disability: monthly benefit (~60% of salary), total over benefit period
    monthly = random.choice([1500, 2200, 2800, 3500, 4200, 5000, 6500])
    months = 3 if claim_type == "Short-Term Disability" else random.choice([12, 24, 36, 60])
    return monthly * months, monthly


def _adjuster_note(claim_type, cause, diagnosis, status, occ_class) -> str:
    templates = [
        f"Claimant filed {claim_type} claim; primary condition {diagnosis} ({cause}). "
        f"Occupation class {occ_class}. Current status: {status}.",
        f"{cause} claim — {diagnosis}. Reviewing medical documentation and attending "
        f"physician statement. Status {status}.",
        f"{claim_type} claim for {diagnosis}. Functional capacity evaluation pending. "
        f"Occupation {occ_class}. {status}.",
        f"Benefit eligibility under review for {diagnosis} ({cause}). Elimination period "
        f"verified. Status: {status}.",
    ]
    return random.choice(templates)


def generate(count: int) -> list:
    random.seed(SEED)
    try:
        from faker import Faker
        faker = Faker()
        Faker.seed(SEED)
        name_fn = faker.name
        emp_fn = faker.company
    except Exception:
        name_fn = lambda: random.choice(["Alex Doe", "Sam Lee", "Jordan Kim", "Riley Fox", "Casey Ray"])
        emp_fn = lambda: random.choice(["Cedar Foods", "Northwind Mfg", "Acme Retail", "Blue River Health"])

    start = date(2024, 8, 1)
    horizon_days = 700  # ~ through mid-2026
    claims = []
    for i in range(count):
        claim_type = random.choices(CLAIM_TYPES, weights=TYPE_WEIGHTS, k=1)[0]
        cause = _weighted(LIFE_CAUSES if claim_type == "Life" else DISABILITY_CAUSES)
        diagnosis = random.choice(DIAGNOSES.get(cause, ["Unspecified"]))
        status = random.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]
        occ_class = random.choice(OCCUPATION_CLASSES)
        state = _weighted(STATE_WEIGHTS)
        filed = start + timedelta(days=random.randint(0, horizon_days))
        incurred = filed - timedelta(days=random.randint(5, 90))
        decided = None
        if status in ("Approved", "Paid", "Denied", "Closed"):
            decided = filed + timedelta(days=random.randint(7, 120))
        total_benefit, monthly_benefit = _benefit_amount(claim_type)
        flags = random.sample(RISK_FLAGS, k=random.choices([0, 1, 2], weights=[0.6, 0.3, 0.1])[0])
        fraud_score = round(min(0.98, random.betavariate(1.4, 12) + (0.15 if flags else 0)), 3)
        age = random.randint(23, 67) if claim_type != "Life" else random.randint(28, 84)

        claim = {
            "claim_id": f"CLM-{filed.strftime('%Y%m')}-{i:04d}",
            "policy_number": f"POL-{random.randint(100000, 999999)}",
            "product": random.choice(PRODUCTS[claim_type]),
            "claim_type": claim_type,
            "status": status,
            "claimant_name": name_fn(),
            "claimant_age": age,
            "occupation_class": occ_class,
            "employer_group": emp_fn(),
            "state": state,
            "cause_category": cause,
            "diagnosis": diagnosis,
            "filed_date": filed.isoformat(),
            "incurred_date": incurred.isoformat(),
            "decision_date": decided.isoformat() if decided else None,
            "filed_month": filed.strftime("%Y-%m"),
            "benefit_amount": total_benefit,
            "monthly_benefit": monthly_benefit,
            "elimination_period_days": 0 if claim_type == "Life" else random.choice([7, 14, 30, 90, 180]),
            "benefit_period_months": 0 if claim_type == "Life" else random.choice([3, 12, 24, 36, 60]),
            "adjuster": random.choice(["A. Nguyen", "B. Patel", "C. Johnson", "D. Reyes", "E. Kowalski"]),
            "risk_flags": flags,
            "fraud_score": fraud_score,
            "documents": random.sample(
                (["Claim Form", "Death Certificate", "Beneficiary Designation",
                  "Attending Physician Statement", "Medical Records", "Employer Statement"]
                 if claim_type == "Life" else
                 ["Claim Form", "Attending Physician Statement", "Functional Capacity Eval",
                  "Wage & Salary Records", "Medical Records", "Employer Statement"]),
                k=random.randint(2, 4),
            ),
            "notes": _adjuster_note(claim_type, cause, diagnosis, status, occ_class),
        }
        claims.append(claim)
    return claims


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=800)
    ap.add_argument("--out", default="data/claims/claims.json")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    out_path = root / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    claims = generate(args.count)
    out_path.write_text(json.dumps(claims, indent=2))

    # quick summary
    from collections import Counter
    by_type = Counter(c["claim_type"] for c in claims)
    by_status = Counter(c["status"] for c in claims)
    total_paid = sum(c["benefit_amount"] for c in claims if c["status"] == "Paid")
    print(f"Wrote {len(claims)} claims -> {out_path}")
    print(f"  by type: {dict(by_type)}")
    print(f"  by status: {dict(by_status)}")
    print(f"  total paid benefit: ${total_paid:,}")


if __name__ == "__main__":
    main()
