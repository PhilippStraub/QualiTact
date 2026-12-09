from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional


# ===== Health Check Models (Legacy - kept for backward compatibility) =====
class HealthResponse(BaseModel):
    """Health check response model (legacy)"""
    status: str
    fuseki: str


# ===== Health Check Models (New Format) =====
class HealthMetadata(BaseModel):
    """Metadata for health check response"""
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    """Health status information"""
    status: str
    fuseki: str


class HealthData(BaseModel):
    """Data container for health response"""
    metadata: HealthMetadata
    health: List[HealthStatus]


class HealthCheckResponse(BaseModel):
    """Response wrapper for /health endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: HealthData


# ===== Model Response =====
class ModelMetadata(BaseModel):
    """Metadata for model response"""
    timestamp: str


class ModelData(BaseModel):
    """Data container for model response"""
    metadata: ModelMetadata
    model: str


class ModelResponse(BaseModel):
    """Response wrapper for /api/model endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: ModelData


class QualityAttributeItem(BaseModel):
    """Quality Attribute item"""
    id: str


class TacticItem(BaseModel):
    """Tactic item"""
    id: str
    type: str


class TacticRelation(BaseModel):
    """Tactic relation (affects/affectedBy)"""
    Tactic: str
    Type: str
    Definition: Optional[str] = None
    DefinitionReferences: Optional[List[str]] = None
    Score: Optional[float] = None


class RelevantTacticMetadata(BaseModel):
    """Metadata for relevant tactics response"""
    totalNumTactics: int
    timestamp: str


class RelevantTactic(BaseModel):
    """Relevant tactic with QA impacts and optional relations"""
    id: str
    type: str
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    QualityAttributes: List[str]
    Scores: List[float]
    Affects: Optional[List[TacticRelation]] = None
    AffectedBy: Optional[List[TacticRelation]] = None


class RelevantTacticsResponse(BaseModel):
    """Response model for /api/model/tactics/relevant"""
    metadata: RelevantTacticMetadata
    tactics: List[RelevantTactic]


# ===== Collection & Resource Response Models =====

class Metadata(BaseModel):
    """Common metadata for API responses"""
    timestamp: str


# Quality Attributes - Collection
class QualityAttributeCollectionItem(BaseModel):
    """Quality Attribute collection item (minimal data)"""
    id: str


class QualityAttributeCollectionData(BaseModel):
    """Data container for QA collection response"""
    model_config = ConfigDict(populate_by_name=True, by_alias=True)
    
    metadata: Metadata
    quality_attributes: List[QualityAttributeCollectionItem] = Field(serialization_alias="quality-attributes")


class QualityAttributeCollectionResponse(BaseModel):
    """Response wrapper for GET /quality-attributes (collection)"""
    model_config = ConfigDict(by_alias=True)
    
    response: QualityAttributeCollectionData


# Quality Attributes - Resource
class QualityAttributeResourceItem(BaseModel):
    """Quality Attribute resource item (with details)"""
    model_config = ConfigDict(exclude_none=True)
    
    id: str
    name: Optional[str] = None
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


class QualityAttributeResourceData(BaseModel):
    """Data container for QA resource response"""
    model_config = ConfigDict(populate_by_name=True, by_alias=True)
    
    metadata: Metadata
    quality_attributes: List[QualityAttributeResourceItem] = Field(serialization_alias="quality-attributes")


class QualityAttributeResourceResponse(BaseModel):
    """Response wrapper for GET /quality-attributes?qa=X (resource)"""
    model_config = ConfigDict(by_alias=True, exclude_none=True)
    
    response: QualityAttributeResourceData


# Tactics - Collection
class TacticCollectionItem(BaseModel):
    """Tactic collection item (minimal data)"""
    id: str
    type: str


class TacticCollectionData(BaseModel):
    """Data container for Tactic collection response"""
    metadata: Metadata
    tactics: List[TacticCollectionItem]


class TacticCollectionResponse(BaseModel):
    """Response wrapper for GET /tactics (collection)"""
    model_config = ConfigDict(by_alias=True)
    
    response: TacticCollectionData


# Tactics - Resource
class TacticExample(BaseModel):
    """Code example for a tactic"""
    title: str
    language: str
    code: str
    createdAt: str
    lastEditedAt: str


class TacticResourceItem(BaseModel):
    """Tactic resource item (with details)"""
    model_config = ConfigDict(exclude_none=True)
    
    id: str
    name: Optional[str] = None
    type: str
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    plantUML: Optional[str] = None
    examples: Optional[List[TacticExample]] = None


class TacticResourceData(BaseModel):
    """Data container for Tactic resource response"""
    model_config = ConfigDict(exclude_none=True)
    
    metadata: Metadata
    tactics: List[TacticResourceItem]


class TacticResourceResponse(BaseModel):
    """Response wrapper for GET /tactics?t=X (resource)"""
    model_config = ConfigDict(by_alias=True, exclude_none=True)
    
    response: TacticResourceData


# ===== Quality Attributes Taxonomy =====

class SubCharacteristicItem(BaseModel):
    """SubCharacteristic item in taxonomy"""
    model_config = ConfigDict(exclude_none=True)
    
    id: str
    name: Optional[str] = None
    type: str = "SubCharacteristic"
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


class CharacteristicItem(BaseModel):
    """Characteristic item in taxonomy"""
    model_config = ConfigDict(exclude_none=True)
    
    id: str
    name: Optional[str] = None
    type: str = "Characteristic"
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None
    subCharacteristics: List[SubCharacteristicItem] = []


class QualityAttributeTaxonomyData(BaseModel):
    """Data container for QA taxonomy response"""
    model_config = ConfigDict(populate_by_name=True, by_alias=True)
    
    metadata: Metadata
    quality_attributes: List[CharacteristicItem] = Field(serialization_alias="quality-attributes")


class QualityAttributeTaxonomyResponse(BaseModel):
    """Response wrapper for GET /taxonomy/quality-attributes"""
    model_config = ConfigDict(by_alias=True, exclude_none=True)
    
    response: QualityAttributeTaxonomyData


# ===== Tactics Taxonomy =====

class TacticTaxonomyItem(BaseModel):
    """Tactic item in taxonomy (DesignTactic or ImplementationTactic)"""
    model_config = ConfigDict(exclude_none=True)
    
    id: str
    name: Optional[str] = None
    type: str  # "DesignTactic" or "ImplementationTactic"
    definition: Optional[str] = None
    definitionReferences: Optional[List[str]] = None


class CategoryItem(BaseModel):
    """Category item in tactics taxonomy"""
    model_config = ConfigDict(exclude_none=True)
    
    id: str
    name: Optional[str] = None
    type: str = "Category"
    tactics: List[TacticTaxonomyItem] = []


class TacticTaxonomyData(BaseModel):
    """Data container for tactics taxonomy response"""
    model_config = ConfigDict(populate_by_name=True, by_alias=True)
    
    metadata: Metadata
    categories: List[CategoryItem]


class TacticTaxonomyResponse(BaseModel):
    """Response wrapper for GET /taxonomy/tactics"""
    model_config = ConfigDict(by_alias=True, exclude_none=True)
    
    response: TacticTaxonomyData
