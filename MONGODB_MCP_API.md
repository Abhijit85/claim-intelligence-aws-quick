# MongoDB MCP API Contract

This is the backend contract for the Principal Claims Intelligence demo:

`Amazon Quick -> Bedrock AgentCore-hosted MCP service -> MongoDB Atlas`

The MCP service is implemented in `scripts/mcp_server.py`. It exposes MongoDB
Atlas claims analytics, Atlas Vector Search, guideline retrieval, and
claim-level next-step recommendations as MCP tools.

## Runtime Parameters

Set these environment variables in the AgentCore runtime that hosts the MCP
service. For local rehearsal, put them in `.env` or `backend/.env`.

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `MONGODB_URI` | Live yes | blank | MongoDB Atlas connection string. Blank uses local JSON fallback. |
| `MONGODB_DB` | No | `bfsi-genai` | MongoDB database name. |
| `CLAIMS_VECTOR_INDEX` | No | `claims_vector_index` | Atlas Vector Search index over `claims.embedding`. |
| `EMBED_PROVIDER` | No | `auto` | `auto`, `voyage`, `bedrock`, or `local`. |
| `VOYAGE_API_KEY` | Live vector search yes | blank | Voyage key for embedding queries/documents. |
| `VOYAGE_MODEL` | No | `voyage-3` | Voyage embedding model. |
| `EMBED_DIM` | No | `1024` | Embedding dimensions used by the vector index. |
| `AWS_REGION` | Live yes | `us-east-1` | AWS region for Bedrock/AgentCore. |
| `AWS_ACCESS_KEY_ID` | Depends on runtime auth | blank | AWS credential if the runtime is not using an IAM role. |
| `AWS_SECRET_ACCESS_KEY` | Depends on runtime auth | blank | AWS credential if the runtime is not using an IAM role. |
| `AWS_SESSION_TOKEN` | Depends on runtime auth | blank | Session token for temporary credentials. |
| `BEDROCK_MODEL_ID` | No | Claude 3.7 Sonnet profile | Model used for reasoning/next-step generation. |
| `AGENTCORE_RUNTIME_ARN` | Live yes | blank | AgentCore runtime ARN hosting the MCP service. |
| `AGENTCORE_GATEWAY_ID` | No | blank | AgentCore gateway ID if used by the deployment. |
| `AGENTCORE_SHORT_TERM_MEMORY_ID` | No | blank | AgentCore short-term session memory. |
| `AGENTCORE_LONG_TERM_MEMORY_ID` | No | blank | AgentCore long-term interaction memory. |
| `ATLAS_PUBLIC_KEY` | Only for Atlas API automation | blank | MongoDB Atlas Admin API public key. |
| `ATLAS_PRIVATE_KEY` | Only for Atlas API automation | blank | MongoDB Atlas Admin API private key. |
| `ATLAS_CLIENT_ID` | Only for secured remote MCP clients | blank | Compatibility alias for `ATLAS_PUBLIC_KEY`. |
| `ATLAS_CLIENT_SECRET` | Only for secured remote MCP clients | blank | Compatibility alias for `ATLAS_PRIVATE_KEY`. |

Keep secrets in the AgentCore runtime environment or local `.env` files. Do not
paste secrets into committed MCP client configuration. The local MCP server uses
`MONGODB_URI` for application data access; Atlas Admin API keys are only for
management automation or secured remote MCP client flows.

## MongoDB Resources

| Resource | Name | Notes |
|---|---|---|
| Database | `MONGODB_DB`, default `bfsi-genai` | Claims demo database. |
| Collection | `claims` | Synthetic life, short-term disability, and long-term disability claims. |
| Collection | `claims_guidelines` | Adjudication guidelines used for RAG and recommendations. |
| Vector index | `CLAIMS_VECTOR_INDEX`, default `claims_vector_index` | Atlas Vector Search index on `claims.embedding`. |

Expected Atlas vector index shape:

```json
{
  "fields": [
    {
      "type": "vector",
      "path": "embedding",
      "numDimensions": 1024,
      "similarity": "cosine"
    }
  ]
}
```

Create it with:

```bash
python scripts/create_indexes.py
```

Load synthetic data with Voyage embeddings:

```bash
python scripts/seed_claims.py
```

## Allowed Values

| Parameter | Allowed values |
|---|---|
| `claim_type` | `Life`, `Short-Term Disability`, `Long-Term Disability` |
| `status` | `Submitted`, `In Review`, `Pending Info`, `Approved`, `Paid`, `Denied`, `Closed` |
| `sort_by` | `benefit_amount`, `filed_date`, `fraud_score` |
| `state` | Two-letter US state code, for example `CA`, `NY`, `TX` |

## MCP Tools

### `mongodb_api_contract`

Returns this service contract as JSON so Amazon Quick or an operator can inspect
available tools, required parameters, allowed values, MongoDB collections, and
runtime environment variables.

Required parameters: none

### `top_claims`

Returns highest-priority claim summaries, optionally filtered.

Optional parameters:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `limit` | integer | `10` | Result limit, 1-50. |
| `claim_type` | string | blank | Claim type filter. |
| `status` | string | blank | Claim status filter. |
| `state` | string | blank | Two-letter state filter. |
| `sort_by` | string | `benefit_amount` | Sort field: `benefit_amount`, `filed_date`, or `fraud_score`. |

Returns: list of claim summaries with `claim_id`, `claim_type`, `status`,
`state`, `cause_category`, `diagnosis`, `benefit_amount`, `filed_date`,
`risk_flags`, and `fraud_score`.

### `claims_by_state`

Aggregates claim counts and total benefit by state.

Optional parameters:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `claim_type` | string | blank | Claim type filter. |

Returns: list of `{state, count, total_benefit}` rows.

### `monthly_trends`

Aggregates claim counts and total benefit by filed month.

Required parameters: none

Returns: list of `{month, count, total_benefit}` rows.

### `claims_360`

Returns portfolio KPIs for the claims book.

Required parameters: none

Returns: object with total claims, open claims, open rate, flagged claims, total
incurred benefit, paid benefit, average days to decision, status mix, type mix,
and top causes.

### `find_similar_claims`

Runs Voyage embeddings and Atlas Vector Search over claim records.

Required parameters:

| Parameter | Type | Description |
|---|---|---|
| `query` | string | Free-text claim scenario or question. |

Optional parameters:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `k` | integer | `5` | Result limit, 1-20. |

Returns: list of similar claim summaries. Atlas results include a vector search
score when available.

### `search_guidelines`

Retrieves relevant adjudication guidelines for a question or claim scenario.

Required parameters:

| Parameter | Type | Description |
|---|---|---|
| `query` | string | Free-text question or claim scenario. |

Optional parameters:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `k` | integer | `2` | Result limit, 1-10. |

Returns: list of guideline snippets with `guideline_id`, `title`, `text`, and
similarity `score`.

### `get_claim`

Fetches one claim document.

Required parameters:

| Parameter | Type | Description |
|---|---|---|
| `claim_id` | string | Claim identifier, for example `CLM-202410-0317`. |

Returns: full claim document without the embedding vector, or an error object if
the claim is not found.

### `recommend_next_step`

Generates a guideline-grounded adjudication recommendation for one claim.

Required parameters:

| Parameter | Type | Description |
|---|---|---|
| `claim_id` | string | Claim identifier, for example `CLM-202410-0317`. |

Returns: recommendation object with action, confidence, reasons, relevant
guidelines, similar claims, saved prior decisions, and memory metadata.

### `save_claim_decision`

Writes an adjuster or assistant decision back to MongoDB Atlas for audit history
and future recommendations. The tool inserts a full record into
`claim_decisions` and appends a compact `decision_history` entry to the claim.

Required parameters:

| Parameter | Type | Description |
|---|---|---|
| `claim_id` | string | Claim identifier, for example `CLM-202410-0317`. |
| `decision` | string | Decision/action to persist, for example `Route to Special Investigations Unit`. |

Optional parameters:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `rationale` | string | `""` | Explanation or supporting evidence for the saved decision. |
| `decided_by` | string | `Amazon Quick` | Actor saving the decision. |
| `source` | string | `mcp` | Client/channel that saved the decision. |

Returns: save result with `saved`, `backend`, `collection`, `decision_id`,
`claim_id`, `decision`, and `created_at`.

### `recommend_and_save_decision`

Generates the next-step recommendation and saves the recommended action plus
rationale to MongoDB Atlas in one operation. Use this when a user says
“recommend the next step and save the decision.”

Required parameters:

| Parameter | Type | Description |
|---|---|---|
| `claim_id` | string | Claim identifier, for example `CLM-202410-0317`. |

Optional parameters:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `decided_by` | string | `Amazon Quick` | Actor saving the decision. |
| `source` | string | `mcp` | Client/channel that saved the decision. |

Returns: recommendation object plus `save_result`.

## Local MCP Configuration

Use `mcp.amazon-quick.example.json` for local rehearsal:

```json
{
  "mcpServers": {
    "principal-claims-mongodb": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["/absolute/path/to/scripts/mcp_server.py"],
      "env": {
        "PYTHONPATH": "/absolute/path/to/repo"
      }
    }
  }
}
```

In production, deploy this same server as the Bedrock AgentCore-hosted MCP
backend and configure Amazon Quick to call that hosted service.
