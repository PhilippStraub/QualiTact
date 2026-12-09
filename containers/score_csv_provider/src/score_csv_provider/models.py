from pydantic import BaseModel, Field, ConfigDict
from typing import List, Literal


# ===== Health Check Models =====
class HealthMetadata(BaseModel):
    """Metadata for health check response"""
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    """Health status information"""
    status: str
    mongodb: str


class HealthData(BaseModel):
    """Data container for health response"""
    metadata: HealthMetadata
    health: List[HealthStatus]


class HealthCheckResponse(BaseModel):
    """Response wrapper for /health endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: HealthData


# ===== CSV API Models =====
class CSVFileItem(BaseModel):
    """Single CSV file item"""
    filename: str = Field(..., description="CSV filename")
    content: str = Field(..., description="Base64-encoded CSV content")


class CSVMetadata(BaseModel):
    """Metadata for CSV response"""
    timestamp: str
    model: str
    update_id: str


class CSVData(BaseModel):
    """Data container for CSV response"""
    metadata: CSVMetadata
    files: List[CSVFileItem]


class ModelCSVResponse(BaseModel):
    """Response wrapper for /model/csv endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: CSVData


class VersionMetadata(BaseModel):
    """Metadata for version response"""
    timestamp: str


class VersionInfo(BaseModel):
    """Version information"""
    model: str
    update_id: str


class VersionData(BaseModel):
    """Data container for version response"""
    metadata: VersionMetadata
    version: VersionInfo


class VersionResponse(BaseModel):
    """Response wrapper for /model/csv/version endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: VersionData
