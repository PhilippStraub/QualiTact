from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


# Health Check Models
class HealthMetadata(BaseModel):
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    status: str
    mongodb: str
    rabbitmq: str
    semantic_model_provider: str


class HealthData(BaseModel):
    metadata: HealthMetadata
    health: List[HealthStatus]


class HealthCheckResponse(BaseModel):
    response: HealthData


# Tactic Models
class TacticExample(BaseModel):
    id: str
    title: Optional[str] = None
    language: Optional[str] = None
    code: Optional[str] = None
    createdAt: Optional[str] = None
    lastEditedAt: Optional[str] = None


class TacticDefinitionUpdate(BaseModel):
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    plantUML: Optional[str] = None


class TacticExampleUpdate(BaseModel):
    title: Optional[str] = None
    language: Optional[str] = None
    code: Optional[str] = None


class TacticDocument(BaseModel):
    """MongoDB document model for tactics"""
    id: str = Field(alias="_id")
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    plantUML: Optional[str] = None
    examples: List[TacticExample] = []
    lastSyncedAt: str
    
    class Config:
        populate_by_name = True


# Quality Attribute Models
class QualityAttributeDefinitionUpdate(BaseModel):
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


class QualityAttributeDocument(BaseModel):
    """MongoDB document model for quality attributes"""
    id: str = Field(alias="_id")
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    lastSyncedAt: str
    
    class Config:
        populate_by_name = True


# Sync Models (from semantic_model_provider)
class TacticFromProvider(BaseModel):
    """Tactic model from semantic_model_provider API"""
    id: str
    name: str
    type: str


class QualityAttributeFromProvider(BaseModel):
    """Quality Attribute model from semantic_model_provider API"""
    id: str
    name: str


# API Response Models
class SuccessResponse(BaseModel):
    message: str
    id: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    details: Optional[str] = None


# Export/Import Models

class ExampleExport(BaseModel):
    """Example model for export/import
    
    For EXPORT (GET): All fields including id, createdAt, lastEditedAt are populated
    For IMPORT (POST): Only title, language, code are used; id/timestamps are regenerated
    """
    id: Optional[str] = Field(None, description="Example ID (auto-generated on import, ignore this field)")
    title: Optional[str] = Field(None, description="Example title")
    language: Optional[str] = Field(None, description="Programming language (e.g., 'Java', 'Python')")
    code: Optional[str] = Field(None, description="Code example text")
    createdAt: Optional[str] = Field(None, description="Creation timestamp (auto-generated on import)")
    lastEditedAt: Optional[str] = Field(None, description="Last edit timestamp (auto-generated on import)")


class TacticExport(BaseModel):
    """Tactic model for export/import
    
    Required field:
    - id: Tactic identifier (must match ID in semantic model)
    
    Optional fields (all can be None/empty):
    - name: Human-readable tactic name
    - definition: Textual definition of the tactic
    - definitionReferences: List of reference strings (e.g., ["Bass2021", "ISO25010"])
    - plantUML: PlantUML diagram code
    - examples: List of code examples
    """
    id: str = Field(..., description="Tactic ID (REQUIRED, must match semantic model ID)")
    name: Optional[str] = Field(None, description="Tactic name")
    definition: Optional[str] = Field(None, description="Tactic definition text")
    definitionReferences: Optional[List[str]] = Field(None, description="List of reference strings")
    plantUML: Optional[str] = Field(None, description="PlantUML diagram code")
    examples: List[ExampleExport] = Field(default_factory=list, description="List of code examples")


class QualityAttributeExport(BaseModel):
    """Quality Attribute model for export/import
    
    Required field:
    - id: Quality Attribute identifier (must match ID in semantic model)
    
    Optional fields (all can be None/empty):
    - name: Human-readable quality attribute name
    - definition: Textual definition of the quality attribute
    - definitionReferences: List of reference strings (e.g., ["Bass2021", "ISO25010"])
    """
    id: str = Field(..., description="Quality Attribute ID (REQUIRED, must match semantic model ID)")
    name: Optional[str] = Field(None, description="Quality Attribute name")
    definition: Optional[str] = Field(None, description="Quality Attribute definition text")
    definitionReferences: Optional[List[str]] = Field(None, description="List of reference strings")


class ExportStatistics(BaseModel):
    """Statistics for export data"""
    total_tactics: int
    total_quality_attributes: int
    total_examples: int


class ComplementaryDataExportMetadata(BaseModel):
    """Metadata for complementary data export"""
    timestamp: str
    version: str = "1.0"
    statistics: ExportStatistics


class ComplementaryDataExportData(BaseModel):
    """Data container for complementary data export"""
    metadata: ComplementaryDataExportMetadata
    tactics: List[TacticExport] = []
    quality_attributes: List[QualityAttributeExport] = Field(default=[], alias="quality-attributes")
    
    class Config:
        populate_by_name = True


class ComplementaryDataExportResponse(BaseModel):
    """Response model for GET /api/model/complementary-data (from provider)"""
    response: ComplementaryDataExportData


class ComplementaryDataImportData(BaseModel):
    """Data container for complementary data import (metadata is optional)"""
    metadata: Optional[ComplementaryDataExportMetadata] = None
    tactics: List[TacticExport] = []
    quality_attributes: List[QualityAttributeExport] = Field(default=[], alias="quality-attributes")
    
    class Config:
        populate_by_name = True


class ComplementaryDataImportRequest(BaseModel):
    """Request model for POST /api/model/complementary-data
    
    The request can be the full export response from provider, or a simplified version
    without metadata. Only tactics and quality-attributes data is required for import.
    """
    response: ComplementaryDataImportData


class ResourceImportStatistics(BaseModel):
    """Statistics for a single resource type during import"""
    in_import: int
    matched: int
    unmatched_in_import: List[str] = []
    not_in_import: List[str] = []


class ComplementaryDataImportResult(BaseModel):
    """Result model for POST /api/model/complementary-data"""
    message: str
    statistics: dict  # Dict with 'tactics' and 'quality_attributes' as ResourceImportStatistics
    updated_tactics: List[str] = []
    updated_quality_attributes: List[str] = []
