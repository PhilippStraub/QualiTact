"""API Routes for Semantic Model Provider"""

from fastapi import APIRouter, Query, HTTPException, Response, status
from fastapi.responses import JSONResponse
from typing import List
import logging
from collections import defaultdict
from datetime import datetime, timezone

from semantic_model_provider.models import (
    QualityAttributeItem,
    TacticItem,
    RelevantTactic,
    RelevantTacticsResponse,
    RelevantTacticMetadata,
    TacticRelation,
    Metadata,
    QualityAttributeCollectionItem,
    QualityAttributeCollectionData,
    QualityAttributeCollectionResponse,
    QualityAttributeResourceItem,
    QualityAttributeResourceData,
    QualityAttributeResourceResponse,
    TacticCollectionItem,
    TacticCollectionData,
    TacticCollectionResponse,
    TacticResourceItem,
    TacticResourceData,
    TacticResourceResponse,
    ModelResponse,
    ModelData,
    ModelMetadata,
    SubCharacteristicItem,
    CharacteristicItem,
    QualityAttributeTaxonomyData,
    QualityAttributeTaxonomyResponse,
    TacticTaxonomyItem,
    CategoryItem,
    TacticTaxonomyData,
    TacticTaxonomyResponse
)

from semantic_model_provider.config import (
    CACHE_DURATION_SECONDS,
    DEFAULT_MIN_QA_SCORE,
    DEFAULT_MIN_TACTIC_SCORE,
    NGINX_URL
)
from semantic_model_provider.sparql_queries import (
    get_full_model_query,
    get_quality_attributes_query,
    get_all_tactics_query,
    get_design_tactics_query,
    get_implementation_tactics_query,
    get_relevant_tactics_query,
    get_quality_attributes_taxonomy_query,
    get_tactics_taxonomy_query
)
from semantic_model_provider.cache import SimpleCache
from semantic_model_provider.complementary_data_client import ComplementaryDataClient
from semantic_model_provider.nginx_cache import NginxCacheInvalidator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/model")

# Global reference to Fuseki client (set by main.py)
fuseki_client = None

# Global cache instance
cache = SimpleCache()

# Global complementary data client
complementary_data_client = ComplementaryDataClient()

# Gateway cache invalidator (purges the Nginx proxy_cache layer)
nginx_cache_invalidator = NginxCacheInvalidator(NGINX_URL)


def set_fuseki_client(client):
    """Sets the Fuseki client instance for API routes"""
    global fuseki_client
    fuseki_client = client


def extract_local_name(uri: str) -> str:
    """Extract local name from URI (e.g., http://example.org/Security -> Security)"""
    if '#' in uri:
        return uri.split('#')[-1]
    return uri.split('/')[-1]


def extract_type_name(uri: str) -> str:
    """Extract type name from URI and convert to readable format"""
    local = extract_local_name(uri)
    # Convert DesignTactic -> Tactic, ImplementationTactic -> Tactic, Tactic -> Tactic
    if local in ["DesignTactic", "ImplementationTactic", "Tactic"]:
        return "Tactic"
    return local


async def get_valid_qa_ids() -> set[str]:
    """Helper function to get all valid Quality Attribute IDs from cache or Fuseki"""
    cache_key = "quality_attributes"
    
    # Try cache first
    cached_data = cache.get(cache_key)
    if cached_data:
        return {qa.id for qa in cached_data}
    
    # Cache miss - query Fuseki
    query = get_quality_attributes_query()
    results = await fuseki_client.execute_select_query(query)
    
    # Extract QA IDs
    qa_ids = {extract_local_name(row["qa"]["value"]) for row in results}
    return qa_ids


async def get_all_tactic_data() -> dict[str, str]:
    """
    Helper function to get all Tactic IDs and types from cache or Fuseki.
    Returns: dict mapping tactic_id -> type (from RDF model)
    """
    cache_key = "all_tactics"
    
    # Try cache first
    cached_data = cache.get(cache_key)
    if cached_data:
        return {item.id: item.type for item in cached_data}
    
    # Cache miss - query Fuseki
    query = get_all_tactics_query()
    results = await fuseki_client.execute_select_query(query)
    
    # Extract tactic IDs and types (directly from RDF)
    tactic_data = {
        extract_local_name(row["tactic"]["value"]): extract_local_name(row["type"]["value"])
        for row in results
    }
    return tactic_data


@router.get(
    "",
    summary="Get Full Semantic Model",
    description="Returns the complete QualiTact model in JSON format with TTL content",
    responses={
        200: {
            "description": "Complete model in JSON format with TTL content",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {
                                "timestamp": "2026-02-16T14:00:00Z"
                            },
                            "model": "@prefix : <http://example.org/> .\\n:Security rdf:type :QualityAttribute ."
                        }
                    }
                }
            }
        },
        503: {
            "description": "Fuseki unavailable"
        }
    }
)
async def get_full_model(response: Response):
    """
    Return complete QualiTact model as TTL string wrapped in JSON.
    
    - **Content-Type**: application/json
    - **Caching**: 24 hours (aggressive caching)
    - **Size**: ~460 KB TTL content
    """
    try:
        cache_key = "full_model"
        
        # Try cache first
        cached_data = cache.get(cache_key)
        if cached_data:
            ttl_data, etag = cached_data
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["ETag"] = etag
            response.headers["X-Cache"] = "HIT"
            logger.info(f"Serving full model from cache: {len(ttl_data)} bytes")
        else:
            # Cache miss - query Fuseki
            query = get_full_model_query()
            ttl_data = await fuseki_client.execute_construct_query(query)
            
            # Generate ETag for conditional requests
            etag = fuseki_client.generate_etag(ttl_data)
            
            # Store in cache
            cache.set(cache_key, (ttl_data, etag), CACHE_DURATION_SECONDS)
            
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["ETag"] = etag
            response.headers["X-Cache"] = "MISS"
            
            logger.info(f"Serving full model: {len(ttl_data)} bytes, ETag: {etag}")
        
        # Wrap TTL in JSON response structure
        metadata = ModelMetadata(timestamp=datetime.now(timezone.utc).isoformat())
        data = ModelData(metadata=metadata, model=ttl_data)
        model_response = ModelResponse(response=data)
        
        return JSONResponse(
            content=model_response.model_dump(by_alias=True),
            status_code=200,
            headers=response.headers
        )
        
    except Exception as e:
        logger.error(f"Error retrieving full model: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve model from Fuseki: {str(e)}"
        )


@router.get(
    "/quality-attributes",
    summary="Get Quality Attributes",
    description="Returns collection (all QAs) or resource (specific QAs with details)",
    responses={
        200: {
            "description": "Collection (no params) or Resource (with qa params)",
            "content": {
                "application/json": {
                    "examples": {
                        "collection": {
                            "summary": "Collection mode (no parameters)",
                            "value": {
                                "response": {
                                    "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                                    "quality-attributes": [
                                        {"id": "Security"},
                                        {"id": "Performance"}
                                    ]
                                }
                            }
                        },
                        "resource": {
                            "summary": "Resource mode (with qa parameters)",
                            "value": {
                                "response": {
                                    "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                                    "quality-attributes": [
                                        {
                                            "id": "Security",
                                            "name": "<<Feature will be added later>>",
                                            "definition": "<<Feature will be added later>>",
                                            "definitionReferences": "<<Feature will be added later>>"
                                        }
                                    ]
                                }
                            }
                        }
                    }
                }
            }
        },
        404: {
            "description": "One or more Quality Attributes not found (resource mode)"
        }
    }
)
async def get_quality_attributes(
    qa: List[str] = Query(None, description="Quality Attribute IDs for resource mode"),
    response: Response = None
):
    """
    Return Quality Attributes.
    
    **Modes:**
    - **Collection** (no query params): Returns all QAs with minimal data
    - **Resource** (with qa params): Returns specific QAs with full details
    
    **Examples:**
    - Collection: `GET /quality-attributes`
    - Resource: `GET /quality-attributes?qa=Security&qa=Performance`
    """
    try:
        cache_key = "quality_attributes"
        
        # Try cache first for base data
        cached_data = cache.get(cache_key)
        if cached_data:
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "HIT"
            qa_ids = [item.id for item in cached_data]
        else:
            # Cache miss - query Fuseki
            query = get_quality_attributes_query()
            results = await fuseki_client.execute_select_query(query)
            
            # Extract QA IDs
            qa_ids = [extract_local_name(row["qa"]["value"]) for row in results]
            
            # Store in cache (as simple list for internal use)
            qa_list_internal = [QualityAttributeItem(id=qa_id) for qa_id in qa_ids]
            cache.set(cache_key, qa_list_internal, CACHE_DURATION_SECONDS)
            
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "MISS"
        
        # Determine mode: Collection or Resource
        if qa is None or len(qa) == 0:
            # COLLECTION MODE: Return all QAs with minimal data
            metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
            items = [QualityAttributeCollectionItem(id=qa_id) for qa_id in qa_ids]
            data = QualityAttributeCollectionData(metadata=metadata, quality_attributes=items)
            
            logger.info(f"Serving {len(items)} Quality Attributes (collection mode)")
            return QualityAttributeCollectionResponse(response=data)
        
        else:
            # RESOURCE MODE: Return specific QAs with details
            # Validate that requested QAs exist
            invalid_qas = [qa_id for qa_id in qa if qa_id not in qa_ids]
            if invalid_qas:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "message": "One or more Quality Attributes do not exist in the model",
                        "invalid_quality_attributes": invalid_qas,
                        "valid_quality_attributes": sorted(qa_ids)
                    }
                )
            
            # Get complementary data from Complementary Data Provider
            try:
                complementary_qas = await complementary_data_client.get_quality_attributes(qa_ids=qa)
                # Create lookup dict by id
                complementary_dict = {item["id"]: item for item in complementary_qas}
            except Exception as e:
                logger.error(f"Error fetching complementary data for quality attributes: {e}")
                # Fall back to empty complementary data
                complementary_dict = {}
            
            # Build resource response with details from complementary data
            metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
            items = []
            for qa_id in qa:
                # Get complementary data
                complementary = complementary_dict.get(qa_id, {})
                
                # Build item data (only include non-None values)
                item_data = {"id": qa_id}
                
                # Add optional fields from complementary data if they are not None
                if complementary.get("name") is not None:
                    item_data["name"] = complementary["name"]
                    
                if complementary.get("definition") is not None:
                    item_data["definition"] = complementary["definition"]
                    
                if complementary.get("definitionReferences") is not None:
                    item_data["definitionReferences"] = complementary["definitionReferences"]
                
                items.append(QualityAttributeResourceItem(**item_data))
            
            data = QualityAttributeResourceData(metadata=metadata, quality_attributes=items)
            
            logger.info(f"Serving {len(items)} Quality Attributes (resource mode)")
            response_obj = QualityAttributeResourceResponse(response=data)
            return JSONResponse(
                content=response_obj.model_dump(exclude_none=True, by_alias=True),
                status_code=200
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving quality attributes: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve quality attributes: {str(e)}"
        )


@router.get(
    "/taxonomy/quality-attributes",
    summary="Get Quality Attributes Taxonomy",
    description="Returns hierarchical structure of Quality Attributes (Characteristics with SubCharacteristics)",
    responses={
        200: {
            "description": "Hierarchical taxonomy of Quality Attributes",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                            "quality-attributes": [
                                {
                                    "id": "Security",
                                    "name": "<<Feature will be added later>>",
                                    "type": "Characteristic",
                                    "definition": "<<Feature will be added later>>",
                                    "definitionReferences": "<<Feature will be added later>>",
                                    "subCharacteristics": [
                                        {
                                            "id": "Confidentiality",
                                            "name": "<<Feature will be added later>>",
                                            "type": "SubCharacteristic",
                                            "definition": "<<Feature will be added later>>",
                                            "definitionReferences": "<<Feature will be added later>>"
                                        }
                                    ]
                                }
                            ]
                        }
                    }
                }
            }
        },
        503: {
            "description": "Fuseki unavailable"
        }
    }
)
async def get_quality_attributes_taxonomy(response: Response):
    """
    Return Quality Attributes organized hierarchically by Characteristics and SubCharacteristics.
    
    - Returns all Characteristics with their associated SubCharacteristics
    - Includes complementary data (name, definition, definitionReferences) for each QA
    - **Caching**: 24 hours
    """
    try:
        cache_key = "quality_attributes_taxonomy"
        
        # Try cache first for structure
        cached_data = cache.get(cache_key)
        if cached_data:
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "HIT"
            logger.info("Serving QA taxonomy from cache")
            return JSONResponse(
                content=cached_data,
                status_code=200,
                headers=response.headers
            )
        
        # Cache miss - query Fuseki
        query = get_quality_attributes_taxonomy_query()
        results = await fuseki_client.execute_select_query(query)
        
        # Build hierarchical structure
        # Group by Characteristic
        characteristics_dict = defaultdict(lambda: {"id": None, "subCharacteristics": []})
        
        for row in results:
            char_uri = row["characteristic"]["value"]
            char_id = extract_local_name(char_uri)
            
            # Initialize characteristic if not yet set
            if characteristics_dict[char_id]["id"] is None:
                characteristics_dict[char_id]["id"] = char_id
            
            # Add SubCharacteristic if present
            if "subCharacteristic" in row and row["subCharacteristic"]:
                sub_char_uri = row["subCharacteristic"]["value"]
                sub_char_id = extract_local_name(sub_char_uri)
                
                # Avoid duplicates
                if sub_char_id not in [sc for sc in characteristics_dict[char_id]["subCharacteristics"]]:
                    characteristics_dict[char_id]["subCharacteristics"].append(sub_char_id)
        
        # Get all QA IDs (both Characteristics and SubCharacteristics)
        all_qa_ids = []
        for char_data in characteristics_dict.values():
            all_qa_ids.append(char_data["id"])
            all_qa_ids.extend(char_data["subCharacteristics"])
        
        # Get complementary data for all QAs
        complementary_dict = {}
        if all_qa_ids:
            try:
                complementary_qas = await complementary_data_client.get_quality_attributes(qa_ids=all_qa_ids)
                complementary_dict = {item["id"]: item for item in complementary_qas}
            except Exception as e:
                logger.error(f"Error fetching complementary data for taxonomy: {e}")
                # Continue without complementary data
        
        # Build response with complementary data
        characteristics = []
        for char_id in sorted(characteristics_dict.keys()):
            char_data = characteristics_dict[char_id]
            
            # Get complementary data for Characteristic
            char_complementary = complementary_dict.get(char_id, {})
            
            # Build Characteristic item
            char_item_data = {
                "id": char_id,
                "type": "Characteristic"
            }
            
            # Add optional fields from complementary data
            if char_complementary.get("name") is not None:
                char_item_data["name"] = char_complementary["name"]
            if char_complementary.get("definition") is not None:
                char_item_data["definition"] = char_complementary["definition"]
            if char_complementary.get("definitionReferences") is not None:
                char_item_data["definitionReferences"] = char_complementary["definitionReferences"]
            
            # Build SubCharacteristics
            sub_characteristics = []
            for sub_char_id in sorted(char_data["subCharacteristics"]):
                sub_char_complementary = complementary_dict.get(sub_char_id, {})
                
                sub_char_item_data = {
                    "id": sub_char_id,
                    "type": "SubCharacteristic"
                }
                
                # Add optional fields from complementary data
                if sub_char_complementary.get("name") is not None:
                    sub_char_item_data["name"] = sub_char_complementary["name"]
                if sub_char_complementary.get("definition") is not None:
                    sub_char_item_data["definition"] = sub_char_complementary["definition"]
                if sub_char_complementary.get("definitionReferences") is not None:
                    sub_char_item_data["definitionReferences"] = sub_char_complementary["definitionReferences"]
                
                sub_characteristics.append(SubCharacteristicItem(**sub_char_item_data))
            
            char_item_data["subCharacteristics"] = sub_characteristics
            characteristics.append(CharacteristicItem(**char_item_data))
        
        # Build final response
        metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
        data = QualityAttributeTaxonomyData(metadata=metadata, quality_attributes=characteristics)
        response_obj = QualityAttributeTaxonomyResponse(response=data)
        
        # Serialize to dict for caching
        response_content = response_obj.model_dump(exclude_none=True, by_alias=True)
        
        # Store in cache
        cache.set(cache_key, response_content, CACHE_DURATION_SECONDS)
        
        response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
        response.headers["X-Cache"] = "MISS"
        
        logger.info(f"Serving QA taxonomy: {len(characteristics)} Characteristics")
        return JSONResponse(
            content=response_content,
            status_code=200,
            headers=response.headers
        )
        
    except Exception as e:
        logger.error(f"Error retrieving quality attributes taxonomy: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve quality attributes taxonomy: {str(e)}"
        )


@router.get(
    "/taxonomy/tactics",
    summary="Get Tactics Taxonomy",
    description="Returns hierarchical structure of Tactics organized by Categories",
    responses={
        200: {
            "description": "Hierarchical taxonomy of Tactics by Category",
            "content": {
                "application/json": {
                    "example": {
                        "response": {
                            "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                            "categories": [
                                {
                                    "id": "Compression",
                                    "name": "<<Feature will be added later>>",
                                    "type": "Category",
                                    "tactics": [
                                        {
                                            "id": "Quantization",
                                            "name": "<<Feature will be added later>>",
                                            "type": "DesignTactic",
                                            "definition": "<<Feature will be added later>>",
                                            "definitionReferences": "<<Feature will be added later>>"
                                        },
                                        {
                                            "id": "Pruning",
                                            "name": "<<Feature will be added later>>",
                                            "type": "DesignTactic",
                                            "definition": "<<Feature will be added later>>",
                                            "definitionReferences": "<<Feature will be added later>>"
                                        }
                                    ]
                                }
                            ]
                        }
                    }
                }
            }
        },
        503: {
            "description": "Fuseki unavailable"
        }
    }
)
async def get_tactics_taxonomy(response: Response):
    """
    Return Tactics organized hierarchically by Categories.
    
    - Returns all Categories with their associated Tactics
    - Includes complementary data (name, definition, definitionReferences) for each tactic
    - Tactics can be DesignTactic or ImplementationTactic
    - **Caching**: 24 hours
    """
    try:
        cache_key = "tactics_taxonomy"
        
        # Try cache first for structure
        cached_data = cache.get(cache_key)
        if cached_data:
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "HIT"
            logger.info("Serving Tactics taxonomy from cache")
            return JSONResponse(
                content=cached_data,
                status_code=200,
                headers=response.headers
            )
        
        # Cache miss - query Fuseki
        query = get_tactics_taxonomy_query()
        results = await fuseki_client.execute_select_query(query)
        
        # Build hierarchical structure
        # Group by Category
        categories_dict = defaultdict(lambda: {"id": None, "tactics": []})
        
        for row in results:
            category_uri = row["category"]["value"]
            category_id = extract_local_name(category_uri)
            
            # Initialize category if not yet set
            if categories_dict[category_id]["id"] is None:
                categories_dict[category_id]["id"] = category_id
            
            # Add Tactic if present
            if "tactic" in row and row["tactic"]:
                tactic_uri = row["tactic"]["value"]
                tactic_id = extract_local_name(tactic_uri)
                
                # Get tactic type
                tactic_type_uri = row["tacticType"]["value"]
                tactic_type = extract_local_name(tactic_type_uri)
                
                # Avoid duplicates (check by id)
                existing_tactic_ids = [t["id"] for t in categories_dict[category_id]["tactics"]]
                if tactic_id not in existing_tactic_ids:
                    categories_dict[category_id]["tactics"].append({
                        "id": tactic_id,
                        "type": tactic_type
                    })
        
        # Get all tactic IDs for complementary data
        all_tactic_ids = []
        for category_data in categories_dict.values():
            all_tactic_ids.extend([t["id"] for t in category_data["tactics"]])
        
        # Get complementary data for all tactics
        complementary_dict = {}
        if all_tactic_ids:
            try:
                complementary_tactics = await complementary_data_client.get_tactics(tactic_ids=all_tactic_ids)
                complementary_dict = {item["id"]: item for item in complementary_tactics}
            except Exception as e:
                logger.error(f"Error fetching complementary data for tactics taxonomy: {e}")
                # Continue without complementary data
        
        # Build response with complementary data
        categories = []
        for category_id in sorted(categories_dict.keys()):
            category_data = categories_dict[category_id]
            
            # Build Category item
            category_item_data = {
                "id": category_id,
                "type": "Category"
            }
            
            # Note: Categories don't have complementary data in the current implementation
            # If needed in the future, we can add a complementary data call for categories
            
            # Build Tactics
            tactics = []
            for tactic_data in sorted(category_data["tactics"], key=lambda x: x["id"]):
                tactic_id = tactic_data["id"]
                tactic_type = tactic_data["type"]
                tactic_complementary = complementary_dict.get(tactic_id, {})
                
                tactic_item_data = {
                    "id": tactic_id,
                    "type": tactic_type
                }
                
                # Add optional fields from complementary data
                if tactic_complementary.get("name") is not None:
                    tactic_item_data["name"] = tactic_complementary["name"]
                if tactic_complementary.get("definition") is not None:
                    tactic_item_data["definition"] = tactic_complementary["definition"]
                if tactic_complementary.get("definitionReferences") is not None:
                    tactic_item_data["definitionReferences"] = tactic_complementary["definitionReferences"]
                
                tactics.append(TacticTaxonomyItem(**tactic_item_data))
            
            category_item_data["tactics"] = tactics
            categories.append(CategoryItem(**category_item_data))
        
        # Build final response
        metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
        data = TacticTaxonomyData(metadata=metadata, categories=categories)
        response_obj = TacticTaxonomyResponse(response=data)
        
        # Serialize to dict for caching
        response_content = response_obj.model_dump(exclude_none=True, by_alias=True)
        
        # Store in cache
        cache.set(cache_key, response_content, CACHE_DURATION_SECONDS)
        
        response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
        response.headers["X-Cache"] = "MISS"
        
        logger.info(f"Serving Tactics taxonomy: {len(categories)} Categories")
        return JSONResponse(
            content=response_content,
            status_code=200,
            headers=response.headers
        )
        
    except Exception as e:
        logger.error(f"Error retrieving tactics taxonomy: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve tactics taxonomy: {str(e)}"
        )


@router.get(
    "/tactics",
    response_model=None,
    response_model_exclude_none=True,
    summary="Get Tactics",
    description="Returns collection (all tactics) or resource (specific tactics with details)",
    responses={
        200: {
            "description": "Collection (no params) or Resource (with t params)",
            "content": {
                "application/json": {
                    "examples": {
                        "collection": {
                            "summary": "Collection mode (no parameters)",
                            "value": {
                                "response": {
                                    "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                                    "tactics": [
                                        {"id": "Containerization", "type": "DesignTactic"},
                                        {"id": "Data_caching", "type": "ImplementationTactic"}
                                    ]
                                }
                            }
                        },
                        "resource": {
                            "summary": "Resource mode (with t parameters)",
                            "value": {
                                "response": {
                                    "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                                    "tactics": [
                                        {
                                            "id": "Containerization",
                                            "name": "<<Feature will be added later>>",
                                            "type": "DesignTactic",
                                            "definition": "<<Feature will be added later>>",
                                            "definitionReferences": "<<Feature will be added later>>"
                                        }
                                    ]
                                }
                            }
                        },
                        "resource_with_optional_fields": {
                            "summary": "Resource mode with plantUML and examples",
                            "value": {
                                "response": {
                                    "metadata": {"timestamp": "2026-02-16T14:00:00Z"},
                                    "tactics": [
                                        {
                                            "id": "Containerization",
                                            "name": "<<Feature will be added later>>",
                                            "type": "DesignTactic",
                                            "definition": "<<Feature will be added later>>",
                                            "definitionReferences": "<<Feature will be added later>>",
                                            "plantUML": None,
                                            "examples": None
                                        }
                                    ]
                                }
                            }
                        }
                    }
                }
            }
        },
        404: {
            "description": "One or more Tactics not found (resource mode)"
        }
    }
)
async def get_all_tactics(
    t: List[str] = Query(None, description="Tactic IDs for resource mode"),
    plantUml: bool = Query(False, description="Include plantUML diagrams in resource mode"),
    examples: bool = Query(False, description="Include code examples in resource mode"),
    response: Response = None
):
    """
    Return Tactics.
    
    **Modes:**
    - **Collection** (no query params): Returns all tactics with minimal data
    - **Resource** (with t params): Returns specific tactics with full details
    
    **Optional Fields (Resource Mode):**
    - **plantUml**: Include PlantUML diagrams (default: false)
    - **examples**: Include code examples (default: false)
    
    **Examples:**
    - Collection: `GET /tactics`
    - Resource: `GET /tactics?t=Containerization&t=Data_caching`
    - With optional fields: `GET /tactics?t=Containerization&plantUml=true&examples=true`
    """
    try:
        cache_key = "all_tactics"
        
        # Try cache first for base data
        cached_data = cache.get(cache_key)
        if cached_data:
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "HIT"
            tactic_data = {item.id: item.type for item in cached_data}
        else:
            # Cache miss - query Fuseki
            query = get_all_tactics_query()
            results = await fuseki_client.execute_select_query(query)
            
            # Extract tactics with types from RDF
            tactic_data = {}
            tactics_list_internal = []
            for row in results:
                tactic_id = extract_local_name(row["tactic"]["value"])
                tactic_type = extract_local_name(row["type"]["value"])
                tactic_data[tactic_id] = tactic_type
                tactics_list_internal.append(TacticItem(id=tactic_id, type=tactic_type))
            
            # Store in cache
            cache.set(cache_key, tactics_list_internal, CACHE_DURATION_SECONDS)
            
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "MISS"
        
        # Determine mode: Collection or Resource
        if t is None or len(t) == 0:
            # COLLECTION MODE: Return all tactics with minimal data
            metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
            items = [
                TacticCollectionItem(id=tactic_id, type=tactic_type) 
                for tactic_id, tactic_type in tactic_data.items()
            ]
            data = TacticCollectionData(metadata=metadata, tactics=items)
            
            logger.info(f"Serving {len(items)} Tactics (collection mode)")
            response_obj = TacticCollectionResponse(response=data)
            return JSONResponse(
                content=response_obj.model_dump(exclude_none=True, by_alias=True),
                status_code=200
            )
        
        else:
            # RESOURCE MODE: Return specific tactics with details
            # Validate that requested tactics exist
            invalid_tactics = [tactic_id for tactic_id in t if tactic_id not in tactic_data]
            if invalid_tactics:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "message": "One or more Tactics do not exist in the model",
                        "invalid_tactics": invalid_tactics,
                        "valid_tactics": sorted(tactic_data.keys())
                    }
                )
            
            # Get complementary data from Complementary Data Provider
            try:
                complementary_tactics = await complementary_data_client.get_tactics(
                    tactic_ids=t,
                    plant_uml=plantUml,
                    examples=examples
                )
                
                # Create lookup dict by id
                complementary_dict = {item["id"]: item for item in complementary_tactics}
                
            except Exception as e:
                logger.error(f"Error fetching complementary data for tactics: {e}")
                # Fall back to empty complementary data
                complementary_dict = {}
            
            # Build resource response with details
            metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
            items = []
            for tactic_id in t:
                # Get type from semantic model
                tactic_type = tactic_data[tactic_id]
                
                # Get complementary data
                complementary = complementary_dict.get(tactic_id, {})
                
                # Build item data (only include non-None values)
                item_data = {
                    "id": tactic_id,
                    "type": tactic_type
                }
                
                # Add optional fields from complementary data if they are not None
                if complementary.get("name") is not None:
                    item_data["name"] = complementary["name"]
                    
                if complementary.get("definition") is not None:
                    item_data["definition"] = complementary["definition"]
                    
                if complementary.get("definitionReferences") is not None:
                    item_data["definitionReferences"] = complementary["definitionReferences"]
                
                # Only include plantUML if requested and available
                if plantUml and complementary.get("plantUML") is not None:
                    item_data["plantUML"] = complementary["plantUML"]
                
                # Only include examples if requested and available
                if examples and complementary.get("examples") is not None:
                    item_data["examples"] = complementary["examples"]
                
                items.append(TacticResourceItem(**item_data))
            
            data = TacticResourceData(metadata=metadata, tactics=items)
            
            logger.info(f"Serving {len(items)} Tactics (resource mode)")
            response_obj = TacticResourceResponse(response=data)
            return JSONResponse(
                content=response_obj.model_dump(exclude_none=True, by_alias=True),
                status_code=200
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving tactics: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve tactics: {str(e)}"
        )


@router.get(
    "/tactics/design-tactics",
    response_model=TacticCollectionResponse,
    summary="Get Design Tactics",
    description="Returns a collection of Design Tactics only"
)
async def get_design_tactics(response: Response):
    """
    Return collection of Design Tactics only.
    
    - **Content-Type**: application/json
    - **Caching**: 24 hours
    """
    try:
        cache_key = "design_tactics"
        
        # Try cache first
        cached_data = cache.get(cache_key)
        if cached_data:
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "HIT"
            items = cached_data
        else:
            # Cache miss - query Fuseki
            query = get_design_tactics_query()
            results = await fuseki_client.execute_select_query(query)
            
            items = [
                TacticCollectionItem(
                    id=extract_local_name(row["tactic"]["value"]),
                    type="DesignTactic"
                )
                for row in results
            ]
            
            # Store in cache
            cache.set(cache_key, items, CACHE_DURATION_SECONDS)
            
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "MISS"
        
        # Build response with metadata
        metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
        data = TacticCollectionData(metadata=metadata, tactics=items)
        
        logger.info(f"Serving {len(items)} Design Tactics")
        return TacticCollectionResponse(response=data)
        
    except Exception as e:
        logger.error(f"Error retrieving design tactics: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve design tactics: {str(e)}"
        )


@router.get(
    "/tactics/implementation-tactics",
    response_model=TacticCollectionResponse,
    summary="Get Implementation Tactics",
    description="Returns a collection of Implementation Tactics only"
)
async def get_implementation_tactics(response: Response):
    """
    Return collection of Implementation Tactics only.
    
    - **Content-Type**: application/json
    - **Caching**: 24 hours
    """
    try:
        cache_key = "implementation_tactics"
        
        # Try cache first
        cached_data = cache.get(cache_key)
        if cached_data:
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "HIT"
            items = cached_data
        else:
            # Cache miss - query Fuseki
            query = get_implementation_tactics_query()
            results = await fuseki_client.execute_select_query(query)
            
            items = [
                TacticCollectionItem(
                    id=extract_local_name(row["tactic"]["value"]),
                    type="ImplementationTactic"
                )
                for row in results
            ]
            
            # Store in cache
            cache.set(cache_key, items, CACHE_DURATION_SECONDS)
            
            response.headers["Cache-Control"] = f"public, max-age={CACHE_DURATION_SECONDS}"
            response.headers["X-Cache"] = "MISS"
        
        # Build response with metadata
        metadata = Metadata(timestamp=datetime.now(timezone.utc).isoformat())
        data = TacticCollectionData(metadata=metadata, tactics=items)
        
        logger.info(f"Serving {len(items)} Implementation Tactics")
        return TacticCollectionResponse(response=data)
        
    except Exception as e:
        logger.error(f"Error retrieving implementation tactics: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve implementation tactics: {str(e)}"
        )


@router.get(
    "/tactics/relevant",
    response_model=RelevantTacticsResponse,
    response_model_exclude_none=True,
    summary="Get Relevant Tactics",
    description="Returns tactics filtered by Quality Attributes and Scores",
    responses={
        200: {
            "description": "List of relevant tactics with optional relations"
        },
        400: {
            "description": "No Quality Attributes provided"
        },
        404: {
            "description": "Invalid Quality Attributes OR no tactics found that meet the score threshold. "
                          "For invalid QAs, returns list of invalid and valid Quality Attributes."
        }
    }
)
async def get_relevant_tactics(
    qa: List[str] = Query(..., description="Quality Attribute IDs (at least one required)", min_length=1),
    includeTacticRelations: bool = Query(False, description="Include tactic-to-tactic relations")
):
    """
    Return relevant tactics based on Quality Attributes and Scores.
    
    **Query Parameters:**
    - **qa**: Quality Attribute IDs (multiple values allowed, at least 1 required)
    - **includeTacticRelations**: Include affects/affectedBy relations between tactics
    
    **Filtering:**
    - QA-Tactic Score >= DEFAULT_MIN_QA_SCORE (from ENV)
    - Tactic-Tactic Score >= DEFAULT_MIN_TACTIC_SCORE (from ENV)
    - Only relations between filtered tactics are included
    
    **Example:**
    ```
    GET /api/model/tactics/relevant?qa=Security&qa=Performance&includeTacticRelations=true
    ```
    """
    try:
        # Validate that at least one QA is provided
        if not qa or len(qa) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one Quality Attribute (qa) must be provided"
            )
        
        # Validate that all provided QAs exist in the model
        valid_qa_ids = await get_valid_qa_ids()
        invalid_qas = [qa_id for qa_id in qa if qa_id not in valid_qa_ids]
        
        if invalid_qas:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "One or more Quality Attributes do not exist in the model",
                    "invalid_quality_attributes": invalid_qas,
                    "valid_quality_attributes": sorted(valid_qa_ids)
                }
            )
        
        # Convert QA IDs to full URIs
        qa_uris = [f"http://example.org/{qa_id}" for qa_id in qa]
        
        logger.info(f"Filtering tactics by QAs: {qa}, includeTacticRelations: {includeTacticRelations}")
        logger.info(f"Thresholds: QA Score >= {DEFAULT_MIN_QA_SCORE}, Tactic Score >= {DEFAULT_MIN_TACTIC_SCORE}")
        
        # Execute query
        query = get_relevant_tactics_query(
            qa_uris=qa_uris,
            min_qa_score=DEFAULT_MIN_QA_SCORE,
            min_tactic_score=DEFAULT_MIN_TACTIC_SCORE,
            include_relations=includeTacticRelations
        )
        results = await fuseki_client.execute_select_query(query)
        
        if not results:
            # No tactics found - no tactics match score criteria
            logger.warning(f"No tactics found for QAs: {qa} with score threshold >= {DEFAULT_MIN_QA_SCORE}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No tactics found for the provided Quality Attributes. "
                       f"No tactics meet the minimum score threshold of {DEFAULT_MIN_QA_SCORE}."
            )
        
        # Build response structure
        # tactic_id -> {type, qa_scores: {qa_id: score}, relations: {affects: [], affectedBy: []}}
        tactics_dict = defaultdict(lambda: {
            "type": None,
            "qa_scores": {},
            "affects": set() if includeTacticRelations else None,
            "affectedBy": set() if includeTacticRelations else None
        })
        
        for row in results:
            tactic_uri = row["tactic"]["value"]
            tactic_id = extract_local_name(tactic_uri)
            tactic_type = extract_local_name(row["tacticType"]["value"])  # Use extract_local_name, not extract_type_name
            
            # Extract QA and Score
            qa_uri = row["qa"]["value"]
            qa_id = extract_local_name(qa_uri)
            qa_score = float(row["qaScore"]["value"])
            
            # Store tactic type
            if tactics_dict[tactic_id]["type"] is None:
                tactics_dict[tactic_id]["type"] = tactic_type
            
            # Store QA-Score mapping
            tactics_dict[tactic_id]["qa_scores"][qa_id] = qa_score
            
            # Add relations if present (store as tuples to avoid duplicates)
            if includeTacticRelations and "relatedTactic" in row and row["relatedTactic"]:
                related_tactic_id = extract_local_name(row["relatedTactic"]["value"])
                related_tactic_type = extract_local_name(row["relatedTacticType"]["value"])  # Use extract_local_name
                relation_type = row["relation"]["value"]
                relation_score = float(row["score"]["value"])
                
                relation_tuple = (related_tactic_id, related_tactic_type, relation_score)
                
                if relation_type == "affects":
                    tactics_dict[tactic_id]["affects"].add(relation_tuple)
                elif relation_type == "affectedBy":
                    tactics_dict[tactic_id]["affectedBy"].add(relation_tuple)
        
        # Collect all tactic IDs (main tactics + related tactics from affects/affectedBy)
        all_tactic_ids = set(tactics_dict.keys())
        if includeTacticRelations:
            for data in tactics_dict.values():
                if data["affects"]:
                    all_tactic_ids.update(rel_id for rel_id, _, _ in data["affects"])
                if data["affectedBy"]:
                    all_tactic_ids.update(rel_id for rel_id, _, _ in data["affectedBy"])
        
        # Fetch definitions from Complementary Data Provider for all tactics
        tactic_definitions_dict = {}
        
        try:
            complementary_tactics = await complementary_data_client.get_tactics(
                tactic_ids=list(all_tactic_ids),
                plant_uml=False,
                examples=False
            )
            # Create lookup dict by id
            tactic_definitions_dict = {
                item["id"]: {
                    "definition": item.get("definition"),
                    # Note: We exclude definitionReferences as per requirements
                }
                for item in complementary_tactics
            }
        except Exception as e:
            logger.error(f"Error fetching definitions for relevant tactics: {e}")
            # Continue without definitions
        
        # Convert to RelevantTactic objects
        tactics_list = []
        for tactic_id, data in tactics_dict.items():
            # Sort QAs and Scores in same order
            qa_items = sorted(data["qa_scores"].items())
            qa_list = [qa for qa, _ in qa_items]
            scores_list = [score for _, score in qa_items]
            
            # Get definition from complementary data
            tactic_def = tactic_definitions_dict.get(tactic_id, {})
            definition = tactic_def.get("definition")
            
            # Build Affects/AffectedBy lists
            affects_list = None
            affected_by_list = None
            
            if includeTacticRelations:
                affects_list = [
                    TacticRelation(
                        Tactic=rel_id,
                        Type=rel_type,
                        Definition=tactic_definitions_dict.get(rel_id, {}).get("definition"),
                        DefinitionReferences=None,  # Excluded as per requirements
                        Score=rel_score
                    )
                    for rel_id, rel_type, rel_score in sorted(data["affects"])
                ] if data["affects"] else []
                
                affected_by_list = [
                    TacticRelation(
                        Tactic=rel_id,
                        Type=rel_type,
                        Definition=tactic_definitions_dict.get(rel_id, {}).get("definition"),
                        DefinitionReferences=None,  # Excluded as per requirements
                        Score=rel_score
                    )
                    for rel_id, rel_type, rel_score in sorted(data["affectedBy"])
                ] if data["affectedBy"] else []
            
            tactic_obj = RelevantTactic(
                id=tactic_id,
                type=data["type"],
                definition=definition,  # From complementary data
                definitionReferences=None,  # Always None as per requirements
                QualityAttributes=qa_list,
                Scores=scores_list,
                Affects=affects_list,
                AffectedBy=affected_by_list
            )
            tactics_list.append(tactic_obj)
        
        # Sort: Primary by number of QAs (descending), Secondary by max score (descending)
        tactics_list.sort(
            key=lambda t: (-len(t.QualityAttributes), -max(t.Scores) if t.Scores else 0)
        )
        
        # Create metadata
        metadata = RelevantTacticMetadata(
            totalNumTactics=len(tactics_list),
            timestamp=datetime.now(timezone.utc).isoformat()
        )
        
        logger.info(f"Serving {len(tactics_list)} relevant tactics")
        
        return RelevantTacticsResponse(metadata=metadata, tactics=tactics_list)
        
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logger.error(f"Error retrieving relevant tactics: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to retrieve relevant tactics: {str(e)}"
        )


@router.get(
    "/cache/stats",
    summary="Get Cache Statistics",
    description="Returns cache performance metrics"
)
async def get_cache_stats():
    """
    Return cache statistics.
    
    - **size**: Number of cached entries
    - **hits**: Number of cache hits
    - **misses**: Number of cache misses
    - **hit_rate**: Cache hit rate percentage
    """
    from datetime import datetime, timezone
    
    stats = cache.get_stats()
    timestamp = datetime.now(timezone.utc).isoformat()
    
    return {
        "response": {
            "metadata": {
                "timestamp": timestamp
            },
            "cache": stats
        }
    }


@router.post(
    "/cache/clear",
    summary="Clear Cache",
    description="Clears the provider's in-memory cache AND purges the Nginx gateway cache (admin operation)"
)
async def clear_cache():
    """
    Clear all cache entries on both layers and return previous stats.

    Clearing only the provider's in-memory cache would leave the Nginx gateway
    serving stale GET /api/model* responses for up to 24h. To avoid that trap,
    this endpoint also purges the gateway's proxy_cache (best-effort).
    """
    stats_before = cache.get_stats()
    cache.clear()

    # Also invalidate the gateway cache so clients no longer get stale responses.
    nginx_cache_purged = await nginx_cache_invalidator.purge()

    logger.info(
        "Cache cleared via API endpoint (nginx_cache_purged=%s)", nginx_cache_purged
    )

    return {
        "message": "Cache cleared successfully",
        "stats_before_clear": stats_before,
        "nginx_cache_purged": nginx_cache_purged
    }
