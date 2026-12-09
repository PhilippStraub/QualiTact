from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from semantic_model_data_receptor.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to dispatcher (set by main.py)
dispatcher_instance = None


def set_dispatcher(dispatcher):
    """Sets the dispatcher instance for health checks"""
    global dispatcher_instance
    dispatcher_instance = dispatcher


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
                                "service": "semantic-model-data-receptor"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "rabbitmq": "connected",
                                    "dispatcher": "initialized"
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
                                "service": "semantic-model-data-receptor"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "rabbitmq": "not_connected",
                                    "dispatcher": "not_initialized"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Semantic Model Data Receptor service and RabbitMQ connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and RabbitMQ is connected
        503: Service is unhealthy (RabbitMQ not reachable or dispatcher not initialized)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if dispatcher_instance is None:
        logger.error("Health check failed: Dispatcher not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-data-receptor")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unknown", dispatcher="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check RabbitMQ connectivity
    metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-data-receptor")
    
    if dispatcher_instance.connection is None:
        logger.warning("Health check failed: RabbitMQ not connected")
        health_status = HealthStatus(status="unhealthy", rabbitmq="not_connected", dispatcher="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif dispatcher_instance.connection.is_closed:
        logger.warning("Health check failed: RabbitMQ connection closed")
        health_status = HealthStatus(status="unhealthy", rabbitmq="connection_closed", dispatcher="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    else:
        health_status = HealthStatus(status="ok", rabbitmq="connected", dispatcher="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
