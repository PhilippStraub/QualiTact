import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import PyMongoError

from complementary_data_receptor.config import (
    MONGODB_URL,
    MONGODB_DATABASE,
    TACTICS_COLLECTION,
    QUALITY_ATTRIBUTES_COLLECTION
)
from complementary_data_receptor.models import TacticExample

logger = logging.getLogger(__name__)


class MongoDBClient:
    """MongoDB client for managing tactics and quality attributes"""
    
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
            
            # Create indexes
            await self._create_indexes()
            
        except Exception as e:
            self.is_connected = False
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
    
    async def _create_indexes(self):
        """Creates indexes for collections"""
        try:
            # _id is automatically indexed and unique, no need to create additional index
            # Just ensure collections exist
            await self.tactics_collection.find_one({})
            await self.qa_collection.find_one({})
            
            logger.info("MongoDB collections initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize collections: {e}")
    
    async def close(self):
        """Closes MongoDB connection"""
        if self.client:
            self.client.close()
            self.is_connected = False
            logger.info("MongoDB connection closed")
    
    # Tactics Methods
    
    async def get_all_tactic_ids(self) -> List[str]:
        """Returns all tactic IDs from MongoDB"""
        try:
            cursor = self.tactics_collection.find({}, {"_id": 1})
            return [doc["_id"] async for doc in cursor]
        except PyMongoError as e:
            logger.error(f"Error retrieving tactic IDs: {e}")
            raise
    
    async def create_tactic(self, tactic_id: str, name: str) -> bool:
        """Creates a new tactic document"""
        try:
            current_time = datetime.now(timezone.utc).isoformat()
            doc = {
                "_id": tactic_id,
                "name": name,
                "definition": None,
                "definitionReferences": [],  # Empty list instead of None
                "plantUML": None,
                "examples": [],
                "lastSyncedAt": current_time
            }
            await self.tactics_collection.insert_one(doc)
            logger.info(f"Created new tactic: {tactic_id}")
            return True
        except PyMongoError as e:
            logger.error(f"Error creating tactic {tactic_id}: {e}")
            return False
    
    async def get_tactic(self, tactic_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a tactic by ID"""
        try:
            return await self.tactics_collection.find_one({"_id": tactic_id})
        except PyMongoError as e:
            logger.error(f"Error retrieving tactic {tactic_id}: {e}")
            return None
    
    async def update_tactic_definition(
        self,
        tactic_id: str,
        name: Optional[str] = None,
        definition: Optional[str] = None,
        definition_references: Optional[List[str]] = None,
        plant_uml: Optional[str] = None
    ) -> bool:
        """Updates tactic definition fields"""
        try:
            update_fields = {}
            if name is not None:
                update_fields["name"] = name
            if definition is not None:
                update_fields["definition"] = definition
            if definition_references is not None:
                update_fields["definitionReferences"] = definition_references
            if plant_uml is not None:
                update_fields["plantUML"] = plant_uml
            
            if not update_fields:
                return True  # Nothing to update
            
            result = await self.tactics_collection.update_one(
                {"_id": tactic_id},
                {"$set": update_fields}
            )
            
            if result.matched_count == 0:
                logger.warning(f"Tactic {tactic_id} not found for update")
                return False
            
            logger.info(f"Updated tactic definition: {tactic_id}")
            return True
            
        except PyMongoError as e:
            logger.error(f"Error updating tactic {tactic_id}: {e}")
            return False
    
    async def add_tactic_example(
        self,
        tactic_id: str,
        title: Optional[str] = None,
        language: Optional[str] = None,
        code: Optional[str] = None
    ) -> Optional[str]:
        """Adds a new example to a tactic and returns the generated example ID"""
        try:
            from bson import ObjectId
            
            current_time = datetime.now(timezone.utc).isoformat()
            
            # Generate unique ID using MongoDB ObjectId
            example_id = str(ObjectId())
            
            example = {
                "id": example_id,
                "title": title,
                "language": language,
                "code": code,
                "createdAt": current_time,
                "lastEditedAt": current_time
            }
            
            result = await self.tactics_collection.update_one(
                {"_id": tactic_id},
                {"$push": {"examples": example}}
            )
            
            if result.matched_count == 0:
                logger.warning(f"Tactic {tactic_id} not found")
                return None
            
            logger.info(f"Added example {example_id} to tactic {tactic_id}")
            return example_id
            
        except PyMongoError as e:
            logger.error(f"Error adding example to tactic {tactic_id}: {e}")
            return None
    
    async def update_tactic_example(
        self,
        tactic_id: str,
        example_id: str,
        title: Optional[str] = None,
        language: Optional[str] = None,
        code: Optional[str] = None
    ) -> bool:
        """Updates an existing example in a tactic"""
        try:
            update_fields = {}
            if title is not None:
                update_fields["examples.$.title"] = title
            if language is not None:
                update_fields["examples.$.language"] = language
            if code is not None:
                update_fields["examples.$.code"] = code
            
            if update_fields:
                current_time = datetime.now(timezone.utc).isoformat()
                update_fields["examples.$.lastEditedAt"] = current_time
                
                result = await self.tactics_collection.update_one(
                    {"_id": tactic_id, "examples.id": example_id},
                    {"$set": update_fields}
                )
                
                if result.matched_count == 0:
                    logger.warning(f"Example {example_id} not found in tactic {tactic_id}")
                    return False
                
                logger.info(f"Updated example {example_id} in tactic {tactic_id}")
                return True
            
            return True  # Nothing to update
            
        except PyMongoError as e:
            logger.error(f"Error updating example in tactic {tactic_id}: {e}")
            return False
    
    async def delete_tactic_example(self, tactic_id: str, example_id: str) -> bool:
        """Deletes an example from a tactic"""
        try:
            result = await self.tactics_collection.update_one(
                {"_id": tactic_id},
                {"$pull": {"examples": {"id": example_id}}}
            )
            
            if result.matched_count == 0:
                logger.warning(f"Tactic {tactic_id} not found")
                return False
            
            if result.modified_count == 0:
                logger.warning(f"Example {example_id} not found in tactic {tactic_id}")
                return False
            
            logger.info(f"Deleted example {example_id} from tactic {tactic_id}")
            return True

        except PyMongoError as e:
            logger.error(f"Error deleting example from tactic {tactic_id}: {e}")
            return False

    async def delete_tactics(self, tactic_ids: List[str]) -> int:
        """
        Deletes the given tactic documents (e.g. orphans no longer in the model).
        Returns the number of documents actually deleted.
        """
        if not tactic_ids:
            return 0
        try:
            result = await self.tactics_collection.delete_many(
                {"_id": {"$in": tactic_ids}}
            )
            logger.info(f"Deleted {result.deleted_count} orphaned tactic(s): {tactic_ids}")
            return result.deleted_count
        except PyMongoError as e:
            logger.error(f"Error deleting tactics {tactic_ids}: {e}")
            return 0

    # Quality Attributes Methods
    
    async def get_all_qa_ids(self) -> List[str]:
        """Returns all quality attribute IDs from MongoDB"""
        try:
            cursor = self.qa_collection.find({}, {"_id": 1})
            return [doc["_id"] async for doc in cursor]
        except PyMongoError as e:
            logger.error(f"Error retrieving QA IDs: {e}")
            raise
    
    async def create_quality_attribute(self, qa_id: str, name: str) -> bool:
        """Creates a new quality attribute document"""
        try:
            current_time = datetime.now(timezone.utc).isoformat()
            doc = {
                "_id": qa_id,
                "name": name,
                "definition": None,
                "definitionReferences": [],  # Empty list instead of None
                "lastSyncedAt": current_time
            }
            await self.qa_collection.insert_one(doc)
            logger.info(f"Created new quality attribute: {qa_id}")
            return True
        except PyMongoError as e:
            logger.error(f"Error creating quality attribute {qa_id}: {e}")
            return False
    
    async def get_quality_attribute(self, qa_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a quality attribute by ID"""
        try:
            return await self.qa_collection.find_one({"_id": qa_id})
        except PyMongoError as e:
            logger.error(f"Error retrieving quality attribute {qa_id}: {e}")
            return None
    
    async def update_quality_attribute_definition(
        self,
        qa_id: str,
        name: Optional[str] = None,
        definition: Optional[str] = None,
        definition_references: Optional[List[str]] = None
    ) -> bool:
        """Updates quality attribute definition fields"""
        try:
            update_fields = {}
            if name is not None:
                update_fields["name"] = name
            if definition is not None:
                update_fields["definition"] = definition
            if definition_references is not None:
                update_fields["definitionReferences"] = definition_references
            
            if not update_fields:
                return True  # Nothing to update
            
            result = await self.qa_collection.update_one(
                {"_id": qa_id},
                {"$set": update_fields}
            )
            
            if result.matched_count == 0:
                logger.warning(f"Quality attribute {qa_id} not found for update")
                return False
            
            logger.info(f"Updated quality attribute definition: {qa_id}")
            return True

        except PyMongoError as e:
            logger.error(f"Error updating quality attribute {qa_id}: {e}")
            return False

    async def delete_quality_attributes(self, qa_ids: List[str]) -> int:
        """
        Deletes the given quality attribute documents (e.g. orphans no longer in
        the model). Returns the number of documents actually deleted.
        """
        if not qa_ids:
            return 0
        try:
            result = await self.qa_collection.delete_many(
                {"_id": {"$in": qa_ids}}
            )
            logger.info(f"Deleted {result.deleted_count} orphaned quality attribute(s): {qa_ids}")
            return result.deleted_count
        except PyMongoError as e:
            logger.error(f"Error deleting quality attributes {qa_ids}: {e}")
            return 0

    # Import Methods
    
    async def replace_tactic_complementary_data(
        self,
        tactic_id: str,
        name: Optional[str] = None,
        definition: Optional[str] = None,
        definition_references: Optional[List[str]] = None,
        plant_uml: Optional[str] = None,
        examples_data: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """
        Replaces all complementary data fields for a tactic.
        Generates new IDs for all examples with current timestamps.
        """
        try:
            from bson import ObjectId
            
            current_time = datetime.now(timezone.utc).isoformat()
            
            # Prepare examples with new IDs and timestamps
            examples = []
            if examples_data:
                for example_data in examples_data:
                    example = {
                        "id": str(ObjectId()),  # Generate new ID
                        "title": example_data.get("title"),
                        "language": example_data.get("language"),
                        "code": example_data.get("code"),
                        "createdAt": current_time,  # Set to import time
                        "lastEditedAt": current_time  # Set to import time
                    }
                    examples.append(example)
            
            # Prepare update document
            update_doc = {
                "name": name,
                "definition": definition,
                "definitionReferences": definition_references if definition_references is not None else [],
                "plantUML": plant_uml,
                "examples": examples,
                "lastSyncedAt": current_time
            }
            
            result = await self.tactics_collection.update_one(
                {"_id": tactic_id},
                {"$set": update_doc}
            )
            
            if result.matched_count == 0:
                logger.warning(f"Tactic {tactic_id} not found for replacement")
                return False
            
            logger.info(f"Replaced complementary data for tactic {tactic_id}")
            return True
            
        except PyMongoError as e:
            logger.error(f"Error replacing tactic data {tactic_id}: {e}")
            return False
    
    async def replace_quality_attribute_complementary_data(
        self,
        qa_id: str,
        name: Optional[str] = None,
        definition: Optional[str] = None,
        definition_references: Optional[List[str]] = None
    ) -> bool:
        """Replaces all complementary data fields for a quality attribute"""
        try:
            current_time = datetime.now(timezone.utc).isoformat()
            
            # Prepare update document
            update_doc = {
                "name": name,
                "definition": definition,
                "definitionReferences": definition_references if definition_references is not None else [],
                "lastSyncedAt": current_time
            }
            
            result = await self.qa_collection.update_one(
                {"_id": qa_id},
                {"$set": update_doc}
            )
            
            if result.matched_count == 0:
                logger.warning(f"Quality attribute {qa_id} not found for replacement")
                return False
            
            logger.info(f"Replaced complementary data for quality attribute {qa_id}")
            return True
            
        except PyMongoError as e:
            logger.error(f"Error replacing quality attribute data {qa_id}: {e}")
            return False
