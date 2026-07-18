# Claim Intelligence using AWS Quick

Chat with life & disability **insurance claims** data through **Amazon Quick**,
backed by **MongoDB Atlas**, AWS Bedrock AgentCore, and MCP.

> **Architecture (talk track):** Amazon Quick → **Bedrock AgentCore** hosting the
> Claims MCP service (`scripts/mcp_server.py`) → **MongoDB Atlas**. AgentCore
> provides short-term session memory and longer-term agent interaction memory.
> MongoDB Atlas remains the claims/guidelines/vector-search backend. **Voyage AI**
> embeddings power vector / hybrid search.

## What it does — the four demo capabilities

| Capability | Endpoint / MCP tool |
|---|---|
| **Top claims** (by benefit, filterable) | `GET /claims/top` · `top_claims` |
| **Claims by state** | `GET /claims/by_state` · `claims_by_state` |
| **Monthly trends** | `GET /claims/trends` · `monthly_trends` |
| **Claims 360** (portfolio KPIs) | `GET /claims/360` · `claims_360` |
| Chat with data (natural language) | `POST /chat` |
| Similar claims (vector/hybrid) | `GET /claims/similar` · `find_similar_claims` |
| **AI-assisted next step** | `GET /claims/{id}/next_step` · `recommend_next_step` |
| **Decision write-back** | `save_claim_decision` · `recommend_and_save_decision` |

Plus a self-contained **Claims 360 dashboard** (`dashboard/claims_360.html`).

## Runs anywhere — graceful fallbacks

Every cloud dependency degrades so you can **rehearse and demo with no
credentials**, then flip to the real stack for the live session:

| Layer | Primary (live) | Fallback (offline) |
|---|---|---|
| Data | MongoDB Atlas | local `data/claims/claims.json` |
| Search | Atlas `$vectorSearch` | in-Python cosine over local data |
| Embeddings | Voyage AI | → Bedrock → offline hashed local |
| Agent runtime + memory | AWS Bedrock AgentCore Runtime + Memory | local in-process memory |
| Reasoning | Bedrock Claude | deterministic, guideline-driven |

`GET /health` reports which backend is live (`"claims_backend": "mongodb"` vs `"local"`).

## Project layout

```
scripts/generate_claims_data.py   synthetic life/disability claims (seeded)
scripts/seed_claims.py            load claims + guidelines into Atlas (w/ embeddings)
scripts/create_indexes.py         create the Atlas vector-search index
scripts/mcp_server.py             MongoDB-backed MCP server hosted in AgentCore
scripts/build_dashboard.py        render dashboard/claims_360.html from current data
src/claims/store.py               analytics + vector/hybrid retrieval
src/claims/agent.py               chat-with-data + AI next-step (hybrid memory)
src/memory/embeddings.py          Voyage → Bedrock → local embeddings
src/agent/session.py              AgentCore short-term + long-term memory facade
backend/main.py                   FastAPI over the same logic
data/claims/claims.json           800 synthetic claims (24 months)
data/claims_guidelines.json       adjudication guidelines for RAG
dashboard/claims_360.html         self-contained dashboard
DEMO_RUNBOOK.md                   step-by-step demo script + fallbacks
RUN_OF_SHOW.md                    90-minute session plan + dry-run checklist
AGENTCORE_DEPLOYMENT.md           AgentCore runtime/memory deployment notes
MONGODB_MCP_API.md                MCP tool contract + MongoDB runtime parameters
```

## Quickstart (offline — for rehearsal)

```bash
cd backend && pip install -r requirements.txt && cd ..
python scripts/generate_claims_data.py --count 800     # already generated; re-run to reseed
uvicorn backend.main:app --reload --app-dir .          # http://localhost:8000
# in another shell:
curl -s localhost:8000/health
curl -s "localhost:8000/claims/360"
curl -s -X POST localhost:8000/chat -H 'content-type: application/json' \
     -d '{"question":"top long-term disability claims by state"}'
```

Open the dashboard: `dashboard/claims_360.html` in any browser.

## Live stack (for the session)

1. **Configure `backend/.env`** — set `MONGODB_URI`, `VOYAGE_API_KEY`, AWS/Bedrock,
   and AgentCore memory/runtime IDs (see `.env.example`).
2. **Load Atlas:** `python scripts/seed_claims.py`
3. **Create the vector index:** `python scripts/create_indexes.py`
4. **Deploy/register the MCP server in Bedrock AgentCore:** package
   `scripts/mcp_server.py` as the AgentCore-hosted MCP tool service. For local
   rehearsal, run `python scripts/mcp_server.py`.
5. **Connect Amazon Quick** to the AgentCore-hosted MCP backend. For local
   rehearsal, use `mcp.amazon-quick.example.json` as the stdio MCP config
   template. The MCP server reads `MONGODB_URI`, `VOYAGE_API_KEY`, AWS
   credentials, and AgentCore memory IDs from `.env` / `backend/.env`.
6. **Rebuild the dashboard** off live data if desired: `python scripts/build_dashboard.py`

### Amazon Quick MCP backend

This repo exposes MongoDB Atlas as an MCP backend through `scripts/mcp_server.py`.
In the live architecture, that MCP service is deployed in Bedrock AgentCore and
connected to Amazon Quick. The server provides tools for top claims, claims by
state, monthly trends, Claims 360, similar-claim retrieval, guideline retrieval,
individual claim lookup, and AI-assisted next-step recommendations.

See `MONGODB_MCP_API.md` for the exact MCP tools, required parameters, allowed
filter values, return shapes, MongoDB collections, and AgentCore runtime
environment variables. The server also exposes a `mongodb_api_contract` MCP tool
that returns the same contract as JSON.

AgentCore memory usage:

- Short-term memory stores per-question/per-claim working context.
- Long-term AgentCore memory stores agent interaction summaries such as chat
  answers and next-step recommendations.
- MongoDB Atlas stores the operational claims corpus, adjudication guidelines,
  and Voyage embeddings used by vector search.

Use `mcp.amazon-quick.example.json` as the client-side MCP configuration template. It
launches the repo-local Python environment over stdio for local rehearsal:

```json
{
  "mcpServers": {
    "principal-claims-mongodb": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["/absolute/path/to/scripts/mcp_server.py"],
      "env": {"PYTHONPATH": "/absolute/path/to/repo"}
    }
  }
}
```

Secrets stay in `.env` / `backend/.env`; do not paste secrets into the MCP client
config unless your client requires it.

## Tests

```bash
pytest -q      # offline tests: analytics, retrieval, chat intents, next-step logic
```

> ⚠️ **Security:** `backend/.env` is gitignored; only `.env.example` ships. Never
> commit Atlas / Voyage / AWS secrets, and rotate anything ever committed.

See **DEMO_RUNBOOK.md** for the exact click-through and **RUN_OF_SHOW.md** for the
90-minute plan.
