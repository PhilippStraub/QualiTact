from fastapi import APIRouter, HTTPException, Query, status
from typing import Optional
import logging

from semantic_model_status_manager.models import StatusResponse

logger = logging.getLogger(__name__)

router = APIRouter()

# Globale Referenz zum Aggregator (wird von main.py gesetzt)
aggregator_instance = None


def set_aggregator(aggregator):
    """Sets the aggregator instance for API endpoints"""
    global aggregator_instance
    aggregator_instance = aggregator


@router.get(
    "/model/update/status",
    response_model=StatusResponse,
    responses={
        200: {
            "description": "Status successfully retrieved",
            "content": {
                "application/json": {
                    "example": {
                        "update_id": "xyz123",
                        "overall_status": "processing",
                        "initiated_at": "2026-02-11T10:30:00Z",
                        "last_updated": "2026-02-11T10:35:00Z",
                        "current_service": "foundational_semantic_model_generator",
                        "events": [
                            {
                                "timestamp": "2026-02-11T10:30:00Z",
                                "event_type": "PROCESSING",
                                "service": "semantic_model_data_receptor",
                                "error_details": None
                            }
                        ],
                        "has_errors": False,
                        "error_details": None,
                        "is_db_written": False
                    }
                }
            }
        },
        404: {
            "description": "Update ID not found in cache",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Update ID 'xyz123' not found in cache"
                    }
                }
            }
        }
    },
    summary="Get Update Status",
    description="Retrieves the current status of a semantic model update by update_id"
)
async def get_update_status(
    update_id: str = Query(..., description="Unique identifier for the update")
) -> StatusResponse:
    """
    Retrieves the status of a semantic model update.
    
    The endpoint returns detailed information about the update's progress including:
    - Overall status (processing, completed, failed)
    - Timeline (initiated_at, last_updated)
    - Current processing service
    - Complete event history
    - Error details if any
    - Database write status
    """
    if aggregator_instance is None:
        logger.error("Aggregator not initialized")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Status aggregator not initialized"
        )
    
    # Get status from aggregator
    status_response = aggregator_instance.get_status(update_id)
    
    if status_response is None:
        logger.info(f"Update ID not found: {update_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Update ID '{update_id}' not found in cache"
        )
    
    logger.info(
        f"Status retrieved for update_id={update_id}, "
        f"overall_status={status_response.overall_status}, "
        f"events={len(status_response.events)}"
    )
    
    return status_response
