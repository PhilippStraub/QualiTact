from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from semantic_model_aggregator.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to aggregator (set by main.py)
aggregator_instance = None


def set_aggregator(aggregator):
    """Sets the aggregator instance for health checks"""
    global aggregator_instance
    aggregator_instance = aggregator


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
                                "service": "semantic-model-aggregator"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "rabbitmq": "connected",
                                    "aggregator": "initialized"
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
                                "service": "semantic-model-aggregator"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "rabbitmq": "not_connected",
                                    "aggregator": "not_initialized"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Semantic Model Aggregator service and RabbitMQ connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and RabbitMQ is connected
        503: Service is unhealthy (RabbitMQ not reachable or aggregator not initialized)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if aggregator_instance is None:
        logger.error("Health check failed: Aggregator not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-aggregator")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unknown", aggregator="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check RabbitMQ connectivity
    metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-aggregator")
    
    if aggregator_instance.connection is None:
        logger.warning("Health check failed: RabbitMQ not connected")
        health_status = HealthStatus(status="unhealthy", rabbitmq="not_connected", aggregator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif aggregator_instance.connection.is_closed:
        logger.warning("Health check failed: RabbitMQ connection closed")
        health_status = HealthStatus(status="unhealthy", rabbitmq="connection_closed", aggregator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif not aggregator_instance.is_healthy:
        logger.warning("Health check failed: RabbitMQ unhealthy")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unhealthy", aggregator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    else:
        health_status = HealthStatus(status="ok", rabbitmq="connected", aggregator="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
