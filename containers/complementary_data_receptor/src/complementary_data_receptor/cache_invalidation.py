"""
Cache Invalidation Service
Handles Nginx cache purging after data updates
"""
import logging
import httpx
from typing import Optional

logger = logging.getLogger(__name__)


class CacheInvalidator:
    """Handles cache invalidation requests to Nginx"""
    
    def __init__(self, nginx_url: str):
        """
        Initialize cache invalidator
        
        Args:
            nginx_url: Base URL of Nginx service (e.g., http://nginx:80)
        """
        self.nginx_url = nginx_url.rstrip('/')
        self.purge_endpoint = f"{self.nginx_url}/api/admin/cache/purge"
        self.timeout = 5.0
        
    async def purge_cache(self) -> bool:
        """
        Purges the Nginx cache by calling the cache purge endpoint
        
        Returns:
            bool: True if cache was purged successfully, False otherwise
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.purge_endpoint)
                
                if response.status_code == 200:
                    logger.info("Nginx cache purged successfully")
                    return True
                else:
                    logger.warning(
                        f"Cache purge returned status {response.status_code}: {response.text}"
                    )
                    return False
                    
        except httpx.TimeoutException:
            logger.error(f"Cache purge request timed out after {self.timeout}s")
            return False
        except httpx.RequestError as e:
            logger.error(f"Cache purge request failed: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during cache purge: {e}")
            return False
    
    async def purge_cache_safe(self) -> None:
        """
        Attempts to purge cache but doesn't raise exceptions.
        Logs warnings if purge fails but continues execution.
        
        This method should be called after successful data updates to invalidate
        cached responses without blocking the update operation if cache purge fails.
        """
        try:
            success = await self.purge_cache()
            if not success:
                logger.warning(
                    "Cache purge failed - cached data may be stale. "
                    "Consider manual cache purge via POST /api/admin/cache/purge"
                )
        except Exception as e:
            logger.error(f"Cache purge attempt failed with exception: {e}")
            logger.warning(
                "Continuing despite cache purge failure - cached data may be stale"
            )
