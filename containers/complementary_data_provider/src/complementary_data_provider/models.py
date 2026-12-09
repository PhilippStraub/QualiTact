from pydantic import BaseModel, Field
from typing import Optional, List


# Health Check Models
class HealthMetadata(BaseModel):
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    status: str
    mongodb: str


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


class Tactic(BaseModel):
    id: str
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    plantUML: Optional[str] = None
    examples: Optional[List[TacticExample]] = None


class TacticDefinition(BaseModel):
    id: str
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


class TacticExamples(BaseModel):
    id: str
    examples: List[TacticExample]


# Quality Attribute Models
class QualityAttribute(BaseModel):
    id: str
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


class QualityAttributeDefinition(BaseModel):
    id: str
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


# Response Models
class TacticsMetadata(BaseModel):
    timestamp: str


class TacticsResponse(BaseModel):
    response: "TacticsData"


class TacticsData(BaseModel):
    metadata: TacticsMetadata
    tactics: List[Tactic]


class TacticResponse(BaseModel):
    response: "TacticData"


class TacticData(BaseModel):
    metadata: TacticsMetadata
    tactic: Tactic


class TacticDefinitionResponse(BaseModel):
    response: "TacticDefinitionData"


class TacticDefinitionData(BaseModel):
    metadata: TacticsMetadata
    tactic: TacticDefinition


class TacticExamplesResponse(BaseModel):
    response: "TacticExamplesData"


class TacticExamplesData(BaseModel):
    metadata: TacticsMetadata
    tactic: TacticExamples


class QualityAttributesMetadata(BaseModel):
    timestamp: str


class QualityAttributesResponse(BaseModel):
    response: "QualityAttributesData"


class QualityAttributesData(BaseModel):
    metadata: QualityAttributesMetadata
    quality_attributes: List[QualityAttribute] = Field(alias="quality-attributes")
    
    class Config:
        populate_by_name = True


class QualityAttributeResponse(BaseModel):
    response: "QualityAttributeData"


class QualityAttributeData(BaseModel):
    metadata: QualityAttributesMetadata
    quality_attribute: QualityAttribute = Field(alias="quality-attribute")
    
    class Config:
        populate_by_name = True


class QualityAttributeDefinitionResponse(BaseModel):
    response: "QualityAttributeDefinitionData"


class QualityAttributeDefinitionData(BaseModel):
    metadata: QualityAttributesMetadata
    quality_attribute: QualityAttributeDefinition = Field(alias="quality-attribute")
    
    class Config:
        populate_by_name = True


# Error Models
class ErrorResponse(BaseModel):
    detail: str


# Export/Import Models

class ExampleExport(BaseModel):
    """Example model for export
    
    All fields are populated from MongoDB, including auto-generated timestamps.
    """
    id: Optional[str] = Field(None, description="Example ID (MongoDB ObjectId)")
    title: Optional[str] = Field(None, description="Example title")
    language: Optional[str] = Field(None, description="Programming language (e.g., 'Java', 'Python')")
    code: Optional[str] = Field(None, description="Code example text")
    createdAt: Optional[str] = Field(None, description="Creation timestamp (ISO format)")
    lastEditedAt: Optional[str] = Field(None, description="Last edit timestamp (ISO format)")


class TacticExport(BaseModel):
    """Tactic model for export
    
    All fields from MongoDB are returned, even if they are None/empty.
    Required field: id
    Optional fields: name, definition, definitionReferences, plantUML, examples
    """
    id: str = Field(..., description="Tactic ID from semantic model")
    name: Optional[str] = Field(None, description="Tactic name")
    definition: Optional[str] = Field(None, description="Tactic definition text (may be None/empty)")
    definitionReferences: Optional[List[str]] = Field(None, description="List of reference strings")
    plantUML: Optional[str] = Field(None, description="PlantUML diagram code")
    examples: List[ExampleExport] = Field(default_factory=list, description="List of code examples")


class QualityAttributeExport(BaseModel):
    """Quality Attribute model for export
    
    All fields from MongoDB are returned, even if they are None/empty.
    Required field: id
    Optional fields: name, definition, definitionReferences
    """
    id: str = Field(..., description="Quality Attribute ID from semantic model")
    name: Optional[str] = Field(None, description="Quality Attribute name")
    definition: Optional[str] = Field(None, description="Quality Attribute definition text (may be None/empty)")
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
    """Response model for GET /api/model/complementary-data"""
    response: ComplementaryDataExportData
