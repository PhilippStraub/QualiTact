"""Tests for QualiTact MCP tools and health endpoint.

All HTTP calls to the QualiTact REST API are intercepted by respx so that
no real network connection is required during testing.
"""

import pytest
import respx
import httpx
from unittest.mock import AsyncMock, patch

from qualitact_mcp.api_client import QualiTactClient

TEST_BASE = "http://testhost/api/model"

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client():
    return QualiTactClient(base_url=TEST_BASE)


# ---------------------------------------------------------------------------
# api_client unit tests (respx mocks)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@respx.mock
async def test_get_tactics_taxonomy(client):
    payload = {"response": {"categories": [{"id": "Compression", "tactics": []}]}}
    respx.get(f"{TEST_BASE}/tactics/taxonomy").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.get_tactics_taxonomy()
    assert result == payload


@pytest.mark.asyncio
@respx.mock
async def test_get_relevant_tactics_without_relations(client):
    payload = {"metadata": {"totalNumTactics": 1}, "tactics": [{"id": "Quantization"}]}
    route = respx.get(f"{TEST_BASE}/tactics/relevant").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.get_relevant_tactics(qa=["Security"])
    assert result == payload
    assert "includeTacticRelations=false" in str(route.calls[0].request.url)


@pytest.mark.asyncio
@respx.mock
async def test_get_relevant_tactics_with_relations(client):
    payload = {"metadata": {"totalNumTactics": 1}, "tactics": [{"id": "Quantization"}]}
    route = respx.get(f"{TEST_BASE}/tactics/relevant").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.get_relevant_tactics(qa=["Security", "Performance"], include_relations=True)
    assert result == payload
    assert "includeTacticRelations=true" in str(route.calls[0].request.url)


@pytest.mark.asyncio
@respx.mock
async def test_get_tactic_details_minimal(client):
    payload = {"response": {"tactics": [{"id": "Quantization", "type": "DesignTactic"}]}}
    route = respx.get(f"{TEST_BASE}/tactics").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.get_tactic_details(ids=["Quantization"])
    assert result == payload
    url_str = str(route.calls[0].request.url)
    assert "t=Quantization" in url_str
    assert "plantUml=false" in url_str
    assert "examples=false" in url_str


@pytest.mark.asyncio
@respx.mock
async def test_get_tactic_details_with_options(client):
    payload = {"response": {"tactics": [{"id": "Quantization", "plantUML": "...", "examples": "..."}]}}
    route = respx.get(f"{TEST_BASE}/tactics").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.get_tactic_details(ids=["Quantization"], plant_uml=True, examples=True)
    assert result == payload
    url_str = str(route.calls[0].request.url)
    assert "plantUml=true" in url_str
    assert "examples=true" in url_str


@pytest.mark.asyncio
@respx.mock
async def test_get_quality_attribute_taxonomy(client):
    payload = {"response": {"quality-attributes": [{"id": "Security", "type": "Characteristic"}]}}
    respx.get(f"{TEST_BASE}/taxonomy/quality-attributes").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.get_quality_attribute_taxonomy()
    assert result == payload


@pytest.mark.asyncio
@respx.mock
async def test_list_quality_attributes(client):
    payload = {"response": {"quality-attributes": [{"id": "Security"}, {"id": "Performance"}]}}
    respx.get(f"{TEST_BASE}/quality-attributes").mock(
        return_value=httpx.Response(200, json=payload)
    )
    result = await client.list_quality_attributes()
    assert result == payload


@pytest.mark.asyncio
@respx.mock
async def test_client_raises_on_http_error(client):
    respx.get(f"{TEST_BASE}/tactics/taxonomy").mock(
        return_value=httpx.Response(503, json={"detail": "upstream error"})
    )
    with pytest.raises(httpx.HTTPStatusError):
        await client.get_tactics_taxonomy()


# ---------------------------------------------------------------------------
# Tool integration tests via FastMCP (import main to trigger registration)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_get_tactics_taxonomy_calls_client():
    """get_tactics_taxonomy tool delegates to QualiTactClient."""
    mock_data = {"response": {"categories": []}}
    with patch("qualitact_mcp.main._client") as mock_client:
        mock_client.get_tactics_taxonomy = AsyncMock(return_value=mock_data)
        from qualitact_mcp.main import get_tactics_taxonomy
        result = await get_tactics_taxonomy()
    assert result == mock_data


@pytest.mark.asyncio
async def test_tool_get_relevant_tactics_calls_client():
    mock_data = {"tactics": []}
    with patch("qualitact_mcp.main._client") as mock_client:
        mock_client.get_relevant_tactics = AsyncMock(return_value=mock_data)
        from qualitact_mcp.main import get_relevant_tactics
        result = await get_relevant_tactics(qa=["Security"])
    assert result == mock_data
    mock_client.get_relevant_tactics.assert_called_once_with(
        qa=["Security"], include_relations=False
    )


@pytest.mark.asyncio
async def test_tool_get_tactic_details_calls_client():
    mock_data = {"response": {"tactics": []}}
    with patch("qualitact_mcp.main._client") as mock_client:
        mock_client.get_tactic_details = AsyncMock(return_value=mock_data)
        from qualitact_mcp.main import get_tactic_details
        result = await get_tactic_details(ids=["Quantization"])
    assert result == mock_data
    mock_client.get_tactic_details.assert_called_once_with(
        ids=["Quantization"], plant_uml=False, examples=False
    )


@pytest.mark.asyncio
async def test_tool_get_quality_attribute_taxonomy_calls_client():
    mock_data = {"response": {"quality-attributes": []}}
    with patch("qualitact_mcp.main._client") as mock_client:
        mock_client.get_quality_attribute_taxonomy = AsyncMock(return_value=mock_data)
        from qualitact_mcp.main import get_quality_attribute_taxonomy
        result = await get_quality_attribute_taxonomy()
    assert result == mock_data


@pytest.mark.asyncio
async def test_tool_list_quality_attributes_calls_client():
    mock_data = {"response": {"quality-attributes": []}}
    with patch("qualitact_mcp.main._client") as mock_client:
        mock_client.list_quality_attributes = AsyncMock(return_value=mock_data)
        from qualitact_mcp.main import list_quality_attributes
        result = await list_quality_attributes()
    assert result == mock_data


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_health_endpoint_returns_ok():
    from starlette.testclient import TestClient
    from qualitact_mcp.main import app
    with TestClient(app) as tc:
        resp = tc.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "qualitact-mcp"
