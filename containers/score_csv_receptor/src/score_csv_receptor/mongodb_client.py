import logging
from datetime import datetime
from typing import Optional
import gridfs
import gridfs.errors
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from pymongo.errors import PyMongoError

from score_csv_receptor.config import MONGODB_URL, MONGODB_DATABASE

logger = logging.getLogger(__name__)


class MongoDBClient:
    """MongoDB client for GridFS operations"""
    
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
    
    async def delete_old_versions(self, update_id: str):
        """
        Deletes all CSV files that do NOT have the specified update_id,
        as well as any existing files WITH the same update_id (to prevent duplicates).
        This ensures only the latest version is kept and duplicates are prevented.
        """
        try:
            deleted_count = 0
            
            # First: Delete any existing files with the SAME update_id (prevents duplicates on re-send)
            cursor_same = self.fs.find({
                "metadata.collection_id": "qualitact_scores",
                "metadata.update_id": update_id
            })
            
            async for grid_file in cursor_same:
                await self.fs.delete(grid_file._id)
                deleted_count += 1
                logger.info(
                    f"Deleted existing file with same update_id: {grid_file.filename} "
                    f"(update_id: {update_id})"
                )
            
            # Second: Delete all files with different update_ids (keep only latest)
            cursor_old = self.fs.find({
                "metadata.collection_id": "qualitact_scores",
                "metadata.update_id": {"$ne": update_id}
            })
            
            async for grid_file in cursor_old:
                await self.fs.delete(grid_file._id)
                deleted_count += 1
                logger.info(
                    f"Deleted old file: {grid_file.filename} "
                    f"(update_id: {grid_file.metadata.get('update_id')})"
                )
            
            if deleted_count > 0:
                logger.info(f"Deleted {deleted_count} old CSV file(s) before storing update_id={update_id}")
            else:
                logger.debug(f"No old files to delete (current update_id: {update_id})")
                
        except PyMongoError as e:
            logger.error(f"Error deleting old versions: {e}")
            raise
    
    async def store_csv(
        self, 
        csv_data: bytes, 
        filename: str, 
        update_id: str, 
        update_part: int
    ) -> str:
        """
        Stores a CSV file in GridFS with metadata.
        
        Args:
            csv_data: CSV file content as bytes
            filename: Filename (e.g., qaXtac_scores_12345.csv)
            update_id: Update ID from message header
            update_part: Update part (2 or 3)
            
        Returns:
            GridFS file ID (str)
        """
        try:
            metadata = {
                "collection_id": "qualitact_scores",  # Fixed identifier for latest score retrieval
                "update_id": update_id,
                "update_part": update_part,
                "upload_timestamp": datetime.utcnow()
            }
            
            # Upload to GridFS
            file_id = await self.fs.upload_from_stream(
                filename,
                csv_data,
                metadata=metadata
            )
            
            logger.info(
                f"Stored CSV in GridFS: {filename} "
                f"(update_id: {update_id}, part: {update_part}, file_id: {file_id})"
            )
            
            return str(file_id)
            
        except PyMongoError as e:
            logger.error(f"Error storing CSV in GridFS: {e}")
            raise
    
    async def delete_files_by_update_id(self, update_id: str):
        """
        Deletes all files with the specified update_id.
        Used for rollback if storin
                "metadata.collection_id": "qualitact_scores",
                "metadata.update_id": update_id
            
        """
        try:
            cursor = self.fs.find({"metadata.update_id": update_id})
            deleted_count = 0
            
            async for grid_file in cursor:
                await self.fs.delete(grid_file._id)
                deleted_count += 1
                logger.warning(
                    f"Rollback: Deleted file {grid_file.filename} (update_id: {update_id})"
                )
            
            if deleted_count > 0:
                logger.warning(f"Rollback: Deleted {deleted_count} file(s) for update_id: {update_id}")
                
        except PyMongoError as e:
            logger.error(f"Error during rollback deletion: {e}")
            # Don't raise here, rollback is best-effort
    
    async def verify_both_files_exist(self, update_id: str, expected_parts: list) -> bool:
        """
        Verifies that both CSV files (parts 2 and 3) exist for the given update_id.
        
        Args:
            update_id: Update ID to verify
            expected_parts: List of expected update_parts [2, 3]
            
        Returns:
            True if both files exis
                "metadata.collection_id": "qualitact_scores",
                "metadata.update_id": update_id
            
        """
        try:
            found_parts = set()
            cursor = self.fs.find({"metadata.update_id": update_id})
            
            async for grid_file in cursor:
                update_part = grid_file.metadata.get("update_part")
                if update_part in expected_parts:
                    found_parts.add(update_part)
            
            return found_parts == set(expected_parts)
            
        except PyMongoError as e:
            logger.error(f"Error verifying files: {e}")
            return False
    
    # async def get_latest_csv_files(self) -> list:
    #     """
    #     Retrieves information about the latest CSV files stored in GridFS.
        
    #     Returns:
    #         List of dicts containing file information or empty list if no files found
    #     """
    #     try:
    #         # Find all qualitact_scores files, sorted by upload timestamp (newest first)
    #         cursor = self.fs.find(
    #             {"metadata.collection_id": "qualitact_scores"}
    #         ).sort("metadata.upload_timestamp", -1)
            
    #         files = []
    #         current_update_id = None
            
    #         async for grid_file in cursor:
    #             file_update_id = grid_file.metadata.get("update_id")
                
    #             # Only include files from the most recent update_id
    #             if current_update_id is None:
    #                 current_update_id = file_update_id
                
    #             if file_update_id == current_update_id:
    #                 files.append({
    #                     "file_id": str(grid_file._id),
    #                     "filename": grid_file.filename,
    #                     "update_id": file_update_id,
    #                     "update_part": grid_file.metadata.get("update_part"),
    #                     "upload_timestamp": grid_file.metadata.get("upload_timestamp"),
    #                     "size": grid_file.length
    #                 })
            
    #         return files
            
    #     except PyMongoError as e:
    #         logger.error(f"Error retrieving latest CSV files: {e}")
    #         return []
    
    # async def download_csv_by_filename(self, filename: str) -> bytes:
    #     """
    #     Downloads a CSV file from GridFS by filename.
        
    #     Args:
    #         filename: The filename to download
            
    #     Returns:
    #         CSV file content as bytes
    #     """
    #     try:
    #         grid_out = await self.fs.open_download_stream_by_name(filename)
    #         csv_data = await grid_out.read()
    #         logger.info(f"Downloaded file: {filename} ({len(csv_data)} bytes)")
    #         return csv_data
            
    #     except gridfs.errors.NoFile:
    #         logger.error(f"File not found: {filename}")
    #         raise
    #     except PyMongoError as e:
    #         logger.error(f"Error downloading file {filename}: {e}")
    #         raise
