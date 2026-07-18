"""MongoDB MCP server for the claims demo — the backend Amazon Quick connects to.

Exposes the claims capabilities as MCP tools so Amazon Quick can query MongoDB
Atlas in natural language during the session:

    mongodb_api_contract()
    top_claims(limit, claim_type, status, state)
    claims_by_state(claim_type)
    monthly_trends()
    claims_360()
    find_similar_claims(query, k)         # vector / hybrid search
    search_guidelines(query, k)
    get_claim(claim_id)
    recommend_next_step(claim_id)         # AI-assisted next step
    save_claim_decision(claim_id, decision, rationale)
    recommend_and_save_decision(claim_id)

Run (stdio transport):
    pip install mcp
    python scripts/mcp_server.py

Configure Amazon Quick with this MCP server. Requires MONGODB_URI for the live
Atlas path; falls back to the local synthetic data otherwise.
"""
from __future__ import annotations
import os, sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_project_env  # noqa: E402
from src.claims.store import get_store          # noqa: E402
from src.claims.agent import get_agent          # noqa: E402

load_project_env()

try:
    from mcp.server.fastmcp import FastMCP
except Exception:
    print("The 'mcp' package is required: pip install mcp", file=sys.stderr)
    raise SystemExit(1)

mcp = FastMCP(
    "principal-claims",
    host=os.getenv("MCP_HOST", "0.0.0.0"),
    port=int(os.getenv("PORT") or os.getenv("MCP_PORT") or "8000"),
)

CLAIM_TYPES = {"Life", "Short-Term Disability", "Long-Term Disability"}
CLAIM_STATUSES = {"Submitted", "In Review", "Pending Info", "Approved", "Paid", "Denied", "Closed"}
TOP_CLAIMS_SORT_FIELDS = {"benefit_amount", "filed_date", "fraud_score"}


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _required_text(name: str, value: str | None) -> str:
    cleaned = _optional_text(value)
    if not cleaned:
        raise ValueError(f"{name} is required")
    return cleaned


def _bounded_int(name: str, value: int | None, default: int, minimum: int, maximum: int) -> int:
    if value is None:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if parsed < minimum or parsed > maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return parsed


def _validate_choice(name: str, value: str | None, allowed: set[str]) -> str | None:
    cleaned = _optional_text(value)
    if cleaned and cleaned not in allowed:
        choices = ", ".join(sorted(allowed))
        raise ValueError(f"{name} must be one of: {choices}")
    return cleaned


def _service_backend() -> str:
    try:
        return get_store().backend
    except Exception:
        return "unavailable"


def _tool_contract(
    name: str,
    description: str,
    required: dict[str, str] | None = None,
    optional: dict[str, str] | None = None,
    returns: str = "JSON object or list",
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "required_parameters": required or {},
        "optional_parameters": optional or {},
        "returns": returns,
    }


@mcp.tool()
def mongodb_api_contract() -> dict:
    """Return the MongoDB MCP service contract, parameters, collections, and env vars."""
    return {
        "service": "principal-claims-mongodb",
        "transport": "MCP stdio locally; AgentCore-hosted MCP service in AWS",
        "backend": _service_backend(),
        "database": {
            "provider": "MongoDB Atlas",
            "database_env": "MONGODB_DB",
            "default_database": "bfsi-genai",
            "collections": {
                "claims": "Synthetic life, STD, and LTD claim records with Voyage embeddings.",
                "claims_guidelines": "Adjudication guidelines used for RAG and next-step grounding.",
                "claim_decisions": "Saved adjuster/assistant decisions for audit history and future recommendations.",
            },
            "vector_index": {
                "collection": "claims",
                "name_env": "CLAIMS_VECTOR_INDEX",
                "default_name": "claims_vector_index",
                "path": "embedding",
                "dimensions_env": "EMBED_DIM",
                "default_dimensions": 1024,
                "similarity": "cosine",
            },
        },
        "required_environment": {
            "MONGODB_URI": "Atlas connection string used by the AgentCore-hosted MCP service.",
            "VOYAGE_API_KEY": "Required for Voyage embeddings used by vector/hybrid search.",
            "AWS_REGION": "AWS region for Bedrock/AgentCore runtime, default us-east-1.",
        },
        "optional_environment": {
            "MONGODB_DB": "MongoDB database name, default bfsi-genai.",
            "CLAIMS_VECTOR_INDEX": "Atlas Vector Search index name, default claims_vector_index.",
            "EMBED_PROVIDER": "auto | voyage | bedrock | local, default auto.",
            "VOYAGE_MODEL": "Voyage embedding model, default voyage-3.",
            "EMBED_DIM": "Embedding dimensions, default 1024.",
            "BEDROCK_MODEL_ID": "Reasoning model for AI-assisted next steps.",
            "AGENTCORE_RUNTIME_ARN": "AgentCore runtime ARN hosting this MCP service.",
            "AGENTCORE_GATEWAY_ID": "Optional AgentCore gateway identifier.",
            "AGENTCORE_SHORT_TERM_MEMORY_ID": "AgentCore short-term session memory ID.",
            "AGENTCORE_LONG_TERM_MEMORY_ID": "AgentCore long-term interaction memory ID.",
            "ATLAS_PUBLIC_KEY": "MongoDB Atlas Admin API public key, only needed for Atlas API automation.",
            "ATLAS_PRIVATE_KEY": "MongoDB Atlas Admin API private key, only needed for Atlas API automation.",
            "ATLAS_CLIENT_ID": "Optional alias for ATLAS_PUBLIC_KEY if a client expects OAuth-style names.",
            "ATLAS_CLIENT_SECRET": "Optional alias for ATLAS_PRIVATE_KEY if a client expects OAuth-style names.",
        },
        "allowed_values": {
            "claim_type": sorted(CLAIM_TYPES),
            "status": sorted(CLAIM_STATUSES),
            "sort_by": sorted(TOP_CLAIMS_SORT_FIELDS),
            "state": "Two-letter US state code, e.g. CA, NY, TX.",
        },
        "tools": [
            _tool_contract(
                "top_claims",
                "Return highest-value claims with optional filters.",
                optional={
                    "limit": "Integer 1-50, default 10.",
                    "claim_type": "Life | Short-Term Disability | Long-Term Disability.",
                    "status": "Submitted | In Review | Pending Info | Approved | Paid | Denied | Closed.",
                    "state": "Two-letter US state code.",
                    "sort_by": "benefit_amount | filed_date | fraud_score, default benefit_amount.",
                },
                returns="List of claim summaries.",
            ),
            _tool_contract(
                "claims_by_state",
                "Aggregate claim count and benefit total by state.",
                optional={"claim_type": "Life | Short-Term Disability | Long-Term Disability."},
                returns="List of {state, count, total_benefit}.",
            ),
            _tool_contract("monthly_trends", "Aggregate monthly filed claim counts and benefits.", returns="List of monthly trend rows."),
            _tool_contract("claims_360", "Return portfolio KPIs, status mix, type mix, and top causes.", returns="Claims 360 KPI object."),
            _tool_contract(
                "find_similar_claims",
                "Run Voyage embedding + Atlas Vector Search over claims.",
                required={"query": "Free-text description of the claim scenario."},
                optional={"k": "Integer 1-20, default 5."},
                returns="List of similar claim summaries with score when Atlas returns it.",
            ),
            _tool_contract(
                "search_guidelines",
                "Retrieve relevant adjudication guidelines for a question or claim scenario.",
                required={"query": "Free-text question or claim scenario."},
                optional={"k": "Integer 1-10, default 2."},
                returns="List of guideline snippets with similarity score.",
            ),
            _tool_contract(
                "get_claim",
                "Fetch a single claim by claim ID.",
                required={"claim_id": "Claim identifier, e.g. CLM-202410-0317."},
                returns="Full claim document without embedding.",
            ),
            _tool_contract(
                "recommend_next_step",
                "Generate a guideline-grounded adjudication recommendation for one claim. Use recommend_and_save_decision or save_claim_decision when the user asks to save the decision.",
                required={"claim_id": "Claim identifier, e.g. CLM-202410-0317."},
                returns="Recommendation object with action, confidence, reasons, guidelines, and memory metadata.",
            ),
            _tool_contract(
                "save_claim_decision",
                "Write an adjuster/assistant decision back to MongoDB Atlas for audit history and future recommendations.",
                required={
                    "claim_id": "Claim identifier, e.g. CLM-202410-0317.",
                    "decision": "Decision/action to persist, e.g. Route to Special Investigations Unit.",
                },
                optional={
                    "rationale": "Why the decision was made.",
                    "decided_by": "Actor saving the decision, default Amazon Quick.",
                    "source": "System or channel saving the decision, default mcp.",
                },
                returns="Save result with decision_id and MongoDB collection name.",
            ),
            _tool_contract(
                "recommend_and_save_decision",
                "Generate the next-step recommendation and save that decision to MongoDB Atlas in one operation.",
                required={"claim_id": "Claim identifier, e.g. CLM-202410-0317."},
                optional={
                    "decided_by": "Actor saving the decision, default Amazon Quick.",
                    "source": "System or channel saving the decision, default mcp.",
                },
                returns="Recommendation plus save result.",
            ),
        ],
    }


@mcp.tool()
def top_claims(
    limit: int = 10,
    claim_type: str = "",
    status: str = "",
    state: str = "",
    sort_by: str = "benefit_amount",
) -> list:
    """Highest-priority claims. Optional filters: claim_type, status, state, sort_by."""
    clean_limit = _bounded_int("limit", limit, 10, 1, 50)
    clean_claim_type = _validate_choice("claim_type", claim_type, CLAIM_TYPES)
    clean_status = _validate_choice("status", status, CLAIM_STATUSES)
    clean_state = _optional_text(state)
    clean_sort = _validate_choice("sort_by", sort_by, TOP_CLAIMS_SORT_FIELDS) or "benefit_amount"
    return get_store().top_claims(clean_limit, clean_sort, clean_claim_type, clean_status, clean_state)


@mcp.tool()
def claims_by_state(claim_type: str = "") -> list:
    """Claim counts and total benefit grouped by US state. Optional filter: claim_type."""
    clean_claim_type = _validate_choice("claim_type", claim_type, CLAIM_TYPES)
    return get_store().claims_by_state(clean_claim_type)


@mcp.tool()
def monthly_trends() -> list:
    """Claims filed per month with total benefit."""
    return get_store().monthly_trends()


@mcp.tool()
def claims_360() -> dict:
    """Portfolio KPIs: totals, open rate, flagged, paid vs incurred, top causes."""
    return get_store().claims_360()


@mcp.tool()
def find_similar_claims(query: str, k: int = 5) -> list:
    """Vector/hybrid search for claims similar to a required free-text query."""
    clean_query = _required_text("query", query)
    clean_k = _bounded_int("k", k, 5, 1, 20)
    return get_store().find_similar_claims(clean_query, clean_k)


@mcp.tool()
def search_guidelines(query: str, k: int = 2) -> list:
    """Retrieve relevant claims-adjudication guidelines for a required query."""
    clean_query = _required_text("query", query)
    clean_k = _bounded_int("k", k, 2, 1, 10)
    return get_store().search_guidelines(clean_query, clean_k)


@mcp.tool()
def get_claim(claim_id: str) -> dict:
    """Fetch a single claim by claim_id (e.g. CLM-202502-0001)."""
    clean_claim_id = _required_text("claim_id", claim_id)
    return get_store().get_claim(clean_claim_id) or {"error": f"{clean_claim_id} not found"}


@mcp.tool()
def recommend_next_step(claim_id: str) -> dict:
    """AI-assisted next adjudication step for a claim, grounded in guidelines."""
    clean_claim_id = _required_text("claim_id", claim_id)
    return get_agent().next_step(clean_claim_id)


@mcp.tool()
def save_claim_decision(
    claim_id: str,
    decision: str,
    rationale: str = "",
    decided_by: str = "Amazon Quick",
    source: str = "mcp",
) -> dict:
    """Save a claim decision/rationale back to MongoDB Atlas for future recommendations."""
    clean_claim_id = _required_text("claim_id", claim_id)
    clean_decision = _required_text("decision", decision)
    return get_store().save_claim_decision(
        clean_claim_id,
        clean_decision,
        rationale=_optional_text(rationale) or "",
        decided_by=_optional_text(decided_by) or "Amazon Quick",
        source=_optional_text(source) or "mcp",
    )


@mcp.tool()
def recommend_and_save_decision(
    claim_id: str,
    decided_by: str = "Amazon Quick",
    source: str = "mcp",
) -> dict:
    """Recommend the next step and save the recommended decision to MongoDB Atlas."""
    clean_claim_id = _required_text("claim_id", claim_id)
    recommendation = get_agent().next_step(clean_claim_id)
    if recommendation.get("error"):
        return recommendation
    save_result = get_store().save_claim_decision(
        clean_claim_id,
        recommendation["recommended_action"],
        rationale=recommendation.get("narrative", ""),
        decided_by=_optional_text(decided_by) or "Amazon Quick",
        source=_optional_text(source) or "mcp",
        recommendation=recommendation,
    )
    return {
        "claim_id": clean_claim_id,
        "recommended_action": recommendation.get("recommended_action"),
        "priority": recommendation.get("priority"),
        "reasons": recommendation.get("reasons", []),
        "narrative": recommendation.get("narrative", ""),
        "guidelines_cited": recommendation.get("guidelines_cited", []),
        "save_result": save_result,
        "meta": recommendation.get("meta", {}),
    }


if __name__ == "__main__":
    mcp.run()
