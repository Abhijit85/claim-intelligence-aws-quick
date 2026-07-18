# Bedrock AgentCore Deployment Notes

Target live topology:

```text
Amazon Quick
  -> Bedrock AgentCore-hosted MCP backend
  -> MongoDB Atlas claims/guidelines/vector search
```

## Runtime Role

Deploy `scripts/mcp_server.py` as the MCP tool service in Bedrock AgentCore. The
service exposes the claims tools that Amazon Quick calls:

- `top_claims`
- `claims_by_state`
- `monthly_trends`
- `claims_360`
- `find_similar_claims`
- `search_guidelines`
- `get_claim`
- `recommend_next_step`
- `save_claim_decision`
- `recommend_and_save_decision`

## Memory

Configure two AgentCore Memory resources:

- `AGENTCORE_SHORT_TERM_MEMORY_ID`: working context for the current chat or claim
  review.
- `AGENTCORE_LONG_TERM_MEMORY_ID`: durable agent interaction memory for chat
  summaries and next-step recommendations.

MongoDB Atlas remains the durable operational data store for claims, guidelines,
saved claim decisions, and Voyage embeddings. AgentCore memory stores agent
context and interaction history; Atlas stores business records, decision
write-backs, and vector-searchable grounding data.

## Environment

Set these in the AgentCore runtime environment:

```bash
MONGODB_URI=
MONGODB_DB=bfsi-genai
CLAIMS_VECTOR_INDEX=claims_vector_index

VOYAGE_API_KEY=
VOYAGE_MODEL=voyage-3
EMBED_PROVIDER=auto
EMBED_DIM=1024

AWS_REGION=us-east-1
BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-6
BEDROCK_EMBED_MODEL_ID=amazon.titan-embed-text-v2:0

AGENT_SESSION_BACKEND=agentcore
AGENTCORE_RUNTIME_ARN=
AGENTCORE_GATEWAY_ID=
AGENTCORE_SHORT_TERM_MEMORY_ID=
AGENTCORE_LONG_TERM_MEMORY_ID=

# Optional: Atlas Admin API / secured remote MCP aliases.
# The application data path uses MONGODB_URI above.
ATLAS_PUBLIC_KEY=
ATLAS_PRIVATE_KEY=
ATLAS_CLIENT_ID=
ATLAS_CLIENT_SECRET=
```

## Local Rehearsal

Use `mcp.amazon-quick.example.json` for local stdio MCP testing. It launches the
same `scripts/mcp_server.py` service from `.venv`, using `.env` / `backend/.env`
for local secrets.

## Current AWS Deployment

The deployed AgentCore MCP runtime is container-backed, following the MongoDB
AgentCore deployment pattern:

```text
ECR image:
979559056307.dkr.ecr.us-east-1.amazonaws.com/principal-claims-mcp:latest
979559056307.dkr.ecr.us-east-1.amazonaws.com/principal-claims-mcp:writeback-20260717145525

AgentCore runtime:
arn:aws:bedrock-agentcore:us-east-1:979559056307:runtime/principal_claims_mcp_container-x7BU5DFtII
version: 5

AgentCore gateway:
principal-claims-mcp-gateway-upsb8ha3tq
https://principal-claims-mcp-gateway-upsb8ha3tq.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp

Gateway target:
principal-claims-mongodb-runtime
target ID: SYRMGMNT7Q

Quick Web OAuth gateway:
principal-claims-mcp-oauth-gateway-ebdjrevgxx
https://principal-claims-mcp-oauth-gateway-ebdjrevgxx.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp

Quick Web OAuth target:
principal-claims-mongodb-runtime
target ID: 0NO9XDZF7R

Quick Web Cognito issuer:
user pool: us-east-1_theh4lEmq
domain: principal-claims-mcp-979559056307
token URL: https://principal-claims-mcp-979559056307.auth.us-east-1.amazoncognito.com/oauth2/token
authorization URL: https://principal-claims-mcp-979559056307.auth.us-east-1.amazoncognito.com/oauth2/authorize
scope: principal-claims-mcp/invoke

Short-term memory:
PrincipalClaimsShortTerm-zNBUhfF5vz

Long-term memory:
PrincipalClaimsLongTerm-EKTbx27UbW
```

The runtime has been smoke-tested with MCP `initialize` and `tools/list`. The
runtime invocation URL shape is:

```text
https://bedrock-agentcore.us-east-1.amazonaws.com/runtimes/{url_encoded_runtime_arn}/invocations?qualifier=DEFAULT
```

Two gateways are available:

- The original Gateway uses `AWS_IAM` authorization and is useful for signed
  AWS smoke tests.
- The Quick Web OAuth gateway uses `CUSTOM_JWT` with Cognito OAuth and is the
  endpoint to configure in Amazon Quick Web.

For Quick Web, use the public user-auth OAuth client when the service-auth setup
screen rejects the client-credentials inputs. This avoids client-secret mismatch
errors during the Cognito token exchange. The public client ID is stored in
`QUICK_WEB_MCP_PUBLIC_CLIENT_ID` in `.env` / `backend/.env`. Use:

```text
Authentication method: User authentication
Auth configuration: Custom user based OAuth
Client ID: 58orb5t159h8u68di1o11t3aef
Public OAuth client: checked
Token URL: https://principal-claims-mcp-979559056307.auth.us-east-1.amazoncognito.com/oauth2/token
Authorization URL: https://principal-claims-mcp-979559056307.auth.us-east-1.amazoncognito.com/oauth2/authorize
Redirect URL: https://us-east-1.quicksight.aws.amazon.com/sn/oauthcallback
```

The OAuth gateway has been smoke-tested with bearer-token MCP `initialize`,
`tools/list`, `recommend_next_step`, and `recommend_and_save_decision` calls.
