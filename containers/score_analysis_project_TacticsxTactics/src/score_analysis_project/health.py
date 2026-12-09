from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import logging
from datetime import datetime, timezone

from score_analysis_project.models import (
    HealthCheckResponse, 
    HealthData, 
    HealthMetadata, 
    HealthStatus
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to analyzer (set by main.py)
analyzer_instance = None


def set_analyzer(analyzer):
    """Sets the analyzer instance for health checks"""
    global analyzer_instance
    analyzer_instance = analyzer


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
                                "service": "score-analysis-project-tacticsxTactics"
                            },
                            "health": [
                                {
                                    "status": "ok",
                                    "rabbitmq": "connected",
                                    "analyzer": "initialized"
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
                                "service": "score-analysis-project-tacticsxTactics"
                            },
                            "health": [
                                {
                                    "status": "unhealthy",
                                    "rabbitmq": "not_connected",
                                    "analyzer": "not_initialized"
                                }
                            ]
                        }
                    }
                }
            }
        }
    },
    summary="Health Check",
    description="Checks the status of the Score Analysis Project (Tactics x Tactics) service and RabbitMQ connection"
)
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        200: Service is healthy and RabbitMQ is connected
        503: Service is unhealthy (RabbitMQ not reachable or analyzer not initialized)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if analyzer_instance is None:
        logger.error("Health check failed: Analyzer not initialized")
        metadata = HealthMetadata(timestamp=timestamp, service="score-analysis-project-tacticsxTactics")
        health_status = HealthStatus(status="unhealthy", rabbitmq="unknown", analyzer="not_initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    
    # Check RabbitMQ connectivity
    metadata = HealthMetadata(timestamp=timestamp, service="score-analysis-project-tacticsxTactics")
    
    if analyzer_instance.connection is None:
        logger.warning("Health check failed: RabbitMQ not connected")
        health_status = HealthStatus(status="unhealthy", rabbitmq="not_connected", analyzer="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    elif analyzer_instance.connection.is_closed:
        logger.warning("Health check failed: RabbitMQ connection closed")
        health_status = HealthStatus(status="unhealthy", rabbitmq="connection_closed", analyzer="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=response.model_dump(by_alias=True)
        )
    else:
        health_status = HealthStatus(status="ok", rabbitmq="connected", analyzer="initialized")
        data = HealthData(metadata=metadata, health=[health_status])
        response = HealthCheckResponse(response=data)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=response.model_dump(by_alias=True)
        )
