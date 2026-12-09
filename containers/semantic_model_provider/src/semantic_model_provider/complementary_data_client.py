"""Client for Complementary Data Provider Service"""

import httpx
import logging
from typing import List, Dict, Any, Optional

from semantic_model_provider.config import COMPLEMENTARY_DATA_PROVIDER_URL

logger = logging.getLogger(__name__)


class ComplementaryDataClient:
    """Client for communicating with the Complementary Data Provider service"""
    
    def __init__(self, base_url: str = COMPLEMENTARY_DATA_PROVIDER_URL):
        self.base_url = base_url.rstrip('/')
        self.timeout = httpx.Timeout(30.0)
    
    async def get_tactics(
        self,
        tactic_ids: List[str],
        plant_uml: bool = False,
        examples: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Get tactics from Complementary Data Provider.
        
        Args:
            tactic_ids: List of tactic IDs to retrieve
            plant_uml: Include plantUML diagrams
            examples: Include code examples
            
        Returns:
            List of tactic dictionaries with complementary data
        """
        if not tactic_ids:
            return []
        
        url = f"{self.base_url}/internal-api/model/tactics"
        params = [("t", tactic_id) for tactic_id in tactic_ids]
        params.append(("plantUml", str(plant_uml).lower()))
        params.append(("examples", str(examples).lower()))
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                logger.debug(f"Requesting tactics from Complementary Data Provider: {tactic_ids}")
                response = await client.get(url, params=params)
                response.raise_for_status()
                
                data = response.json()
                # Extract tactics from nested response structure
                tactics = data.get("response", {}).get("tactics", [])
                logger.debug(f"Received {len(tactics)} tactics from Complementary Data Provider")
                return tactics
                
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error from Complementary Data Provider: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"Error communicating with Complementary Data Provider: {e}")
            raise
    
    async def get_quality_attributes(
        self,
        qa_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Get quality attributes from Complementary Data Provider.
        
        Args:
            qa_ids: List of quality attribute IDs to retrieve
            
        Returns:
            List of quality attribute dictionaries with complementary data
        """
        if not qa_ids:
            return []
        
        url = f"{self.base_url}/internal-api/model/quality-attributes"
        params = [("qa", qa_id) for qa_id in qa_ids]
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                logger.debug(f"Requesting quality attributes from Complementary Data Provider: {qa_ids}")
                response = await client.get(url, params=params)
                response.raise_for_status()
                
                data = response.json()
                # Extract quality attributes from nested response structure
                quality_attributes = data.get("response", {}).get("quality-attributes", [])
                logger.debug(f"Received {len(quality_attributes)} quality attributes from Complementary Data Provider")
                return quality_attributes
                
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error from Complementary Data Provider: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"Error communicating with Complementary Data Provider: {e}")
            raise
