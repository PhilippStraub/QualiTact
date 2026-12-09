from pydantic import BaseModel, ConfigDict
from typing import List


# ===== Health Check Models =====
class HealthMetadata(BaseModel):
    """Metadata for health check response"""
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    """Health status information"""
    status: str
    rabbitmq: str
    mongodb: str
    provider: str


class HealthData(BaseModel):
    """Data container for health response"""
    metadata: HealthMetadata
    health: List[HealthStatus]


class HealthCheckResponse(BaseModel):
    """Response wrapper for /health endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: HealthData
