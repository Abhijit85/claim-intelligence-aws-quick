# Demo runbook — Principal Claims Intelligence

The exact click-through for the live session. Abhi drives MongoDB; Vivek drives the
Amazon Quick side. Target ~75 minutes after the Quick intro.

## Pre-flight (before you present)

- [ ] `backend/.env` filled: `MONGODB_URI`, `VOYAGE_API_KEY`, AWS/Bedrock creds,
      `AGENTCORE_SHORT_TERM_MEMORY_ID`, and `AGENTCORE_LONG_TERM_MEMORY_ID`.
- [ ] `python scripts/seed_claims.py` → claims + guidelines loaded to Atlas.
- [ ] `python scripts/create_indexes.py` → `claims_vector_index` built (wait ~1 min).
- [ ] `scripts/mcp_server.py` deployed/registered as the Bedrock AgentCore-hosted
      MCP backend. For rehearsal, local stdio config uses `mcp.amazon-quick.example.json`.
- [ ] `curl localhost:8000/health` shows `"claims_backend": "mongodb"` and
      AgentCore memory backends when AgentCore IDs are configured.
- [ ] Dashboard open in a browser tab: `dashboard/claims_360.html`.
- [ ] **Fallback ready:** the same flow runs offline (local data) if Atlas/Bedrock
      hiccups — `health` will show `"local"`. Have a recording as ultimate backup.

## Segment 1 — Chat with claims data (~20 min)

Ask these in Amazon Quick (each becomes an MCP tool call to Atlas). Say the
question out loud, then show the result.

1. **"What are the top life claims this year?"** → `top_claims(claim_type="Life")`.
   Point out the highest-benefit claims and their status.
2. **"Show claims by state for long-term disability."** → `claims_by_state`. Call
   out CA/TX/NY leading; note this is a live MongoDB aggregation.
3. **"What's the monthly claim trend over the last two years?"** → `monthly_trends`.
   Point at the seasonality / peak month.
4. **"How many claims are open, and what's our average time to decision?"** →
   `claims_360`. Read the KPIs.

> Talk track while querying: *"Amazon Quick is calling an MCP backend hosted in
> Bedrock AgentCore. AgentCore manages the working and interaction memory; the
> tool calls read live claims and guidelines from MongoDB Atlas."*

## Segment 2 — Claims 360 visual (~15 min)

- Switch to the **Claims 360 dashboard**. Walk the KPIs, the monthly-volume-by-type
  area chart, status mix, claims by state, top causes, and the highest-benefit table.
- Talk track: *"MongoDB is the durable grounding store — every claim and
  guideline is queryable and auditable. AgentCore handles the agent's short-term
  and longer-term interaction memory."*

## Segment 3 — AI-assisted next step (~20 min)

Pick a claim id from the top-claims list (e.g. an LTD mental-health claim, or one
with a risk flag).

- **"What's the recommended next step for claim CLM-…?"** → `recommend_next_step`.
- Show the recommended action, the **why**, and the **cited guideline + similar
  claims**. Try 2-3 claims that trigger different paths:
  - a **mental-health** disability → *Route to clinical review* (24-mo limitation)
  - a claim **missing an APS** → *Request attending physician statement (Pending Info)*
  - a **high fraud score / duplicate flag** → *Route to Special Investigations*
  - a **contestable-period life** claim → *Route to contestability review*
- Talk track: *"Short-term and longer-term interaction memory live in AgentCore;
  the grounding — similar claims and the guideline it cites — comes from MongoDB
  Atlas via Voyage vector search. Auditable, not a black box."*

## Segment 4 — Hybrid search + wrap (~10 min)

- **"Find claims similar to a 45-year-old with a lumbar spine injury in a heavy
  manual occupation."** → `find_similar_claims` (vector/hybrid search).
- Recap the pattern: Amazon Quick → MCP → Atlas, hybrid memory, Voyage embeddings.
- Hand to Dylan for next steps.

## If something breaks

- **Atlas/Bedrock down:** the API/MCP fall back to local data + deterministic
  reasoning automatically — keep going; results are still meaningful (they'll just
  say `local` in `meta`).
- **Vector index not built yet:** retrieval falls back to a cosine scan — slower but
  correct.
- **Total failure:** play the pre-recorded walkthrough.

## Quick reference — API (mirrors the MCP tools)

```bash
curl "localhost:8000/claims/top?claim_type=Life&limit=5"
curl "localhost:8000/claims/by_state?claim_type=Long-Term%20Disability"
curl "localhost:8000/claims/trends"
curl "localhost:8000/claims/360"
curl "localhost:8000/claims/CLM-XXXXXX-XXXX/next_step"
curl "localhost:8000/claims/similar?q=lumbar%20spine%20injury%20heavy%20manual"
curl -X POST localhost:8000/chat -H 'content-type: application/json' -d '{"question":"..."}'
```
