from semantic_model_aggregator.config import FUSEKI_ENDPOINT, FUSEKI_USER, FUSEKI_PASSWORD
import logging
import httpx
from httpx import HTTPStatusError, RequestError

logger = logging.getLogger(__name__)


class FusekiClient:
    def __init__(self, data_endpoint: str = FUSEKI_ENDPOINT, user: str = FUSEKI_USER, password: str = FUSEKI_PASSWORD):
        self.data_endpoint = data_endpoint.rstrip("/")
        self.auth = (user, password) if user and password else None
        logger.info(f"FusekiClient initialisiert mit Endpoint: {self.data_endpoint} (Auth: {'aktiviert' if self.auth else 'deaktiviert'})")

    async def override(self, ttl_data: str, graph_uri: str) -> None:
        url = f"{self.data_endpoint}?graph={graph_uri}"
        headers = {"Content-Type": "text/turtle"}

        logger.info(f"Uploading TTL to Fuseki graph: {graph_uri}")

        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                resp = await client.put(url, content=ttl_data.encode("utf-8"), headers=headers, auth=self.auth)

            if resp.status_code >= 400:
                error_body = resp.text[:1000]  # First 1000 chars of error
                logger.error(f"Fuseki error {resp.status_code} for graph {graph_uri}")
                logger.error(f"Fuseki error details: {error_body}")
                resp.raise_for_status()

            logger.info(f"Fuseki upload successful for graph: {graph_uri}")
            
        except HTTPStatusError as e:
            error_text = e.response.text[:1000] if hasattr(e.response, 'text') else str(e)
            logger.error(f"HTTP-Fehler beim Fuseki-Upload: Status={e.response.status_code}")
            logger.error(f"HTTP-Fehler Details: {error_text}")
            raise
        except RequestError as e:
            logger.error(f"Netzwerkfehler beim Fuseki-Upload: {type(e).__name__}: {str(e)[:500]}")
            logger.error(f"Fuseki-Endpoint: {self.data_endpoint}")
            raise
        except Exception as e:
            logger.error(f"Unerwarteter Fehler beim Fuseki-Upload: {e}")
            raise

    async def append(self, ttl_data: str, graph_uri: str) -> None:
        url = f"{self.data_endpoint}?graph={graph_uri}"
        headers = {"Content-Type": "text/turtle"}

        logger.info(f"Appending TTL to Fuseki graph: {graph_uri}")

        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                resp = await client.post(url, content=ttl_data.encode("utf-8"), headers=headers, auth=self.auth)

            if resp.status_code >= 400:
                logger.error(f"Fuseki error {resp.status_code}: {resp.text}")
                resp.raise_for_status()

            logger.info(f"Fuseki append successful for graph: {graph_uri}")
            
        except HTTPStatusError as e:
            logger.error(f"HTTP-Fehler beim Fuseki-Append: {e.response.status_code} - {e.response.text}")
            raise
        except RequestError as e:
            logger.error(f"Netzwerkfehler beim Fuseki-Append: {e}")
            logger.error(f"Fuseki-Endpoint: {self.data_endpoint}")
            raise
        except Exception as e:
            logger.error(f"Unerwarteter Fehler beim Fuseki-Append: {e}")
            raise
