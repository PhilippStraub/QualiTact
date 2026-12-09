"""Fuseki Client for SPARQL queries"""

import logging
import hashlib
from typing import Optional
from SPARQLWrapper import SPARQLWrapper, JSON, TURTLE, POST, GET
from SPARQLWrapper.SPARQLExceptions import SPARQLWrapperException, EndPointNotFound
import httpx

from semantic_model_provider.config import (
    FUSEKI_URL,
    FUSEKI_DATASET,
    FUSEKI_USER,
    FUSEKI_PASSWORD
)

logger = logging.getLogger(__name__)


class FusekiClient:
    """Client for Apache Jena Fuseki SPARQL endpoint"""
    
    def __init__(self):
        self.endpoint = f"{FUSEKI_URL}/{FUSEKI_DATASET}/sparql"
        self.sparql = SPARQLWrapper(self.endpoint)
        
        # Configure authentication if provided
        
        if FUSEKI_USER and FUSEKI_PASSWORD:
            self.sparql.setHTTPAuth("BASIC")
            self.sparql.setCredentials(FUSEKI_USER, FUSEKI_PASSWORD)
            logger.info(f"Fuseki authentication configured for user: {FUSEKI_USER}")
        
        logger.info(f"Fuseki client initialized: {self.endpoint}")
    
    async def check_health(self) -> bool:
        """
        Check if Fuseki is reachable and responding.
        Uses the Fuseki ping endpoint.
        """
        try:
            ping_url = f"{FUSEKI_URL}/$/ping"
            async with httpx.AsyncClient() as client:
                response = await client.get(ping_url, timeout=5.0)
                if response.status_code == 200:
                    logger.debug("Fuseki health check: OK")
                    return True
                else:
                    logger.warning(f"Fuseki health check failed: {response.status_code}")
                    return False
        except Exception as e:
            logger.error(f"Fuseki health check error: {e}")
            return False
    
    async def execute_construct_query(self, query: str) -> str:
        """
        Execute a CONSTRUCT query and return TTL result.
        
        Args:
            query: SPARQL CONSTRUCT query
            
        Returns:
            TTL string
            
        Raises:
            Exception on query failure
        """
        try:
            self.sparql.setQuery(query)
            self.sparql.setReturnFormat(TURTLE)
            self.sparql.setMethod(POST)
            
            logger.debug(f"Executing CONSTRUCT query: {query[:100]}...")
            results = self.sparql.query()
            ttl_data = results.convert().decode("utf-8")
            
            logger.info(f"CONSTRUCT query successful, TTL size: {len(ttl_data)} bytes")
            return ttl_data
            
        except EndPointNotFound as e:
            logger.error(f"Fuseki endpoint not found: {self.endpoint}")
            raise Exception(f"Fuseki endpoint not reachable: {e}")
        except SPARQLWrapperException as e:
            logger.error(f"SPARQL query error: {e}")
            raise Exception(f"SPARQL query failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error executing CONSTRUCT query: {e}")
            raise
    
    async def execute_select_query(self, query: str) -> list[dict]:
        """
        Execute a SELECT query and return results as list of dicts.
        
        Args:
            query: SPARQL SELECT query
            
        Returns:
            List of result bindings (dicts)
            
        Raises:
            Exception on query failure
        """
        try:
            self.sparql.setQuery(query)
            self.sparql.setReturnFormat(JSON)
            self.sparql.setMethod(POST)
            
            logger.debug(f"Executing SELECT query: {query[:100]}...")
            results = self.sparql.query().convert()
            
            bindings = results["results"]["bindings"]
            logger.info(f"SELECT query successful, {len(bindings)} results")
            
            return bindings
            
        except EndPointNotFound as e:
            logger.error(f"Fuseki endpoint not found: {self.endpoint}")
            raise Exception(f"Fuseki endpoint not reachable: {e}")
        except SPARQLWrapperException as e:
            logger.error(f"SPARQL query error: {e}")
            raise Exception(f"SPARQL query failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error executing SELECT query: {e}")
            raise
    
    def generate_etag(self, content: str) -> str:
        """
        Generate ETag from content hash.
        
        Args:
            content: Content to hash
            
        Returns:
            ETag string (MD5 hash)
        """
        content_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
        return f'"{content_hash}"'
