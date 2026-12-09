import logging
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from semantic_model_data_receptor.config import EXPECTED_FILES

logger = logging.getLogger(__name__)

router = APIRouter()

# Global reference to dispatcher (set by main.py)
dispatcher_instance = None


class UpdateResponse(BaseModel):
    """Response model for successful update"""
    status: str = Field(..., description="Status of the update")
    update_id: str = Field(..., description="The update ID that was processed")
    message: str = Field(..., description="Success message")
    queues_published: list[str] = Field(..., description="List of queues the data was published to")


class ErrorResponse(BaseModel):
    """Response model for errors"""
    status: str = Field(default="error", description="Status indicator")
    error: str = Field(..., description="Error message")
    detail: Optional[str] = Field(None, description="Additional error details")


def set_dispatcher(dispatcher):
    """Sets the dispatcher instance for the API"""
    global dispatcher_instance
    dispatcher_instance = dispatcher


@router.post(
    "/model/update",
    response_model=UpdateResponse,
    responses={
        200: {
            "description": "Update successfully dispatched to all queues",
            "model": UpdateResponse
        },
        400: {
            "description": "Bad request - missing or invalid files/parameters",
            "model": ErrorResponse
        },
        500: {
            "description": "Internal server error during dispatch",
            "model": ErrorResponse
        },
        503: {
            "description": "Service unavailable - dispatcher not ready",
            "model": ErrorResponse
        }
    },
    summary="Upload Model Update",
    description=(
        "Receives a semantic model update consisting of 4 Excel files and distributes them "
        "to the appropriate processing queues (foundation_data_queue, tacXtac_data_queue, "
        "qaXtac_data_queue) with the correct update_part headers."
    )
)
async def upload_model_update(
    update_id: str = Form(..., description="Unique identifier for this update"),
    qa_classification_file: UploadFile = File(
        ..., 
        description="Quality Attribute Classification Overview Excel file",
        alias="quality-attribute-classification-overview.xlsx"
    ),
    tactic_classification_file: UploadFile = File(
        ...,
        description="Tactic Classification Overview Excel file",
        alias="tactic-classification-overview.xlsx"
    ),
    qa_data_file: UploadFile = File(
        ...,
        description="Quality Attributes Data Excel file",
        alias="data-quality-attributes.xlsx"
    ),
    tactic_data_file: UploadFile = File(
        ...,
        description="Tactics Data Excel file",
        alias="data-tactics.xlsx"
    )
):
    """
    Receives model update files and distributes them to processing queues.
    
    The files are distributed as follows:
    - foundation_data_queue: qa_classification + tactic_classification (update_part=1)
    - tacXtac_data_queue: tactic_data (update_part=2)
    - qaXtac_data_queue: qa_data + tactic_data (update_part=3)
    
    Returns 200 OK only if all messages were successfully published to all queues.
    """
    logger.info(f"Received upload request for update_id: {update_id}")
    
    # Check if dispatcher is ready
    if dispatcher_instance is None:
        logger.error("Dispatcher not initialized")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dispatcher service not initialized"
        )
    
    if not dispatcher_instance.is_healthy:
        logger.error("Dispatcher not connected to RabbitMQ")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dispatcher not connected to RabbitMQ. Check service health."
        )
    
    # Validate update_id
    if not update_id or not update_id.strip():
        logger.error("Empty update_id provided")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="update_id cannot be empty"
        )
    
    update_id = update_id.strip()
    
    # Validate file extensions
    files_to_validate = {
        "quality-attribute-classification-overview.xlsx": qa_classification_file,
        "tactic-classification-overview.xlsx": tactic_classification_file,
        "data-quality-attributes.xlsx": qa_data_file,
        "data-tactics.xlsx": tactic_data_file
    }
    
    for expected_name, upload_file in files_to_validate.items():
        if not upload_file.filename:
            logger.error(f"No filename provided for {expected_name}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No filename provided for {expected_name}"
            )
        
        if not upload_file.filename.endswith('.xlsx'):
            logger.error(f"Invalid file type for {upload_file.filename}, expected .xlsx")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File '{upload_file.filename}' must be an Excel file (.xlsx)"
            )
    
    # Read file contents
    try:
        logger.info(f"Reading uploaded files for update_id: {update_id}")
        files_content = {
            "quality-attribute-classification-overview.xlsx": await qa_classification_file.read(),
            "tactic-classification-overview.xlsx": await tactic_classification_file.read(),
            "data-quality-attributes.xlsx": await qa_data_file.read(),
            "data-tactics.xlsx": await tactic_data_file.read()
        }
        
        # Validate that files are not empty
        for filename, content in files_content.items():
            if not content or len(content) == 0:
                logger.error(f"Empty file uploaded: {filename}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"File '{filename}' is empty"
                )
        
        logger.info(
            f"Successfully read {len(files_content)} files for update_id: {update_id}, "
            f"total size: {sum(len(c) for c in files_content.values())} bytes"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reading uploaded files: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error reading uploaded files: {str(e)}"
        )
    
    # Publish PROCESSING status event (files validated, starting dispatch)
    try:
        await dispatcher_instance.status_publisher.publish("PROCESSING", update_id)
    except Exception as e:
        logger.warning(f"Failed to publish PROCESSING status event: {e}")
        # Continue anyway - status publishing should not block main flow
    
    # Dispatch to queues
    try:
        logger.info(f"Dispatching update {update_id} to queues...")
        await dispatcher_instance.dispatch_update(update_id, files_content)
        
        queues = [
            "foundation_data_queue",
            "tacXtac_data_queue",
            "qaXtac_data_queue"
        ]
        
        logger.info(f"Successfully dispatched update {update_id}")
        
        return UpdateResponse(
            status="success",
            update_id=update_id,
            message=f"Update {update_id} successfully dispatched to all processing queues",
            queues_published=queues
        )
        
    except ValueError as e:
        # Validation errors from dispatcher
        logger.error(f"Validation error dispatching update {update_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        # RabbitMQ or other errors
        logger.error(f"Error dispatching update {update_id}: {e}")
        logger.exception("Full traceback:")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to dispatch update to queues: {str(e)}"
        )
