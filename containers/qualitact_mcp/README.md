# qualitact-mcp

FastMCP server — read-only wrapper around the QualiTact REST API.

Provides 5 MCP tools for the QualiTact Analyzer agent to query architecture tactics
and quality attributes from the QualiTact knowledge base.

## Endpoints

- `GET  /health` — liveness probe
- `POST /mcp`   — FastMCP streamable-HTTP endpoint (MCP protocol)

## Tools

| Tool | Description |
|---|---|
| `get_tactics_taxonomy` | Full tactic taxonomy organized by category |
| `get_relevant_tactics` | Tactics relevant to given quality attributes, ranked by score |
| `get_tactic_details` | Full details for specific tactic IDs |
| `get_quality_attribute_taxonomy` | Hierarchical QA structure (Characteristics + SubCharacteristics) |
| `list_quality_attributes` | Flat list of all QA IDs |

## Configuration

| Variable | Default | Description |
|---|---|---|
| `QUALITACT_API_BASE_URL` | `http://nginx:80` | Base URL of the QualiTact REST API |
| `LOG_LEVEL` | `INFO` | Logging level |

## Setup

One-time prerequisite (create the shared external network):

```bash
docker network create qualitact-shared
```

Then start with the rest of the QualiTact Webapp stack:

```bash
docker compose up qualitact-mcp
```
