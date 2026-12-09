from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from score_csv_provider.models import (
    ModelCSVResponse,
    VersionResponse,
    CSVFileItem,
    CSVMetadata,
    CSVData,
    VersionMetadata,
    VersionInfo,
    VersionData
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to MongoDB client (set by main.py)
mongodb_client = None


def set_mongodb_client(client):
    """Sets the MongoDB client instance for API routes"""
    global mongodb_client
    mongodb_client = client


@router.get(
    "/model/csv",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved CSV files",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {
                                "timestamp": "2026-02-17T14:00:00Z",
                                "model": "QualiTact",
                                "update_id": "12345"
                            },
                            "files": [
                                {
                                    "filename": "qaXtac_scores_12345.csv",
                                    "content": "dGFjdGljLHFhLHNjb3JlClQxLFExLDAuODU="
                                },
                                {
                                    "filename": "tacXtac_scores_12345.csv",
                                    "content": "dGFjdGljMSx0YWN0aWMyLHNjb3JlClQxLFQyLDAuNzI="
                                }
                            ]
                        }
                    }
                }
            }
        },
        404: {
            "description": "No CSV files found in database"
        },
        500: {
            "description": "Internal server error"
        }
    },
    summary="Get Latest CSV Files",
    description="Retrieves the latest CSV score files from MongoDB GridFS. Returns both qaXtac and tacXtac CSV files with base64-encoded content."
)
async def get_model_csv():
    """
    Retrieves the latest CSV files from GridFS.
    
    Returns:
        ModelCSVResponse with timestamp, model info, update_id and list of CSV files (base64-encoded)
    
    Raises:
        HTTPException 404: No files found in database
        HTTPException 500: Database error
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    try:
        if not mongodb_client or not mongodb_client.is_connected:
            logger.error("MongoDB client is not connected")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable"
            )
        
        # Get latest CSV files
        update_id, files = await mongodb_client.get_latest_csv_files()
        
        if not update_id or not files:
            logger.warning("No CSV files found in database")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No CSV files found in database"
            )
        
        # Convert to response model
        csv_files = [
            CSVFileItem(filename=f["filename"], content=f["content"])
            for f in files
        ]
        
        metadata = CSVMetadata(
            timestamp=timestamp,
            model="QualiTact",
            update_id=update_id
        )
        data = CSVData(metadata=metadata, files=csv_files)
        response = ModelCSVResponse(response=data)
        
        logger.info(f"Successfully retrieved {len(files)} CSV file(s) for update_id: {update_id}")
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving CSV files: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving CSV files: {str(e)}"
        )


@router.get(
    "/model/csv/version",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved version information",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {
                                "timestamp": "2026-02-17T14:00:00Z"
                            },
                            "version": {
                                "model": "QualiTact",
                                "update_id": "12345"
                            }
                        }
                    }
                }
            }
        },
        404: {
            "description": "No version information found"
        },
        500: {
            "description": "Internal server error"
        }
    },
    summary="Get Current Version",
    description="Retrieves the current update_id (version) of the CSV files stored in MongoDB GridFS."
)
async def get_model_csv_version():
    """
    Retrieves the current version (update_id) from GridFS.
    
    Returns:
        VersionResponse with timestamp and current update_id
    
    Raises:
        HTTPException 404: No version found
        HTTPException 500: Database error
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    try:
        if not mongodb_client or not mongodb_client.is_connected:
            logger.error("MongoDB client is not connected")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable"
            )
        
        # Get latest update_id
        update_id = await mongodb_client.get_latest_update_id()
        
        if not update_id:
            logger.warning("No version information found in database")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No version information found"
            )
        
        metadata = VersionMetadata(timestamp=timestamp)
        version_info = VersionInfo(model="QualiTact", update_id=update_id)
        data = VersionData(metadata=metadata, version=version_info)
        response = VersionResponse(response=data)
        
        logger.info(f"Current version: {update_id}")
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving version: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving version: {str(e)}"
        )
