from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from score_csv_receptor.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to provider instance (set by main.py)
provider_instance = None


def set_provider(provider):
    """Sets the provider instance for health checks"""
    global provider_instance
    provider_instance = provider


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
                                "service": "score-csv-receptor"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "rabbitmq": "connected",
                                    "mongodb": "connected",
                                    "provider": "initialized"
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
                                "service": "score-csv-receptor"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "rabbitmq": "not_connected",
                                    "mongodb": "not_connected",
                                    "provider": "not_initialized"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Score CSV Receptor service, RabbitMQ and MongoDB connections"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy, RabbitMQ and MongoDB are connected
        503: Service is unhealthy (RabbitMQ or MongoDB not reachable, or provider not initialized)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if provider_instance is None:
        logger.error("Health check failed: Provider not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="score-csv-receptor")
        health_status = HealthStatus(
            status="unhealthy", 
            rabbitmq="unknown", 
            mongodb="unknown", 
            provider="not_initialized"
        )
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check RabbitMQ connectivity
    metadata = HealthMetadata(timestamp=timestamp, service="score-csv-receptor")
    
    rabbitmq_status = "unknown"
    mongodb_status = "unknown"
    is_healthy = True
    
    # Check RabbitMQ
    if provider_instance.connection is None:
        rabbitmq_status = "not_connected"
        is_healthy = False
    elif provider_instance.connection.is_closed:
        rabbitmq_status = "connection_closed"
        is_healthy = False
    else:
        rabbitmq_status = "connected"
    
    # Check MongoDB
    if not provider_instance.mongodb.is_connected:
        mongodb_status = "not_connected"
        is_healthy = False
    else:
        mongodb_status = "connected"
    
    if is_healthy:
        health_status = HealthStatus(
            status="ok", 
            rabbitmq=rabbitmq_status, 
            mongodb=mongodb_status, 
            provider="initialized"
        )
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
    else:
        logger.warning(f"Health check failed: rabbitmq={rabbitmq_status}, mongodb={mongodb_status}")
        health_status = HealthStatus(
            status="unhealthy", 
            rabbitmq=rabbitmq_status, 
            mongodb=mongodb_status, 
            provider="initialized"
        )
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
