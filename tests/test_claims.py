"""Offline tests for the claims demo (local data, local session, local embeddings)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MONGODB_URI"] = ""
os.environ["EMBED_PROVIDER"] = "local"
os.environ["AGENT_SESSION_BACKEND"] = "local"

from src.claims.store import ClaimsStore          # noqa: E402
from src.claims.agent import ClaimsAgent          # noqa: E402


def _store():
    return ClaimsStore(uri="")


def test_data_loaded():
    s = _store()
    assert len(s._claims) >= 200
    assert len(s._guidelines) >= 4


def test_claims_360_shape():
    d = _store().claims_360()
    for k in ("total_claims", "open_claims", "by_status", "by_type",
              "total_paid_benefit", "top_causes"):
        assert k in d
    assert d["total_claims"] == sum(d["by_type"].values())


def test_top_claims_sorted_and_filtered():
    s = _store()
    top = s.top_claims(limit=5, claim_type="Life")
    assert len(top) <= 5
    assert all(c["claim_type"] == "Life" for c in top)
    amounts = [c["benefit_amount"] for c in top]
    assert amounts == sorted(amounts, reverse=True)


def test_by_state_and_trends():
    s = _store()
    bs = s.claims_by_state()
    assert bs and "state" in bs[0] and bs[0]["count"] >= bs[-1]["count"]
    tr = s.monthly_trends()
    assert tr and tr[0]["month"] <= tr[-1]["month"]


def test_similarity_retrieval_signal():
    s = _store()
    res = s.find_similar_claims("long term disability mental health depression", k=5)
    assert res and "score" in res[0]
    assert res[0]["score"] >= res[-1]["score"]


def test_chat_intents():
    a = ClaimsAgent(store=_store())
    assert a.chat("show me the top life claims")["intent"] == "top_claims"
    assert a.chat("claims by state")["intent"] == "by_state"
    assert a.chat("monthly claim trends")["intent"] == "monthly_trends"
    assert a.chat("give me the claims 360 overview")["intent"] == "claims_360"


def test_next_step_recommendation():
    s = _store()
    a = ClaimsAgent(store=s)
    cid = s._claims[0]["claim_id"]
    r = a.next_step(cid)
    assert r["recommended_action"]
    assert r["priority"] in {"high", "medium", "normal"}
    assert "narrative" in r and r["meta"]["claims_backend"] == "local"
    assert "saved_decisions" in r


def test_save_claim_decision_local():
    s = _store()
    cid = s._claims[0]["claim_id"]
    result = s.save_claim_decision(
        cid,
        "Route to Special Investigations Unit",
        rationale="Occupation mismatch requires SIU review.",
        decided_by="unit-test",
    )
    assert result["saved"] is True
    assert result["backend"] == "local"
    claim = s.get_claim(cid)
    assert claim["last_decision"] == "Route to Special Investigations Unit"
    decisions = s.claim_decisions([cid])
    assert decisions and decisions[0]["decision"] == "Route to Special Investigations Unit"


def test_next_step_fraud_routing():
    """A high fraud score routes to SIU regardless of other fields."""
    s = _store()
    s._claims = [{
        "claim_id": "CLM-TEST-9", "claim_type": "Long-Term Disability", "status": "In Review",
        "state": "IA", "cause_category": "Injury", "diagnosis": "Fracture",
        "documents": ["Claim Form", "Attending Physician Statement", "Medical Records"],
        "risk_flags": ["duplicate_suspected"], "fraud_score": 0.82,
        "incurred_date": "2025-01-01", "filed_date": "2025-02-01",
        "elimination_period_days": 14, "benefit_amount": 50000,
    }]
    r = ClaimsAgent(store=s).next_step("CLM-TEST-9")
    assert "Special Investigations" in r["recommended_action"]
