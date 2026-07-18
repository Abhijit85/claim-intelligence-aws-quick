"""FastAPI backend for the Principal life & disability **claims** demo.

Exposes the four demo capabilities (top claims, claims by state, monthly trends,
claims-360), chat-with-data, and AI-assisted next-step inference. In the live
architecture, Amazon Quick calls the MCP backend hosted in Bedrock AgentCore;
this API exposes the same logic over HTTP for the dashboard and quick checks.
"""
import os
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_project_env  # noqa: E402
from src.claims.agent import get_agent  # noqa: E402
from src.claims.store import get_store  # noqa: E402

load_project_env()

app = FastAPI(title="Principal Claims Intelligence API", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "Claims Intelligence API is live.", "version": "1.0.0"}


@app.get("/health")
def health():
    store = get_store()
    agent = get_agent()
    return {"status": "ok", "claims_backend": store.backend,
            "session_backend": agent.session.backend,
            "short_term_memory": agent.session.short_term_backend,
            "long_term_memory": agent.session.long_term_backend,
            "total_claims": store.claims_360()["total_claims"]}


# --- Demo capability endpoints ------------------------------------------- #
@app.get("/claims/top")
def top_claims(limit: int = 10, sort_by: str = "benefit_amount",
               claim_type: str = None, status: str = None, state: str = None):
    return {"results": get_store().top_claims(limit, sort_by, claim_type, status, state)}


@app.get("/claims/by_state")
def by_state(claim_type: str = None):
    return {"results": get_store().claims_by_state(claim_type)}


@app.get("/claims/trends")
def trends():
    return {"results": get_store().monthly_trends()}


@app.get("/claims/360")
def claims_360():
    return get_store().claims_360()


@app.get("/claims/similar")
def similar(q: str, k: int = 5):
    return {"results": get_store().find_similar_claims(q, k)}


@app.get("/claims/{claim_id}")
def get_claim(claim_id: str):
    claim = get_store().get_claim(claim_id)
    return claim or {"error": f"Claim {claim_id} not found"}


@app.get("/claims/{claim_id}/next_step")
def next_step(claim_id: str):
    return get_agent().next_step(claim_id)


# --- Chat with data ------------------------------------------------------- #
class ChatQuery(BaseModel):
    question: str
    limit: int = 10


@app.post("/chat")
def chat(payload: ChatQuery):
    return get_agent().chat(payload.question, payload.limit)
