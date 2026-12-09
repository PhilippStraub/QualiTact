from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from semantic_model_provider.models import HealthCheckResponse, HealthData, HealthMetadata, HealthStatus

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to Fuseki client (set by main.py)
fuseki_client = None


def set_fuseki_client(client):
    """Sets the Fuseki client instance for health checks"""
    global fuseki_client
    fuseki_client = client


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
                                "timestamp": "2026-02-16T14:00:00Z",
                                "service": "semantic-model-provider"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "fuseki": "connected"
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
                                "timestamp": "2026-02-16T14:00:00Z",
                                "service": "semantic-model-provider"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "fuseki": "not_connected"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Semantic Model Provider service and Fuseki connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and Fuseki is connected
        503: Service is unhealthy (Fuseki not reachable)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if fuseki_client is None:
        logger.error("Health check failed: Fuseki client not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-provider")
        health_status = HealthStatus(status="unhealthy", fuseki="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check Fuseki connectivity
    is_connected = await fuseki_client.check_health()
    
    metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-provider")
    
    if is_connected:
        health_status = HealthStatus(status="ok", fuseki="connected")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
    else:
        logger.warning("Health check failed: Fuseki not connected")
        health_status = HealthStatus(status="unhealthy", fuseki="not_connected")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
