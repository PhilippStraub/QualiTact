from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from semantic_model_status_manager.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global references (set by main.py)
consumer_instance = None
aggregator_instance = None


def set_consumer(consumer):
    """Sets the consumer instance for health checks"""
    global consumer_instance
    consumer_instance = consumer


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
                                "service": "semantic-model-status-manager"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "rabbitmq": "connected",
                                    "consumer": "initialized"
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
                                "service": "semantic-model-status-manager"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "rabbitmq": "not_connected",
                                    "consumer": "not_initialized"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Semantic Model Status Manager service and RabbitMQ connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and RabbitMQ is connected
        503: Service is unhealthy (RabbitMQ not reachable or consumer not initialized)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if consumer_instance is None:
        logger.error("Health check failed: Consumer not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-status-manager")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unknown", consumer="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check RabbitMQ connectivity
    metadata = HealthMetadata(timestamp=timestamp, service="semantic-model-status-manager")
    
    if consumer_instance.connection is None:
        logger.warning("Health check failed: RabbitMQ not connected")
        health_status = HealthStatus(status="unhealthy", rabbitmq="not_connected", consumer="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif consumer_instance.connection.is_closed:
        logger.warning("Health check failed: RabbitMQ connection closed")
        health_status = HealthStatus(status="unhealthy", rabbitmq="connection_closed", consumer="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    else:
        health_status = HealthStatus(status="ok", rabbitmq="connected", consumer="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
