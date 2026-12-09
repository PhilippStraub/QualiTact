import logging
import httpx
from typing import List, Set

from complementary_data_receptor.config import SEMANTIC_MODEL_PROVIDER_URL
from complementary_data_receptor.mongodb_client import MongoDBClient
from complementary_data_receptor.models import TacticFromProvider, QualityAttributeFromProvider

logger = logging.getLogger(__name__)


class SyncService:
    """Service for synchronizing tactics and quality attributes with semantic_model_provider"""
    
    def __init__(self, mongodb_client: MongoDBClient):
        self.mongodb = mongodb_client
        self.provider_url = SEMANTIC_MODEL_PROVIDER_URL
        self.timeout = 30.0
        
    async def check_provider_health(self) -> bool:
        """Checks if semantic_model_provider is healthy"""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.provider_url}/health")
                return response.status_code == 200
        except Exception as e:
            logger.error(f"Failed to check provider health: {e}")
            return False
    
    async def fetch_tactics_from_provider(self) -> List[TacticFromProvider]:
        """Fetches all tactics from semantic_model_provider"""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.provider_url}/api/model/tactics")
                
                if response.status_code != 200:
                    logger.error(f"Provider returned status {response.status_code}")
                    return []
                
                data = response.json()
                
                # Parse response structure
                tactics_data = data.get("response", {}).get("tactics", [])
                
                tactics = []
                for tactic_item in tactics_data:
                    # Collection mode has id and type, but no name
                    # Use id as name if name not provided (replace underscores with spaces)
                    tactics.append(TacticFromProvider(
                        id=tactic_item["id"],
                        name=tactic_item.get("name", tactic_item["id"].replace("_", " ")),  # Fallback: id without underscores
                        type=tactic_item["type"]
                    ))
                
                logger.info(f"Fetched {len(tactics)} tactics from provider")
                return tactics
                
        except Exception as e:
            logger.error(f"Failed to fetch tactics from provider: {e}")
            return []
    
    async def fetch_quality_attributes_from_provider(self) -> List[QualityAttributeFromProvider]:
        """Fetches all quality attributes from semantic_model_provider"""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.provider_url}/api/model/quality-attributes")
                
                if response.status_code != 200:
                    logger.error(f"Provider returned status {response.status_code}")
                    return []
                
                data = response.json()
                
                # Parse response structure (key is "quality-attributes" with hyphen)
                qas_data = data.get("response", {}).get("quality-attributes", [])
                
                qas = []
                for qa_item in qas_data:
                    # Collection mode has only id, no name
                    # Use id as name if name not provided (replace underscores with spaces)
                    qas.append(QualityAttributeFromProvider(
                        id=qa_item["id"],
                        name=qa_item.get("name", qa_item["id"].replace("_", " "))  # Fallback: id without underscores
                    ))
                
                logger.info(f"Fetched {len(qas)} quality attributes from provider")
                return qas
                
        except Exception as e:
            logger.error(f"Failed to fetch quality attributes from provider: {e}")
            return []
    
    async def sync_tactics(self) -> int:
        """
        Synchronizes tactics with semantic_model_provider.
        Creates new tactics in MongoDB if they don't exist.
        Returns the number of new tactics created.
        """
        logger.info("Starting tactics synchronization...")
        
        # Fetch tactics from provider
        provider_tactics = await self.fetch_tactics_from_provider()
        if not provider_tactics:
            logger.warning("No tactics fetched from provider")
            return 0
        
        # Get existing tactic IDs from MongoDB
        existing_ids = set(await self.mongodb.get_all_tactic_ids())
        logger.info(f"Existing tactics in MongoDB: {len(existing_ids)}")
        
        # Find new tactics
        provider_ids = {tactic.id for tactic in provider_tactics}
        new_ids = provider_ids - existing_ids
        
        if not new_ids:
            logger.info("No new tactics to add")
            return 0
        
        # Create new tactics
        created_count = 0
        for tactic in provider_tactics:
            if tactic.id in new_ids:
                success = await self.mongodb.create_tactic(tactic.id, tactic.name)
                if success:
                    created_count += 1
        
        logger.info(f"Tactics synchronization complete: {created_count} new tactics created")
        return created_count
    
    async def sync_quality_attributes(self) -> int:
        """
        Synchronizes quality attributes with semantic_model_provider.
        Creates new quality attributes in MongoDB if they don't exist.
        Returns the number of new quality attributes created.
        """
        logger.info("Starting quality attributes synchronization...")
        
        # Fetch QAs from provider
        provider_qas = await self.fetch_quality_attributes_from_provider()
        if not provider_qas:
            logger.warning("No quality attributes fetched from provider")
            return 0
        
        # Get existing QA IDs from MongoDB
        existing_ids = set(await self.mongodb.get_all_qa_ids())
        logger.info(f"Existing quality attributes in MongoDB: {len(existing_ids)}")
        
        # Find new QAs
        provider_ids = {qa.id for qa in provider_qas}
        new_ids = provider_ids - existing_ids
        
        if not new_ids:
            logger.info("No new quality attributes to add")
            return 0
        
        # Create new QAs
        created_count = 0
        for qa in provider_qas:
            if qa.id in new_ids:
                success = await self.mongodb.create_quality_attribute(qa.id, qa.name)
                if success:
                    created_count += 1
        
        logger.info(f"Quality attributes synchronization complete: {created_count} new QAs created")
        return created_count

    async def prune_tactics(self) -> int:
        """
        Removes tactics from MongoDB that no longer exist in the semantic model.
        Returns the number of tactics deleted.

        Safety: if the provider returns no tactics (error or empty model), NO
        deletion is performed, to avoid wiping the collection on a provider outage.
        """
        logger.info("Starting tactics pruning...")

        provider_tactics = await self.fetch_tactics_from_provider()
        if not provider_tactics:
            logger.warning("No tactics fetched from provider - skipping prune to avoid mass deletion")
            return 0

        provider_ids = {tactic.id for tactic in provider_tactics}
        existing_ids = set(await self.mongodb.get_all_tactic_ids())

        orphan_ids = existing_ids - provider_ids
        if not orphan_ids:
            logger.info("No orphaned tactics to remove")
            return 0

        logger.info(f"Removing {len(orphan_ids)} orphaned tactic(s): {sorted(orphan_ids)}")
        return await self.mongodb.delete_tactics(list(orphan_ids))

    async def prune_quality_attributes(self) -> int:
        """
        Removes quality attributes from MongoDB that no longer exist in the
        semantic model. Returns the number of quality attributes deleted.

        Safety: if the provider returns no quality attributes (error or empty
        model), NO deletion is performed.
        """
        logger.info("Starting quality attributes pruning...")

        provider_qas = await self.fetch_quality_attributes_from_provider()
        if not provider_qas:
            logger.warning("No quality attributes fetched from provider - skipping prune to avoid mass deletion")
            return 0

        provider_ids = {qa.id for qa in provider_qas}
        existing_ids = set(await self.mongodb.get_all_qa_ids())

        orphan_ids = existing_ids - provider_ids
        if not orphan_ids:
            logger.info("No orphaned quality attributes to remove")
            return 0

        logger.info(f"Removing {len(orphan_ids)} orphaned quality attribute(s): {sorted(orphan_ids)}")
        return await self.mongodb.delete_quality_attributes(list(orphan_ids))

    async def perform_full_sync(self) -> dict:
        """
        Performs a full synchronization of both tactics and quality attributes.
        Returns statistics about the sync operation.
        """
        logger.info("Starting full synchronization with semantic_model_provider...")

        tactics_created = await self.sync_tactics()
        qas_created = await self.sync_quality_attributes()

        # Remove complementary data for tactics/QAs that were dropped or renamed
        # in the model (e.g. a fixed typo leaves the old ID orphaned).
        tactics_deleted = await self.prune_tactics()
        qas_deleted = await self.prune_quality_attributes()

        result = {
            "tactics_created": tactics_created,
            "quality_attributes_created": qas_created,
            "total_created": tactics_created + qas_created,
            "tactics_deleted": tactics_deleted,
            "quality_attributes_deleted": qas_deleted,
            "total_deleted": tactics_deleted + qas_deleted
        }

        logger.info(f"Full synchronization complete: {result}")
        return result
