from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from score_csv_provider.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to MongoDB client (set by main.py)
mongodb_client = None


def set_mongodb_client(client):
    """Sets the MongoDB client instance for health checks"""
    global mongodb_client
    mongodb_client = client


@router.get(
    "/health",
    response_model=None,
    responses={
        200: {
            "description": "Service is healthy and operational",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {
                                "timestamp": "2026-02-17T14:00:00Z",
                                "service": "score-csv-provider"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "mongodb": "connected"
                                }
                            ]
                        }
                    }
                }
            }
        },
        503: {
            "description": "Service is unhealthy",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {
                                "timestamp": "2026-02-17T14:00:00Z",
                                "service": "score-csv-provider"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "mongodb": "not_connected"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Score CSV Provider service and MongoDB connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and MongoDB is connected
        503: Service is unhealthy (MongoDB not reachable)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if mongodb_client is None:
        logger.error("Health check failed: MongoDB client not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="score-csv-provider")
        health_status = HealthStatus(status="unhealthy", mongodb="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check MongoDB connectivity
    is_connected = mongodb_client.is_connected
    
    metadata = HealthMetadata(timestamp=timestamp, service="score-csv-provider")
    
    if is_connected:
        health_status = HealthStatus(status="ok", mongodb="connected")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
    else:
        logger.warning("Health check failed: MongoDB not connected")
        health_status = HealthStatus(status="unhealthy", mongodb="not_connected")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
