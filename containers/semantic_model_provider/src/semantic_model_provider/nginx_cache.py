"""Nginx gateway cache invalidation.

The provider keeps its own in-memory cache (see cache.SimpleCache). The Nginx
gateway in front of it keeps a *separate* on-disk proxy_cache for GET /api/model*
responses. Clearing only the in-memory cache leaves Nginx serving stale responses
for up to its proxy_cache_valid window (24h). This helper purges the gateway cache
so a single admin action invalidates both layers.
"""

import logging
import httpx

logger = logging.getLogger(__name__)


class NginxCacheInvalidator:
    """Purges the Nginx gateway proxy_cache via its admin purge endpoint."""

    def __init__(self, nginx_url: str):
        """
        Args:
            nginx_url: Base URL of the Nginx gateway (e.g. http://nginx:80)
        """
        self.nginx_url = nginx_url.rstrip("/")
        self.purge_endpoint = f"{self.nginx_url}/api/admin/cache/purge"
        self.timeout = 5.0

    async def purge(self) -> bool:
        """
        Purge the Nginx gateway cache. Best-effort: never raises.

        Returns:
            True if the gateway reported a successful purge, False otherwise.
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.purge_endpoint)

            if response.status_code == 200:
                logger.info("Nginx gateway cache purged successfully")
                return True

            logger.warning(
                "Nginx cache purge returned status %s: %s",
                response.status_code,
                response.text,
            )
            return False
        except Exception as e:  # noqa: BLE001 - purge must never break cache/clear
            logger.error("Nginx cache purge failed: %s", e)
            return False
