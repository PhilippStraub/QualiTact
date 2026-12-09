import logging
from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import PyMongoError

from complementary_data_provider.config import (
    MONGODB_URL,
    MONGODB_DATABASE,
    TACTICS_COLLECTION,
    QUALITY_ATTRIBUTES_COLLECTION
)

logger = logging.getLogger(__name__)


def _normalize_definition_references(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalizes definitionReferences to always be a list of strings.
    Handles cases where it might be stored as list of ints or other types.
    """
    if "definitionReferences" in data:
        refs = data["definitionReferences"]
        if refs is None:
            # Keep None as is (will be excluded by exclude_none=True)
            pass
        elif isinstance(refs, list):
            if len(refs) == 0:
                # Empty list: keep it but will be excluded by exclude_none if needed
                pass
            else:
                # Convert all elements to strings
                data["definitionReferences"] = [str(ref) for ref in refs]
        else:
            # If it's not a list or None, make it None
            data["definitionReferences"] = None
    return data


class MongoDBClient:
    """MongoDB client for retrieving tactics and quality attributes"""
    
    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.db = None
        self.tactics_collection = None
        self.qa_collection = None
        self.is_connected = False
        
    async def connect(self):
        """Establishes connection to MongoDB"""
        try:
            logger.info(f"Connecting to MongoDB: {MONGODB_URL}")
            self.client = AsyncIOMotorClient(MONGODB_URL)
            self.db = self.client[MONGODB_DATABASE]
            self.tactics_collection = self.db[TACTICS_COLLECTION]
            self.qa_collection = self.db[QUALITY_ATTRIBUTES_COLLECTION]
            
            # Test connection
            await self.client.admin.command('ping')
            self.is_connected = True
            logger.info(f"Successfully connected to MongoDB database: {MONGODB_DATABASE}")
            
        except Exception as e:
            self.is_connected = False
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
    
    async def close(self):
        """Closes MongoDB connection"""
        if self.client:
            self.client.close()
            self.is_connected = False
            logger.info("MongoDB connection closed")
    
    async def check_health(self) -> bool:
        """Checks if MongoDB connection is healthy"""
        if not self.is_connected or not self.client:
            return False
        try:
            await self.client.admin.command('ping')
            return True
        except Exception as e:
            logger.error(f"MongoDB health check failed: {e}")
            return False
    
    # Tactics Methods
    
    async def get_tactics(
        self,
        tactic_ids: Optional[List[str]] = None,
        include_plant_uml: bool = True,
        include_examples: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Retrieves tactics from MongoDB
        
        Args:
            tactic_ids: Optional list of tactic IDs to filter by
            include_plant_uml: Whether to include plantUML field
            include_examples: Whether to include examples field
        
        Returns:
            List of tactic documents
        """
        try:
            # Build query
            query = {}
            if tactic_ids:
                query["_id"] = {"$in": tactic_ids}
            
            # Build projection
            projection = {
                "_id": 1,
                "name": 1,
                "definition": 1,
                "definitionReferences": 1
            }
            
            if include_plant_uml:
                projection["plantUML"] = 1
            
            if include_examples:
                projection["examples"] = 1
            
            cursor = self.tactics_collection.find(query, projection)
            tactics = []
            
            async for doc in cursor:
                # Convert _id to id
                tactic = {"id": doc.pop("_id")}
                tactic.update(doc)
                # Normalize definitionReferences to always be string list
                tactic = _normalize_definition_references(tactic)
                tactics.append(tactic)
            
            logger.info(f"Retrieved {len(tactics)} tactics from MongoDB")
            return tactics
            
        except PyMongoError as e:
            logger.error(f"Error retrieving tactics: {e}")
            raise
    
    async def get_tactic(self, tactic_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single tactic by ID"""
        try:
            doc = await self.tactics_collection.find_one({"_id": tactic_id})
            
            if not doc:
                return None
            
            # Convert _id to id
            tactic = {"id": doc.pop("_id")}
            tactic.update(doc)
            # Normalize definitionReferences to always be string list
            tactic = _normalize_definition_references(tactic)
            
            return tactic
            
        except PyMongoError as e:
            logger.error(f"Error retrieving tactic {tactic_id}: {e}")
            raise
    
    async def get_tactic_examples(self, tactic_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves examples for a specific tactic"""
        try:
            doc = await self.tactics_collection.find_one(
                {"_id": tactic_id},
                {"_id": 1, "examples": 1}
            )
            
            if not doc:
                return None
            
            return {
                "id": doc["_id"],
                "examples": doc.get("examples", [])
            }
            
        except PyMongoError as e:
            logger.error(f"Error retrieving tactic examples {tactic_id}: {e}")
            raise
    
    async def get_tactic_definition(self, tactic_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves definition for a specific tactic"""
        try:
            doc = await self.tactics_collection.find_one(
                {"_id": tactic_id},
                {"_id": 1, "name": 1, "definition": 1, "definitionReferences": 1}
            )
            
            if not doc:
                return None
            
            # Convert _id to id
            result = {"id": doc.pop("_id")}
            result.update(doc)
            # Normalize definitionReferences to always be string list
            result = _normalize_definition_references(result)
            
            return result
            
        except PyMongoError as e:
            logger.error(f"Error retrieving tactic definition {tactic_id}: {e}")
            raise
    
    # Quality Attributes Methods
    
    async def get_quality_attributes(
        self,
        qa_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieves quality attributes from MongoDB
        
        Args:
            qa_ids: Optional list of quality attribute IDs to filter by
        
        Returns:
            List of quality attribute documents
        """
        try:
            # Build query
            query = {}
            if qa_ids:
                query["_id"] = {"$in": qa_ids}
            
            # Projection
            projection = {
                "_id": 1,
                "name": 1,
                "definition": 1,
                "definitionReferences": 1
            }
            
            cursor = self.qa_collection.find(query, projection)
            qas = []
            
            async for doc in cursor:
                # Convert _id to id
                qa = {"id": doc.pop("_id")}
                qa.update(doc)
                # Normalize definitionReferences to always be string list
                qa = _normalize_definition_references(qa)
                qas.append(qa)
            
            logger.info(f"Retrieved {len(qas)} quality attributes from MongoDB")
            return qas
            
        except PyMongoError as e:
            logger.error(f"Error retrieving quality attributes: {e}")
            raise
    
    async def get_quality_attribute(self, qa_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single quality attribute by ID"""
        try:
            doc = await self.qa_collection.find_one({"_id": qa_id})
            
            if not doc:
                return None
            
            # Convert _id to id
            qa = {"id": doc.pop("_id")}
            qa.update(doc)
            # Normalize definitionReferences to always be string list
            qa = _normalize_definition_references(qa)
            
            return qa
            
        except PyMongoError as e:
            logger.error(f"Error retrieving quality attribute {qa_id}: {e}")
            raise
    
    async def get_quality_attribute_definition(self, qa_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves definition for a specific quality attribute"""
        try:
            doc = await self.qa_collection.find_one(
                {"_id": qa_id},
                {"_id": 1, "name": 1, "definition": 1, "definitionReferences": 1}
            )
            
            if not doc:
                return None
            
            # Convert _id to id
            result = {"id": doc.pop("_id")}
            result.update(doc)
            # Normalize definitionReferences to always be string list
            result = _normalize_definition_references(result)
            
            return result
            
        except PyMongoError as e:
            logger.error(f"Error retrieving quality attribute definition {qa_id}: {e}")
            raise
    
    # Export Methods
    
    async def get_all_tactics_full(self) -> List[Dict[str, Any]]:
        """Returns all tactic documents with all fields for export"""
        try:
            cursor = self.tactics_collection.find({})
            tactics = []
            async for doc in cursor:
                tactics.append(doc)
            logger.info(f"Retrieved {len(tactics)} tactics for export")
            return tactics
        except PyMongoError as e:
            logger.error(f"Error retrieving all tactics: {e}")
            raise
    
    async def get_all_quality_attributes_full(self) -> List[Dict[str, Any]]:
        """Returns all quality attribute documents with all fields for export"""
        try:
            cursor = self.qa_collection.find({})
            qas = []
            async for doc in cursor:
                qas.append(doc)
            logger.info(f"Retrieved {len(qas)} quality attributes for export")
            return qas
        except PyMongoError as e:
            logger.error(f"Error retrieving all quality attributes: {e}")
            raise
