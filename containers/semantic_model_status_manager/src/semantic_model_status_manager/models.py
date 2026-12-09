from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Literal
from datetime import datetime


# ===== Health Check Models =====
class HealthMetadata(BaseModel):
    """Metadata for health check response"""
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    """Health status information"""
    status: str
    rabbitmq: str
    consumer: str


class HealthData(BaseModel):
    """Data container for health response"""
    metadata: HealthMetadata
    health: List[HealthStatus]


class HealthCheckResponse(BaseModel):
    """Response wrapper for /health endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: HealthData


# ===== Status Event Models =====
class StatusEvent(BaseModel):
    """Einzelnes Status-Event von einem Service"""
    update_id: str = Field(..., description="Unique update identifier")
    timestamp: datetime = Field(..., description="Event timestamp")
    event_type: Literal["PROCESSING", "COMPLETED", "ERROR"] = Field(..., description="Type of event")
    service_name: str = Field(..., description="Name of the service that generated the event")
    metadata: Optional[dict] = Field(None, description="Optional metadata (e.g., error_details)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "update_id": "xyz123",
                "timestamp": "2026-02-11T10:30:00Z",
                "event_type": "PROCESSING",
                "service_name": "semantic_model_data_receptor",
                "metadata": None
            }
        }


class EventSummary(BaseModel):
    """Zusammenfassung eines Events für die API-Response"""
    timestamp: datetime = Field(..., description="Event timestamp")
    event_type: Literal["PROCESSING", "COMPLETED", "ERROR"] = Field(..., description="Type of event")
    service: str = Field(..., description="Service name")
    error_details: Optional[str] = Field(None, description="Error details if event_type is ERROR")


class StatusResponse(BaseModel):
    """Response für GET /model/update/status?update_id={id}"""
    update_id: str = Field(..., description="The update identifier")
    overall_status: Literal["processing", "completed", "failed"] = Field(..., description="Overall status of the update")
    initiated_at: datetime = Field(..., description="Timestamp of first event")
    last_updated: datetime = Field(..., description="Timestamp of last event")
    current_service: Optional[str] = Field(None, description="Name of the currently processing service")
    events: List[EventSummary] = Field(..., description="List of all events for this update")
    has_errors: bool = Field(..., description="Whether any errors occurred")
    error_details: Optional[str] = Field(None, description="Details of the first error if any")
    is_db_written: bool = Field(..., description="Whether data has been written to database")
    
    class Config:
        json_schema_extra = {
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
