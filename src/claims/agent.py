"""Claims agent — chat-with-data + AI-assisted next-step inference.

Demonstrates the hybrid-memory talk track in code:

* **short-term memory** — AgentCore holds the working context of the current
  question / claim under review (local fallback when AgentCore is off).
* **long-term interaction memory** — AgentCore stores chat and next-step
  summaries for the agent.
* **grounding store** — MongoDB Atlas holds all claims + guidelines; the agent
  retrieves *similar past claims* and *relevant adjudication guidelines* via
  Voyage embeddings + vector search.
* **reasoning** — Bedrock (Claude) turns the retrieved context into a narrative
  or a recommended next step; a deterministic, guideline-driven fallback keeps
  the demo working with no cloud access.

``chat`` answers analytics questions ("top claims", "claims by state", "monthly
trend", "claims 360") by routing to the store, and open questions by retrieval.
``next_step`` recommends the next adjudication action for a specific claim.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from src.agent.session import SessionMemory, get_session_memory
from src.memory.embeddings import active_provider

from .store import ClaimsStore, get_store


class ClaimsAgent:
    def __init__(self, store: Optional[ClaimsStore] = None,
                 session: Optional[SessionMemory] = None) -> None:
        self.store = store or get_store()
        self.session = session or get_session_memory()

    # ------------------------------------------------------------------ #
    # Chat with the claims data
    # ------------------------------------------------------------------ #
    def chat(self, question: str, limit: int = 10) -> Dict[str, Any]:
        sid = self.session.create_session()
        try:
            self.session.remember(sid, "question", question)
            intent, params = self._route(question)
            self.session.remember(sid, "intent", intent)

            if intent == "top_claims":
                data = self.store.top_claims(limit=limit, **params)
                answer = self._describe_top(data, params)
            elif intent == "by_state":
                data = self.store.claims_by_state(**params)
                answer = self._describe_by_state(data)
            elif intent == "monthly_trends":
                data = self.store.monthly_trends()
                answer = self._describe_trends(data)
            elif intent == "claims_360":
                data = self.store.claims_360()
                answer = self._describe_360(data)
            else:  # open question -> retrieval-augmented
                similar = self.store.find_similar_claims(question, k=5)
                guidelines = self.store.search_guidelines(question, k=2)
                data = {"similar_claims": similar, "guidelines": guidelines}
                answer = self._answer_open(question, similar, guidelines)

            result = {
                "question": question,
                "intent": intent,
                "answer": answer,
                "data": data,
                "meta": self._meta(),
            }
            self.session.remember_long_term(
                "claims_chat",
                {"question": question, "intent": intent, "answer": answer},
            )
            return result
        finally:
            self.session.close(sid)

    # ------------------------------------------------------------------ #
    # AI-assisted next-step inference for a single claim
    # ------------------------------------------------------------------ #
    def next_step(self, claim_id: str) -> Dict[str, Any]:
        claim = self.store.get_claim(claim_id)
        if not claim:
            return {"error": f"Claim {claim_id} not found"}

        sid = self.session.create_session()
        try:
            query = self.store._claim_text(claim)
            similar = self.store.find_similar_claims(query, k=5, exclude_id=claim_id)
            guidelines = self.store.search_guidelines(query, k=2)
            saved_decisions = self.store.claim_decisions(
                [claim_id] + [item["claim_id"] for item in similar if item.get("claim_id")],
                limit=10,
            )
            self.session.remember(sid, "claim_id", claim_id)

            action, priority, reasons = self._recommend_action(claim)
            narrative = self._llm_next_step(claim, action, similar, guidelines, saved_decisions) or \
                self._deterministic_next_step(claim, action, reasons, similar, guidelines, saved_decisions)

            result = {
                "claim_id": claim_id,
                "claim_type": claim.get("claim_type"),
                "current_status": claim.get("status"),
                "recommended_action": action,
                "priority": priority,
                "reasons": reasons,
                "narrative": narrative,
                "similar_claims": similar,
                "saved_decisions": saved_decisions,
                "guidelines_cited": [
                    {"guideline_id": g["guideline_id"], "title": g["title"]} for g in guidelines
                ],
                "meta": self._meta(),
            }
            self.session.remember_long_term(
                "claims_next_step",
                {
                    "claim_id": claim_id,
                    "recommended_action": action,
                    "priority": priority,
                    "reasons": reasons,
                },
            )
            return result
        finally:
            self.session.close(sid)

    # ------------------------------------------------------------------ #
    # Deterministic, guideline-driven recommendation
    # ------------------------------------------------------------------ #
    def _recommend_action(self, claim: Dict[str, Any]):
        flags = set(claim.get("risk_flags", []))
        ctype = claim.get("claim_type")
        cause = claim.get("cause_category")
        docs = set(claim.get("documents", []))
        fraud = claim.get("fraud_score", 0) or 0
        reasons: List[str] = []

        if fraud > 0.6 or {"duplicate_suspected", "occupation_mismatch"} & flags:
            reasons.append(f"fraud/anomaly signal (score {fraud}, flags {sorted(flags) or 'none'})")
            return "Route to Special Investigations Unit", "high", reasons

        if ctype == "Life" and "contestable_period" in flags:
            reasons.append("death within two-year contestable period")
            return "Route to contestability review", "high", reasons

        needs_aps = ctype != "Life" and "Attending Physician Statement" not in docs
        if "missing_APS" in flags or needs_aps:
            reasons.append("attending physician statement missing")
            return "Request attending physician statement (set Pending Info)", "medium", reasons

        if ctype in ("Short-Term Disability", "Long-Term Disability") and cause == "Mental Health":
            reasons.append("mental/nervous condition — 24-month limitation applies")
            return "Route to clinical review", "medium", reasons

        elim = claim.get("elimination_period_days", 0) or 0
        span = self.store  # for _days_between via module
        from .store import _days_between
        waited = _days_between(claim.get("incurred_date"), claim.get("filed_date"))
        if elim and waited is not None and waited < elim:
            reasons.append(f"elimination period not satisfied ({waited}d < {elim}d)")
            return "Hold as Pending Info until elimination period is met", "medium", reasons

        if claim.get("status") in ("In Review", "Submitted") and len(docs) >= 3:
            reasons.append("documentation appears complete; low anomaly signal")
            return "Advance to approval", "normal", reasons

        reasons.append("continue standard review")
        return "Continue standard review", "normal", reasons

    # ------------------------------------------------------------------ #
    # Intent routing for chat
    # ------------------------------------------------------------------ #
    @staticmethod
    def _route(q: str):
        ql = q.lower()
        params: Dict[str, Any] = {}
        for t, key in (("life", "Life"), ("short-term", "Short-Term Disability"),
                       ("std", "Short-Term Disability"), ("long-term", "Long-Term Disability"),
                       ("ltd", "Long-Term Disability")):
            if t in ql:
                params["claim_type"] = key
                break
        if any(w in ql for w in ("by state", "per state", "which state", "state")):
            return "by_state", {k: v for k, v in params.items() if k == "claim_type"}
        if any(w in ql for w in ("trend", "monthly", "over time", "per month", "by month")):
            return "monthly_trends", {}
        if any(w in ql for w in ("360", "overview", "summary", "dashboard", "kpi", "how many")):
            return "claims_360", {}
        if any(w in ql for w in ("top", "largest", "biggest", "highest")):
            return "top_claims", params
        return "open", {}

    # ------------------------------------------------------------------ #
    # Narrative helpers (deterministic)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _describe_top(rows, params):
        scope = params.get("claim_type", "all")
        if not rows:
            return "No claims match that filter."
        lead = rows[0]
        return (f"Top {len(rows)} {scope} claims by benefit amount. Largest is "
                f"{lead['claim_id']} ({lead['claim_type']}, {lead['state']}) at "
                f"${lead['benefit_amount']:,} — {lead['diagnosis']}.")

    @staticmethod
    def _describe_by_state(rows):
        if not rows:
            return "No claims found."
        top = rows[0]
        return (f"{len(rows)} states represented. {top['state']} leads with {top['count']} "
                f"claims (${top['total_benefit']:,} total benefit).")

    @staticmethod
    def _describe_trends(rows):
        if not rows:
            return "No trend data."
        peak = max(rows, key=lambda r: r["count"])
        return (f"{len(rows)} months of filings. Peak was {peak['month']} with "
                f"{peak['count']} claims filed.")

    @staticmethod
    def _describe_360(d):
        return (f"{d['total_claims']} claims total — {d['open_claims']} open "
                f"({d['open_rate_pct']}%), {d['flagged_claims']} flagged. "
                f"${d['total_paid_benefit']:,} paid of ${d['total_incurred_benefit']:,} incurred. "
                f"Avg {d['avg_days_to_decision']} days to decision.")

    @staticmethod
    def _answer_open(question, similar, guidelines):
        if not similar:
            return "No similar claims found in memory for that question."
        ex = similar[0]
        g = guidelines[0]["title"] if guidelines else "n/a"
        return (f"Retrieved {len(similar)} similar claims (closest: {ex['claim_id']}, "
                f"{ex['claim_type']} — {ex['diagnosis']}). Relevant guideline: {g}.")

    def _deterministic_next_step(self, claim, action, reasons, similar, guidelines, saved_decisions=None):
        cited = ", ".join(g["guideline_id"] for g in guidelines) or "none"
        neighbours = ", ".join(s["claim_id"] for s in similar[:2]) or "none on file"
        saved_decisions = saved_decisions or []
        prior = ", ".join(
            f"{d.get('claim_id')}: {d.get('decision')}" for d in saved_decisions[:3]
        ) or "none on file"
        return (
            f"### Recommended next step\n**{action}**\n\n"
            f"### Why\n- " + "\n- ".join(reasons) + "\n\n"
            f"### Grounding\n- Guidelines: {cited}\n- Comparable claims: {neighbours}\n\n"
            f"### Prior saved decisions\n- {prior}\n\n"
            f"### Context\n{claim.get('claim_type')} claim for {claim.get('diagnosis')} "
            f"({claim.get('cause_category')}) in {claim.get('state')}, currently "
            f"{claim.get('status')}."
        )

    @staticmethod
    def _reasoning_enabled():
        """Only attempt Bedrock when creds are present — keeps offline demo fast/quiet."""
        if os.getenv("CLAIMS_DISABLE_BEDROCK_REASONING", "").strip().lower() in {"1", "true", "yes"}:
            return False
        return bool(os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_PROFILE")
                    or os.getenv("BEDROCK_API_KEY"))

    @staticmethod
    def _llm_next_step(claim, action, similar, guidelines, saved_decisions=None):
        if not ClaimsAgent._reasoning_enabled():
            return None
        try:
            from src.llm.service import summarize_claim_context as _llm
        except Exception:
            return None
        sim = "\n".join(f"- {s['claim_id']}: {s['claim_type']} {s['diagnosis']} ({s['status']})"
                        for s in similar[:3]) or "- none"
        gl = "\n".join(f"- {g['guideline_id']}: {g['text'][:160]}" for g in guidelines[:2]) or "- none"
        saved = "\n".join(
            f"- {d.get('claim_id')}: {d.get('decision')} ({d.get('created_at')})"
            for d in (saved_decisions or [])[:5]
        ) or "- none"
        prompt = f"""
Claim under review:
- ID: {claim.get('claim_id')} ({claim.get('claim_type')})
- Condition: {claim.get('diagnosis')} ({claim.get('cause_category')})
- Status: {claim.get('status')}, state {claim.get('state')}
- Documents: {claim.get('documents')}
- Risk flags: {claim.get('risk_flags')}, fraud score {claim.get('fraud_score')}

Suggested action (rule engine): {action}

Similar past claims retrieved from MongoDB Atlas grounding memory:
{sim}

Relevant adjudication guidelines:
{gl}

Previously saved decisions from MongoDB Atlas for this claim or similar claims:
{saved}

Write a short markdown recommendation with headings Recommended next step, Why,
Grounding, and Prior saved decisions. Reference the guidelines, comparable claims,
and any prior saved decisions when relevant. Do not ask questions.
"""
        try:
            return _llm(prompt)
        except Exception:  # pragma: no cover
            return None

    def _meta(self):
        return {
            "embedding_provider": active_provider(),
            "claims_backend": self.store.backend,
            "session_backend": self.session.backend,
            "short_term_memory": self.session.short_term_backend,
            "long_term_memory": self.session.long_term_backend,
        }


_DEFAULT: Optional[ClaimsAgent] = None


def get_agent() -> ClaimsAgent:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = ClaimsAgent()
    return _DEFAULT
