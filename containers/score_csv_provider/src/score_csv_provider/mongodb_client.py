import logging
import base64
from typing import Optional, List, Dict
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from pymongo.errors import PyMongoError

from score_csv_provider.config import MONGODB_URL, MONGODB_DATABASE, GRIDFS_COLLECTION_ID

logger = logging.getLogger(__name__)


class MongoDBClient:
    """MongoDB client for retrieving CSV files from GridFS"""
    
    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.db = None
        self.fs: Optional[AsyncIOMotorGridFSBucket] = None
        self.is_connected = False
        
    async def connect(self):
        """Establishes connection to MongoDB"""
        try:
            logger.info(f"Connecting to MongoDB: {MONGODB_URL}")
            self.client = AsyncIOMotorClient(MONGODB_URL)
            self.db = self.client[MONGODB_DATABASE]
            self.fs = AsyncIOMotorGridFSBucket(self.db)
            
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
    
    async def get_latest_update_id(self) -> Optional[str]:
        """
        Retrieves the latest update_id from GridFS files.
        Returns None if no files are found.
        """
        try:
            # Find the most recent file by upload date
            cursor = self.fs.find({
                "metadata.collection_id": GRIDFS_COLLECTION_ID
            }).sort("uploadDate", -1).limit(1)
            
            async for grid_file in cursor:
                update_id = grid_file.metadata.get('update_id')
                logger.info(f"Latest update_id found: {update_id}")
                return update_id
            
            logger.warning("No files found in GridFS")
            return None
            
        except PyMongoError as e:
            logger.error(f"Error retrieving latest update_id: {e}")
            raise
    
    async def get_csv_files_by_update_id(self, update_id: str) -> List[Dict[str, str]]:
        """
        Retrieves all CSV files for a specific update_id from GridFS.
        
        Args:
            update_id: Update ID to filter files
            
        Returns:
            List of dictionaries with 'filename' and 'content' (base64-encoded)
        """
        try:
            files = []
            
            # Find all files matching the update_id
            cursor = self.fs.find({
                "metadata.collection_id": GRIDFS_COLLECTION_ID,
                "metadata.update_id": update_id
            })
            
            async for grid_file in cursor:
                # Read file content using open_download_stream
                stream = await self.fs.open_download_stream(grid_file._id)
                csv_data = await stream.read()
                
                # Encode to base64
                content_base64 = base64.b64encode(csv_data).decode('utf-8')
                
                files.append({
                    "filename": grid_file.filename,
                    "content": content_base64
                })
                
                logger.debug(f"Retrieved file: {grid_file.filename} (size: {len(csv_data)} bytes)")
            
            logger.info(f"Retrieved {len(files)} file(s) for update_id: {update_id}")
            return files
            
        except PyMongoError as e:
            logger.error(f"Error retrieving CSV files: {e}")
            raise
    
    async def get_latest_csv_files(self) -> tuple[Optional[str], List[Dict[str, str]]]:
        """
        Retrieves the latest CSV files from GridFS.
        
        Returns:
            Tuple of (update_id, list of files)
            Returns (None, []) if no files are found
        """
        try:
            # Get latest update_id
            update_id = await self.get_latest_update_id()
            
            if not update_id:
                logger.warning("No update_id found, returning empty result")
                return None, []
            
            # Get all files for that update_id
            files = await self.get_csv_files_by_update_id(update_id)
            
            return update_id, files
            
        except Exception as e:
            logger.error(f"Error retrieving latest CSV files: {e}")
            raise
