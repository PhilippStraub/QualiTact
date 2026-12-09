from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from complementary_data_receptor.models import HealthCheckResponse, HealthData, HealthMetadata, HealthStatus

logger = logging.getLogger(__name__)

router = APIRouter()

# Global references (set by main.py)
mongodb_client = None
rabbitmq_consumer = None
sync_service = None


def set_mongodb_client(client):
    """Sets the MongoDB client instance for health checks"""
    global mongodb_client
    mongodb_client = client


def set_rabbitmq_consumer(consumer):
    """Sets the RabbitMQ consumer instance for health checks"""
    global rabbitmq_consumer
    rabbitmq_consumer = consumer


def set_sync_service(service):
    """Sets the sync service instance for health checks"""
    global sync_service
    sync_service = service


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
                                "timestamp": "2026-02-17T10:00:00Z",
                                "service": "complementary-data-receptor"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "mongodb": "connected",
                                    "rabbitmq": "connected",
                                    "semantic_model_provider": "connected"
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
                                "timestamp": "2026-02-17T10:00:00Z",
                                "service": "complementary-data-receptor"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "mongodb": "not_connected",
                                    "rabbitmq": "not_connected",
                                    "semantic_model_provider": "not_connected"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of Complementary Data Receptor service and its dependencies"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and all dependencies are connected
        503: Service is unhealthy (one or more dependencies not reachable)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    # Check MongoDB
    mongodb_status = "not_initialized"
    if mongodb_client is not None:
        mongodb_status = "connected" if mongodb_client.is_connected else "not_connected"
    
    # Check RabbitMQ
    rabbitmq_status = "not_initialized"
    if rabbitmq_consumer is not None:
        rabbitmq_status = "connected" if rabbitmq_consumer.is_healthy else "not_connected"
    
    # Check semantic_model_provider
    provider_status = "not_initialized"
    if sync_service is not None:
        is_healthy = await sync_service.check_provider_health()
        provider_status = "connected" if is_healthy else "not_connected"
    
    # Determine overall status
    is_healthy = (
        mongodb_status == "connected" and
        rabbitmq_status == "connected" and
        provider_status == "connected"
    )
    
    metadata = HealthMetadata(timestamp=timestamp, service="complementary-data-receptor")
    
    if is_healthy:
        health_status = HealthStatus(
            status="ok",
            mongodb=mongodb_status,
            rabbitmq=rabbitmq_status,
            semantic_model_provider=provider_status
        )
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
    else:
        health_status = HealthStatus(
            status="unhealthy",
            mongodb=mongodb_status,
            rabbitmq=rabbitmq_status,
            semantic_model_provider=provider_status
        )
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
