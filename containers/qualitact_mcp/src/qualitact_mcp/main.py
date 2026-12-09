import logging
import uvicorn
from typing import Any

from fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from qualitact_mcp.api_client import QualiTactClient
from qualitact_mcp.logger import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Shared REST client (module-level so tests can patch it)
# ---------------------------------------------------------------------------

_client = QualiTactClient()

# ---------------------------------------------------------------------------
# FastMCP instance
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="qualitact-mcp",
    instructions=(
        "Read-only wrapper around the QualiTact REST API. "
        "Use these tools to retrieve architecture tactics and quality attributes "
        "from the QualiTact knowledge base."
    ),
)

# ---------------------------------------------------------------------------
# Tools — functions defined first so they stay importable/testable,
# then registered with mcp.tool() without rebinding the name.
# ---------------------------------------------------------------------------


async def get_tactics_taxonomy() -> Any:
    logger.info("Tool call: get_tactics_taxonomy")
    return await _client.get_tactics_taxonomy()


async def get_relevant_tactics(
    qa: list[str],
    include_relations: bool = False,
) -> Any:
    logger.info("Tool call: get_relevant_tactics qa=%s include_relations=%s", qa, include_relations)
    return await _client.get_relevant_tactics(qa=qa, include_relations=include_relations)


async def get_tactic_details(
    ids: list[str],
    plant_uml: bool = False,
    examples: bool = False,
) -> Any:
    logger.info("Tool call: get_tactic_details ids=%s plant_uml=%s examples=%s", ids, plant_uml, examples)
    return await _client.get_tactic_details(ids=ids, plant_uml=plant_uml, examples=examples)


async def get_quality_attribute_taxonomy() -> Any:
    logger.info("Tool call: get_quality_attribute_taxonomy")
    return await _client.get_quality_attribute_taxonomy()


async def list_quality_attributes() -> Any:
    logger.info("Tool call: list_quality_attributes")
    return await _client.list_quality_attributes()


# Register functions as MCP tools (without rebinding the names)
mcp.tool(
    description=(
        "Call this when you need an overview of all architecture tactics organized by category. "
        "Returns the full tactic taxonomy including category IDs and the tactics within each "
        "category (id, type, name, definition). "
        "Use at the beginning of an analysis to understand which tactics exist."
    )
)(get_tactics_taxonomy)

mcp.tool(
    description=(
        "Call this when you have a list of quality attributes (QAs) and need to know which "
        "architecture tactics are relevant for them. "
        "Returns tactics ranked by relevance score, each with a semantic definition (the condition "
        "that must be met in code for the tactic to be confirmed) and QA-tactic scores. "
        "Set include_relations=True only if you also need to know which tactics affect or are "
        "affected by each other. "
        "Parameters: qa — list of QA IDs (e.g. ['Security', 'Performance']); "
        "include_relations — bool, default False."
    )
)(get_relevant_tactics)

mcp.tool(
    description=(
        "Call this when you need full details for one or more specific tactics by their IDs. "
        "Returns name, type, definition, and optionally a PlantUML diagram and code examples. "
        "Set plant_uml=True or examples=True only when those fields are explicitly required — "
        "they increase response size. "
        "Parameters: ids — list of tactic IDs (e.g. ['Quantization', 'Pruning']); "
        "plant_uml — bool, default False; examples — bool, default False."
    )
)(get_tactic_details)

mcp.tool(
    description=(
        "Call this when you need the hierarchical structure of quality attributes (QAs) — "
        "Characteristics and their SubCharacteristics — to present to the user for selection, "
        "or to understand how QAs are organized. "
        "Returns the full taxonomy with names and definitions."
    )
)(get_quality_attribute_taxonomy)

mcp.tool(
    description=(
        "Call this when you need a flat list of all available quality attribute IDs. "
        "Use this to validate QA IDs before passing them to get_relevant_tactics, "
        "or when you only need IDs without the full hierarchy. "
        "For the full hierarchical structure including names and definitions, "
        "use get_quality_attribute_taxonomy instead."
    )
)(list_quality_attributes)


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------


async def health(request):
    return JSONResponse({"status": "ok", "service": "qualitact-mcp"})


# ---------------------------------------------------------------------------
# Starlette app: /health + MCP mounted at /mcp
# ---------------------------------------------------------------------------

_mcp_asgi = mcp.streamable_http_app()

app = Starlette(
    lifespan=_mcp_asgi.lifespan,
    routes=[
        Route("/health", health, methods=["GET"]),
        Mount("/", app=_mcp_asgi),
    ]
)


def main():
    logger.info("Starting qualitact-mcp on :8000 (MCP at /mcp, health at /health)")
    uvicorn.run(
        "qualitact_mcp.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
