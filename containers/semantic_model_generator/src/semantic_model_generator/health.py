from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from semantic_model_generator.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to generator (set by main.py)
generator_instance = None


def set_generator(generator):
    """Sets the generator instance for health checks"""
    global generator_instance
    generator_instance = generator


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
                                "service": "semantic-model-generator"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "rabbitmq": "connected",
                                    "generator": "initialized"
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
                                "service": "semantic-model-generator"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "rabbitmq": "not_connected",
                                    "generator": "not_initialized"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Semantic Model Generator service and RabbitMQ connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and RabbitMQ is connected
        503: Service is unhealthy (RabbitMQ not reachable or generator not initialized)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if generator_instance is None:
        logger.error("Health check failed: Generator not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-generator")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unknown", generator="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check RabbitMQ connectivity
    metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-generator")
    
    if generator_instance.connection is None:
        logger.warning("Health check failed: RabbitMQ not connected")
        health_status = HealthStatus(status="unhealthy", rabbitmq="not_connected", generator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif generator_instance.connection.is_closed:
        logger.warning("Health check failed: RabbitMQ connection closed")
        health_status = HealthStatus(status="unhealthy", rabbitmq="connection_closed", generator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif not generator_instance.is_healthy:
        logger.warning("Health check failed: RabbitMQ unhealthy")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unhealthy", generator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    else:
        health_status = HealthStatus(status="ok", rabbitmq="connected", generator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
