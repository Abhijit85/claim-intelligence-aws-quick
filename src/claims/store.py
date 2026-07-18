"""Claims data store + analytics for the Principal demo.

Backs the four demo capabilities — top claims, claims by state, monthly trends,
claims-360 — plus vector/hybrid retrieval of similar claims and adjudication
guidelines. Runs against **MongoDB Atlas** (real aggregations + ``$vectorSearch``)
when configured, and falls back to pure-Python over the local synthetic dataset
so the dry run and tests work with no cloud at all.

Collections:  ``claims``  ·  ``claims_guidelines``
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.memory.embeddings import cosine_similarity, embed_text

try:
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError
except Exception:  # pragma: no cover
    MongoClient = None  # type: ignore
    PyMongoError = Exception  # type: ignore

_ROOT = Path(__file__).resolve().parent.parent.parent
_CLAIMS_PATH = _ROOT / "data" / "claims" / "claims.json"
_GUIDELINES_PATH = _ROOT / "data" / "claims_guidelines.json"


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _days_between(a: Optional[str], b: Optional[str]) -> Optional[int]:
    if not a or not b:
        return None
    try:
        return (date.fromisoformat(b) - date.fromisoformat(a)).days
    except Exception:
        return None


class ClaimsStore:
    OPEN_STATUSES = {"Submitted", "In Review", "Pending Info"}

    def __init__(self, uri: Optional[str] = None, db_name: Optional[str] = None,
                 load_local: bool = True) -> None:
        self.uri = uri if uri is not None else _env("MONGODB_URI")
        self.db_name = db_name or _env("MONGODB_DB", "bfsi-genai")
        self.db = None
        self.client = None
        self._claims: List[Dict[str, Any]] = []
        self._guidelines: List[Dict[str, Any]] = []

        if load_local and _CLAIMS_PATH.exists():
            self._claims = json.loads(_CLAIMS_PATH.read_text())
        if load_local and _GUIDELINES_PATH.exists():
            self._guidelines = json.loads(_GUIDELINES_PATH.read_text())

        if self.uri and MongoClient is not None:
            try:
                self.client = MongoClient(self.uri, serverSelectionTimeoutMS=4000)
                self.db = self.client[self.db_name]
                # If Atlas already has claims, prefer them as the live source.
                if self.db["claims"].estimated_document_count() == 0 and self._claims:
                    pass  # not loaded yet; call load_to_atlas()
            except Exception as exc:  # pragma: no cover - network dependent
                print(f"[claims] MongoDB connection failed ({exc}); using local data", file=sys.stderr)
                self.db = None

    @property
    def backend(self) -> str:
        if self.db is not None:
            try:
                if self.db["claims"].estimated_document_count() > 0:
                    return "mongodb"
            except Exception:  # pragma: no cover
                pass
        return "local"

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_to_atlas(self, with_embeddings: bool = True) -> int:
        """Push the synthetic claims + guidelines into Atlas (idempotent-ish)."""
        if self.db is None:
            raise RuntimeError("No MongoDB connection; set MONGODB_URI")
        claims_col = self.db["claims"]
        claims_col.delete_many({})
        docs = []
        for c in self._claims:
            doc = dict(c)
            if with_embeddings:
                doc["embedding"] = embed_text(self._claim_text(doc))
            docs.append(doc)
        if docs:
            claims_col.insert_many(docs)
        gl = self.db["claims_guidelines"]
        gl.delete_many({})
        for g in self._guidelines:
            gg = dict(g)
            gg["embedding"] = embed_text(gg.get("text", ""))
            gl.insert_one(gg)
        return len(docs)

    def _live_claims(self) -> List[Dict[str, Any]]:
        """Return claims from Atlas if populated, else the local list."""
        if self.db is not None:
            try:
                if self.db["claims"].estimated_document_count() > 0:
                    return list(self.db["claims"].find({}, {"embedding": 0}))
            except PyMongoError:  # pragma: no cover
                pass
        return self._claims

    # ------------------------------------------------------------------ #
    # Demo capability 1 — top claims
    # ------------------------------------------------------------------ #
    def top_claims(self, limit: int = 10, sort_by: str = "benefit_amount",
                   claim_type: Optional[str] = None, status: Optional[str] = None,
                   state: Optional[str] = None) -> List[Dict[str, Any]]:
        rows = self._filter(self._live_claims(), claim_type, status, state)
        rows = sorted(rows, key=lambda c: c.get(sort_by, 0) or 0, reverse=True)[:limit]
        return [self._summary(c) for c in rows]

    # ------------------------------------------------------------------ #
    # Demo capability 2 — claims by state
    # ------------------------------------------------------------------ #
    def claims_by_state(self, claim_type: Optional[str] = None) -> List[Dict[str, Any]]:
        rows = self._filter(self._live_claims(), claim_type, None, None)
        agg: Dict[str, Dict[str, float]] = defaultdict(lambda: {"count": 0, "total_benefit": 0})
        for c in rows:
            s = agg[c.get("state", "??")]
            s["count"] += 1
            s["total_benefit"] += c.get("benefit_amount", 0) or 0
        out = [{"state": k, "count": int(v["count"]), "total_benefit": int(v["total_benefit"])}
               for k, v in agg.items()]
        return sorted(out, key=lambda x: x["count"], reverse=True)

    # ------------------------------------------------------------------ #
    # Demo capability 3 — monthly trends
    # ------------------------------------------------------------------ #
    def monthly_trends(self) -> List[Dict[str, Any]]:
        rows = self._live_claims()
        agg: Dict[str, Dict[str, float]] = defaultdict(lambda: {"count": 0, "total_benefit": 0})
        for c in rows:
            m = c.get("filed_month") or (c.get("filed_date", "")[:7])
            a = agg[m]
            a["count"] += 1
            a["total_benefit"] += c.get("benefit_amount", 0) or 0
        out = [{"month": k, "count": int(v["count"]), "total_benefit": int(v["total_benefit"])}
               for k, v in agg.items() if k]
        return sorted(out, key=lambda x: x["month"])

    # ------------------------------------------------------------------ #
    # Demo capability 4 — claims 360
    # ------------------------------------------------------------------ #
    def claims_360(self) -> Dict[str, Any]:
        rows = self._live_claims()
        total = len(rows)
        by_status = Counter(c.get("status") for c in rows)
        by_type = Counter(c.get("claim_type") for c in rows)
        by_cause = Counter(c.get("cause_category") for c in rows)
        incurred = sum(c.get("benefit_amount", 0) or 0 for c in rows)
        paid = sum(c.get("benefit_amount", 0) or 0 for c in rows if c.get("status") == "Paid")
        open_ct = sum(1 for c in rows if c.get("status") in self.OPEN_STATUSES)
        flagged = sum(1 for c in rows if c.get("risk_flags"))
        decided_days = [d for d in (_days_between(c.get("filed_date"), c.get("decision_date"))
                                    for c in rows) if d is not None]
        avg_days = round(sum(decided_days) / len(decided_days), 1) if decided_days else None
        return {
            "total_claims": total,
            "open_claims": open_ct,
            "open_rate_pct": round(100 * open_ct / total, 1) if total else 0,
            "flagged_claims": flagged,
            "total_incurred_benefit": incurred,
            "total_paid_benefit": paid,
            "avg_days_to_decision": avg_days,
            "by_status": dict(by_status),
            "by_type": dict(by_type),
            "top_causes": by_cause.most_common(6),
        }

    # ------------------------------------------------------------------ #
    # Retrieval — vector / hybrid search over claims + guidelines
    # ------------------------------------------------------------------ #
    def find_similar_claims(self, query: str, k: int = 5,
                            exclude_id: Optional[str] = None) -> List[Dict[str, Any]]:
        qvec = embed_text(query)
        if self.db is not None:
            try:
                pipeline = [
                    {"$vectorSearch": {
                        "index": _env("CLAIMS_VECTOR_INDEX", "claims_vector_index"),
                        "path": "embedding", "queryVector": qvec,
                        "numCandidates": max(100, k * 20), "limit": k + 1}},
                    {"$addFields": {"score": {"$meta": "vectorSearchScore"}}},
                    {"$project": {"embedding": 0}},
                ]
                res = list(self.db["claims"].aggregate(pipeline))
                if res:
                    res = [r for r in res if r.get("claim_id") != exclude_id][:k]
                    return [self._summary(r, keep_score=True) for r in res]
            except PyMongoError as exc:  # pragma: no cover
                print(f"[claims] $vectorSearch unavailable ({exc}); cosine fallback", file=sys.stderr)
        return self._cosine_rank(self._live_claims(), qvec, k, exclude_id)

    def search_guidelines(self, query: str, k: int = 2) -> List[Dict[str, Any]]:
        qvec = embed_text(query)
        pool = self._guidelines
        if self.db is not None:
            try:
                docs = list(self.db["claims_guidelines"].find({"embedding": {"$exists": True}}))
                if docs:
                    pool = docs
            except PyMongoError:  # pragma: no cover
                pass
        scored = []
        for g in pool:
            emb = g.get("embedding") or embed_text(g.get("text", ""))
            scored.append((cosine_similarity(qvec, emb), g))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"guideline_id": g.get("guideline_id"), "title": g.get("title"),
                 "text": g.get("text"), "score": round(s, 4)} for s, g in scored[:k]]

    def get_claim(self, claim_id: str) -> Optional[Dict[str, Any]]:
        if self.db is not None:
            try:
                doc = self.db["claims"].find_one({"claim_id": claim_id}, {"embedding": 0})
                if doc:
                    doc["_id"] = str(doc.get("_id", ""))
                    return doc
            except PyMongoError:  # pragma: no cover
                pass
        for c in self._claims:
            if c.get("claim_id") == claim_id:
                return c
        return None

    def save_claim_decision(
        self,
        claim_id: str,
        decision: str,
        rationale: str = "",
        decided_by: str = "Amazon Quick",
        source: str = "mcp",
        recommendation: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Persist an adjuster/assistant decision for future recommendations."""
        claim = self.get_claim(claim_id)
        if not claim:
            return {"saved": False, "error": f"Claim {claim_id} not found"}

        now = datetime.now(timezone.utc).isoformat()
        clean_decision = (decision or "").strip()
        clean_rationale = (rationale or "").strip()
        clean_decided_by = (decided_by or "Amazon Quick").strip()
        clean_source = (source or "mcp").strip()
        rec = recommendation or {}
        similar_claim_ids = [
            item.get("claim_id") for item in rec.get("similar_claims", []) if item.get("claim_id")
        ][:10]
        guideline_ids = [
            item.get("guideline_id") for item in rec.get("guidelines_cited", []) if item.get("guideline_id")
        ][:10]
        entry = {
            "claim_id": claim_id,
            "decision": clean_decision,
            "rationale": clean_rationale,
            "decided_by": clean_decided_by,
            "source": clean_source,
            "created_at": now,
            "recommendation": {
                "recommended_action": rec.get("recommended_action"),
                "priority": rec.get("priority"),
                "reasons": rec.get("reasons", []),
                "similar_claim_ids": similar_claim_ids,
                "guideline_ids": guideline_ids,
            },
        }

        if self.db is not None:
            try:
                inserted = self.db["claim_decisions"].insert_one(entry)
                compact_entry = {
                    "decision_id": str(inserted.inserted_id),
                    "decision": clean_decision,
                    "rationale": clean_rationale,
                    "decided_by": clean_decided_by,
                    "source": clean_source,
                    "created_at": now,
                }
                self.db["claims"].update_one(
                    {"claim_id": claim_id},
                    {
                        "$set": {
                            "last_decision": clean_decision,
                            "last_decision_at": now,
                            "last_decision_by": clean_decided_by,
                        },
                        "$push": {"decision_history": compact_entry},
                    },
                )
                return {
                    "saved": True,
                    "backend": "mongodb",
                    "collection": "claim_decisions",
                    "decision_id": str(inserted.inserted_id),
                    "claim_id": claim_id,
                    "decision": clean_decision,
                    "created_at": now,
                }
            except PyMongoError as exc:  # pragma: no cover
                return {"saved": False, "backend": "mongodb", "error": str(exc)}

        entry["decision_id"] = f"local-{claim_id}-{len(claim.get('decision_history', [])) + 1}"
        for local_claim in self._claims:
            if local_claim.get("claim_id") == claim_id:
                local_claim.setdefault("decision_history", []).append(entry)
                local_claim["last_decision"] = clean_decision
                local_claim["last_decision_at"] = now
                local_claim["last_decision_by"] = clean_decided_by
                break
        return {
            "saved": True,
            "backend": "local",
            "collection": "claim_decisions",
            "decision_id": entry["decision_id"],
            "claim_id": claim_id,
            "decision": clean_decision,
            "created_at": now,
        }

    def claim_decisions(self, claim_ids: List[str], limit: int = 20) -> List[Dict[str, Any]]:
        """Return saved decisions for the supplied claim IDs, newest first."""
        ids = [cid for cid in claim_ids if cid]
        if not ids:
            return []
        if self.db is not None:
            try:
                docs = list(
                    self.db["claim_decisions"]
                    .find({"claim_id": {"$in": ids}}, {"_id": 0})
                    .sort("created_at", -1)
                    .limit(limit)
                )
                return docs
            except PyMongoError:  # pragma: no cover
                pass

        out: List[Dict[str, Any]] = []
        for claim in self._claims:
            if claim.get("claim_id") in ids:
                out.extend(claim.get("decision_history", []))
        out.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return out[:limit]

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _filter(rows, claim_type, status, state):
        out = rows
        if claim_type:
            out = [c for c in out if c.get("claim_type") == claim_type]
        if status:
            out = [c for c in out if c.get("status") == status]
        if state:
            out = [c for c in out if c.get("state") == state]
        return out

    def _cosine_rank(self, rows, qvec, k, exclude_id):
        scored = []
        for c in rows:
            emb = c.get("embedding")
            if not emb:
                emb = embed_text(self._claim_text(c))
                c["embedding"] = emb  # cache for subsequent queries this process
            score = cosine_similarity(qvec, emb)
            if c.get("claim_id") == exclude_id:
                continue
            item = self._summary(c)
            item["score"] = round(score, 4)
            scored.append(item)
        scored.sort(key=lambda x: x.get("score", 0), reverse=True)
        return scored[:k]

    @staticmethod
    def _summary(c: Dict[str, Any], keep_score: bool = False) -> Dict[str, Any]:
        out = {
            "claim_id": c.get("claim_id"),
            "claim_type": c.get("claim_type"),
            "status": c.get("status"),
            "state": c.get("state"),
            "cause_category": c.get("cause_category"),
            "diagnosis": c.get("diagnosis"),
            "benefit_amount": c.get("benefit_amount"),
            "filed_date": c.get("filed_date"),
            "risk_flags": c.get("risk_flags", []),
            "fraud_score": c.get("fraud_score"),
            "last_decision": c.get("last_decision"),
        }
        if keep_score and "score" in c:
            out["score"] = round(c["score"], 4)
        return out

    @staticmethod
    def _claim_text(c: Dict[str, Any]) -> str:
        return (f"{c.get('claim_type','')} claim in {c.get('state','')}. "
                f"Cause {c.get('cause_category','')}, diagnosis {c.get('diagnosis','')}. "
                f"Status {c.get('status','')}. Occupation {c.get('occupation_class','')}. "
                f"{c.get('notes','')}")


_DEFAULT: Optional[ClaimsStore] = None


def get_store() -> ClaimsStore:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = ClaimsStore()
    return _DEFAULT
