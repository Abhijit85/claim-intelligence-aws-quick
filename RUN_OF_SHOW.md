# Run of show — Principal Gen AI Day (the 22nd)

**Session:** 12:30–2:00 PM CT (90 min), lunch at 11:45 AM.
**Audience:** benefits & protection engineers, retirement income solutions (RIS)
engineers, and RIS AI-enablement specialists.
**Primary goal:** Amazon Quick MCP adoption — show how fast it lights up
against real data, with MongoDB as the natural integration.
**Room roles:** Abhi (MongoDB demo), Vivek (Amazon Quick), Josh & John (support);
Dylan, Jose, Lucy from Principal.

## Timeline

| Time | Segment | Owner |
|------|---------|-------|
| 11:45 | Lunch | — |
| 12:30–12:45 | **Amazon Quick overview + live walkthrough** (features, config, 1–2 benefit slides) | Dylan / Jose |
| 12:45–1:05 | Chat with claims data (top claims, by state, trends, 360) | Abhi (Vivek on Quick) |
| 1:05–1:20 | Claims 360 dashboard walkthrough | Abhi |
| 1:20–1:40 | AI-assisted next step (agentic, guideline-cited) | Abhi |
| 1:40–1:50 | Hybrid search + architecture talk track | Abhi + Vivek |
| 1:50–2:00 | Next steps, Q&A | Dylan / all |

Amazon Quick is the front end throughout. The hybrid-memory / Voyage / vector-
search story is **talk track + slides**, not a live build.

## Content pivot (from last plan)

- Was: loan origination / credit scoring. **Now: life & disability claims** (adapted
  from the Allstate P&C claims demo).
- Data: synthetic life/disability claims — `data/claims/claims.json` (800 claims,
  24 months). No real customer data.
- Capabilities adapted from the Athena-based demo to MongoDB: top claims, claims by
  state, monthly trends, claims 360.

## Technical setup (owner: Abhi)

- [ ] Provide **Vivek** the Amazon Quick connection details for the AgentCore-hosted
      MCP backend. Keep `mcp.amazon-quick.example.json` for local rehearsal.
- [ ] Seed Atlas + build the vector index (`seed_claims.py`, `create_indexes.py`).
- [ ] Deploy/register the MCP server (`scripts/mcp_server.py`) in Bedrock
      AgentCore and confirm Amazon Quick sees the tools.
- [ ] Confirm `/health` shows `mongodb`.

## Action items from the planning call

**Abhi**
- [ ] Adapt the Allstate claims demo → synthetic life/disability data *(done — this repo)*
- [ ] Provide Vivek the local MCP server config for Amazon Quick
- [ ] Record the demo session for post-session sharing

**Dylan**
- [ ] Send Amazon Quick intro slides → drop into deck slide 2 (placeholder)
- [ ] Send agenda, room details, registration page to the MongoDB team
- [ ] Send calendar placeholder for the Friday dry run (2 PM CT)

**All**
- [ ] Review the AWS workshop link (modules 5–7, Bedrock agent + MongoDB use cases)
      offline before the session

## Dry run — Friday 2 PM CT (Abhi, Vivek, Jose, Dylan)

- [ ] Full click-through of DEMO_RUNBOOK.md end to end on the live stack.
- [ ] Confirm Amazon Quick ↔ AgentCore-hosted MCP ↔ Atlas works.
- [ ] Time each segment; trim so the demo fits 75 min with buffer for Q&A.
- [ ] Decide: live demo vs. play a pre-recorded version during the session.
- [ ] Record a clean run as the fallback / for post-session sharing.

## Recording plan

- Live session is recorded for attendees.
- Option: pre-record the demo and play it during the session (lower risk); keep the
  live stack up for Q&A either way.
