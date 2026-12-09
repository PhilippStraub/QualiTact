"""API Routes for Complementary Data Provider"""

from fastapi import APIRouter, HTTPException, status, Path, Query
from typing import List, Optional
from datetime import datetime, timezone
import logging

from complementary_data_provider.models import (
    TacticsResponse,
    TacticsData,
    TacticsMetadata,
    TacticResponse,
    TacticData,
    TacticDefinitionResponse,
    TacticDefinitionData,
    TacticExamplesResponse,
    TacticExamplesData,
    QualityAttributesResponse,
    QualityAttributesData,
    QualityAttributesMetadata,
    QualityAttributeResponse,
    QualityAttributeData,
    QualityAttributeDefinitionResponse,
    QualityAttributeDefinitionData,
    Tactic,
    TacticDefinition,
    TacticExamples,
    QualityAttribute,
    QualityAttributeDefinition,
    ErrorResponse,
    ComplementaryDataExportResponse,
    ComplementaryDataExportData,
    ComplementaryDataExportMetadata,
    ExampleExport,
    TacticExport,
    QualityAttributeExport,
    ExportStatistics
)

logger = logging.getLogger(__name__)

# Routers
internal_router = APIRouter(prefix="/internal-api/model")
public_router = APIRouter(prefix="/api/model")

# Global reference to MongoDB client (set by main.py)
mongodb_client = None


def set_mongodb_client(client):
    """Sets the MongoDB client instance for API routes"""
    global mongodb_client
    mongodb_client = client


# Internal API - Tactics Endpoints

@internal_router.get(
    "/tactics",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved tactics",
            "model": TacticsResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Multiple Tactics (Internal API)",
    description="Retrieves multiple tactics by IDs with optional filters for plantUML and examples. "
                "This endpoint is designed for internal use by semantic_model_provider to enrich data."
)
async def get_tactics_internal(
    t: List[str] = Query([], description="Tactic IDs to retrieve. If empty, returns all tactics."),
    plantUml: bool = Query(True, description="Include plantUML field in response"),
    examples: bool = Query(True, description="Include examples field in response")
):
    """
    Internal API endpoint for retrieving multiple tactics.
    Designed for semantic_model_provider to fetch complementary data.
    """
    try:
        # Get tactics from MongoDB
        tactics_data = await mongodb_client.get_tactics(
            tactic_ids=t if t else None,
            include_plant_uml=plantUml,
            include_examples=examples
        )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = TacticsMetadata(timestamp=timestamp)
        
        tactics = [Tactic(**tactic) for tactic in tactics_data]
        data = TacticsData(metadata=metadata, tactics=tactics)
        response = TacticsResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except Exception as e:
        logger.error(f"Error retrieving tactics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Public API - Tactics Endpoints

@public_router.get(
    "/tactics/{tactic_id}",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved tactic",
            "model": TacticResponse
        },
        404: {
            "description": "Tactic not found",
            "model": ErrorResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Single Tactic",
    description="Retrieves a single tactic with all details including definition, plantUML, and examples"
)
async def get_tactic(
    tactic_id: str = Path(..., description="Tactic ID from semantic model")
):
    """Retrieves a single tactic by ID"""
    try:
        tactic_data = await mongodb_client.get_tactic(tactic_id)
        
        if not tactic_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tactic {tactic_id} not found"
            )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = TacticsMetadata(timestamp=timestamp)
        
        tactic = Tactic(**tactic_data)
        data = TacticData(metadata=metadata, tactic=tactic)
        response = TacticResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving tactic {tactic_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@public_router.get(
    "/tactics/{tactic_id}/examples",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved tactic examples",
            "model": TacticExamplesResponse
        },
        404: {
            "description": "Tactic not found",
            "model": ErrorResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Tactic Examples",
    description="Retrieves all code examples for a specific tactic"
)
async def get_tactic_examples(
    tactic_id: str = Path(..., description="Tactic ID from semantic model")
):
    """Retrieves examples for a specific tactic"""
    try:
        examples_data = await mongodb_client.get_tactic_examples(tactic_id)
        
        if not examples_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tactic {tactic_id} not found"
            )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = TacticsMetadata(timestamp=timestamp)
        
        tactic_examples = TacticExamples(**examples_data)
        data = TacticExamplesData(metadata=metadata, tactic=tactic_examples)
        response = TacticExamplesResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving tactic examples {tactic_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@public_router.get(
    "/tactics/{tactic_id}/definition",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved tactic definition",
            "model": TacticDefinitionResponse
        },
        404: {
            "description": "Tactic not found",
            "model": ErrorResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Tactic Definition",
    description="Retrieves the definition and references for a specific tactic"
)
async def get_tactic_definition(
    tactic_id: str = Path(..., description="Tactic ID from semantic model")
):
    """Retrieves definition for a specific tactic"""
    try:
        definition_data = await mongodb_client.get_tactic_definition(tactic_id)
        
        if not definition_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tactic {tactic_id} not found"
            )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = TacticsMetadata(timestamp=timestamp)
        
        tactic_def = TacticDefinition(**definition_data)
        data = TacticDefinitionData(metadata=metadata, tactic=tactic_def)
        response = TacticDefinitionResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving tactic definition {tactic_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Internal API - Quality Attributes Endpoints

@internal_router.get(
    "/quality-attributes",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved quality attributes",
            "model": QualityAttributesResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Multiple Quality Attributes (Internal API)",
    description="Retrieves multiple quality attributes by IDs. "
                "This endpoint is designed for internal use by semantic_model_provider to enrich data."
)
async def get_quality_attributes_internal(
    qa: List[str] = Query([], description="Quality Attribute IDs to retrieve. If empty, returns all.")
):
    """
    Internal API endpoint for retrieving multiple quality attributes.
    Designed for semantic_model_provider to fetch complementary data.
    """
    try:
        # Get quality attributes from MongoDB
        qas_data = await mongodb_client.get_quality_attributes(
            qa_ids=qa if qa else None
        )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = QualityAttributesMetadata(timestamp=timestamp)
        
        quality_attributes = [QualityAttribute(**qa_data) for qa_data in qas_data]
        data = QualityAttributesData(metadata=metadata, **{"quality-attributes": quality_attributes})
        response = QualityAttributesResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except Exception as e:
        logger.error(f"Error retrieving quality attributes: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Public API - Quality Attributes Endpoints

@public_router.get(
    "/quality-attributes/{qa_id}",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved quality attribute",
            "model": QualityAttributeResponse
        },
        404: {
            "description": "Quality attribute not found",
            "model": ErrorResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Single Quality Attribute",
    description="Retrieves a single quality attribute with all details"
)
async def get_quality_attribute(
    qa_id: str = Path(..., description="Quality Attribute ID from semantic model")
):
    """Retrieves a single quality attribute by ID"""
    try:
        qa_data = await mongodb_client.get_quality_attribute(qa_id)
        
        if not qa_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quality attribute {qa_id} not found"
            )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = QualityAttributesMetadata(timestamp=timestamp)
        
        quality_attribute = QualityAttribute(**qa_data)
        data = QualityAttributeData(metadata=metadata, **{"quality-attribute": quality_attribute})
        response = QualityAttributeResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving quality attribute {qa_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@public_router.get(
    "/quality-attributes/{qa_id}/definition",
    response_model=None,
    responses={
        200: {
            "description": "Successfully retrieved quality attribute definition",
            "model": QualityAttributeDefinitionResponse
        },
        404: {
            "description": "Quality attribute not found",
            "model": ErrorResponse
        },
        500: {
            "description": "Internal server error",
            "model": ErrorResponse
        }
    },
    summary="Get Quality Attribute Definition",
    description="Retrieves the definition and references for a specific quality attribute"
)
async def get_quality_attribute_definition(
    qa_id: str = Path(..., description="Quality Attribute ID from semantic model")
):
    """Retrieves definition for a specific quality attribute"""
    try:
        definition_data = await mongodb_client.get_quality_attribute_definition(qa_id)
        
        if not definition_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quality attribute {qa_id} not found"
            )
        
        # Build response
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = QualityAttributesMetadata(timestamp=timestamp)
        
        qa_def = QualityAttributeDefinition(**definition_data)
        data = QualityAttributeDefinitionData(metadata=metadata, **{"quality-attribute": qa_def})
        response = QualityAttributeDefinitionResponse(response=data)
        
        return response.model_dump(by_alias=True, exclude_none=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving quality attribute definition {qa_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Export Endpoint

@public_router.get(
    "/complementary-data",
    response_model=None,
    responses={
        200: {
            "description": "Export successful",
            "model": ComplementaryDataExportResponse
        },
        500: {"description": "Internal server error", "model": ErrorResponse}
    },
    summary="Export Complementary Data",
    description=(
        "Exports all complementary data (tactics and quality attributes) as JSON for backup or transfer to another system.\\n\\n"
        "**Response Format:**\\n"
        "- All fields are included in the response, even if they are `null` or empty\\n"
        "- This ensures compatibility with the import endpoint\\n\\n"
        "**Fields in Response:**\\n"
        "- `metadata`: Export metadata (timestamp, version, statistics)\\n"
        "- `tactics`: Array of tactic objects, each with:\\n"
        "  - `id` (string, always present)\\n"
        "  - `name` (string|null)\\n"
        "  - `definition` (string|null) - included even if null\\n"
        "  - `definitionReferences` (array|null)\\n"
        "  - `plantUML` (string|null)\\n"
        "  - `examples` (array, may be empty)\\n"
        "- `quality-attributes`: Array of quality attribute objects, each with:\\n"
        "  - `id` (string, always present)\\n"
        "  - `name` (string|null)\\n"
        "  - `definition` (string|null) - included even if null\\n"
        "  - `definitionReferences` (array|null)\\n\\n"
        "The response can be directly imported into `complementary_data_receptor` via POST `/api/model/complementary-data`."
    )
)
async def export_complementary_data():
    """
    Exports all complementary data from MongoDB.
    Returns a JSON structure with all tactics and quality attributes including their examples.
    All fields are included in the response, even if they are null/empty, to ensure
    consistency with the import format expected by complementary_data_receptor.
    """
    try:
        # Fetch all tactics and quality attributes from MongoDB
        tactics_docs = await mongodb_client.get_all_tactics_full()
        qas_docs = await mongodb_client.get_all_quality_attributes_full()
        
        # Transform tactics
        tactics = []
        total_examples = 0
        for doc in tactics_docs:
            # Convert examples
            examples = []
            for ex in doc.get("examples", []):
                examples.append(ExampleExport(
                    id=ex.get("id"),
                    title=ex.get("title"),
                    language=ex.get("language"),
                    code=ex.get("code"),
                    createdAt=ex.get("createdAt"),
                    lastEditedAt=ex.get("lastEditedAt")
                ))
                total_examples += 1
            
            tactics.append(TacticExport(
                id=doc["_id"],
                name=doc.get("name"),
                definition=doc.get("definition"),
                definitionReferences=doc.get("definitionReferences"),
                plantUML=doc.get("plantUML"),
                examples=examples
            ))
        
        # Transform quality attributes
        quality_attributes = []
        for doc in qas_docs:
            quality_attributes.append(QualityAttributeExport(
                id=doc["_id"],
                name=doc.get("name"),
                definition=doc.get("definition"),
                definitionReferences=doc.get("definitionReferences")
            ))
        
        # Build statistics
        statistics = ExportStatistics(
            total_tactics=len(tactics),
            total_quality_attributes=len(quality_attributes),
            total_examples=total_examples
        )
        
        # Build metadata
        timestamp = datetime.now(timezone.utc).isoformat()
        metadata = ComplementaryDataExportMetadata(
            timestamp=timestamp,
            version="1.0",
            statistics=statistics
        )
        
        # Build data
        data = ComplementaryDataExportData(
            metadata=metadata,
            tactics=tactics,
            **{"quality-attributes": quality_attributes}
        )
        
        # Build response
        response = ComplementaryDataExportResponse(response=data)
        
        logger.info(f"Export completed: {len(tactics)} tactics, {len(quality_attributes)} QAs, {total_examples} examples")
        # Return response with exclude_none=False to include all fields, even if None/empty
        # This ensures that fields like 'definition' are always present in the export
        return response.model_dump(by_alias=True, exclude_none=False)
        
    except Exception as e:
        logger.error(f"Error exporting complementary data: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export complementary data: {str(e)}"
        )
