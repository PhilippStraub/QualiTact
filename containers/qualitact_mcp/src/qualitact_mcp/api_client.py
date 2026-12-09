import logging
from typing import Any
import httpx

from qualitact_mcp.config import QUALITACT_API_BASE_URL

logger = logging.getLogger(__name__)

_BASE = QUALITACT_API_BASE_URL.rstrip("/") + "/api/model"


class QualiTactClient:
    def __init__(self, base_url: str = _BASE, timeout: float = 30.0):
        self._base = base_url.rstrip("/")
        self._timeout = timeout

    async def _get(self, path: str, params: dict | None = None) -> Any:
        url = f"{self._base}{path}"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            return response.json()

    async def get_tactics_taxonomy(self) -> Any:
        return await self._get("/tactics/taxonomy")

    async def get_relevant_tactics(
        self, qa: list[str], include_relations: bool = False
    ) -> Any:
        params: dict[str, Any] = {
            "qa": qa,
            "includeTacticRelations": str(include_relations).lower(),
        }
        return await self._get("/tactics/relevant", params=params)

    async def get_tactic_details(
        self,
        ids: list[str],
        plant_uml: bool = False,
        examples: bool = False,
    ) -> Any:
        params: dict[str, Any] = {
            "t": ids,
            "plantUml": str(plant_uml).lower(),
            "examples": str(examples).lower(),
        }
        return await self._get("/tactics", params=params)

    async def get_quality_attribute_taxonomy(self) -> Any:
        return await self._get("/quality-attributes/taxonomy")

    async def list_quality_attributes(self) -> Any:
        return await self._get("/quality-attributes")
