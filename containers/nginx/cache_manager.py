"""
Nginx Cache Management Service
Simple HTTP service for cache purging operations and health check aggregation
"""
import logging
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
import uvicorn
import httpx

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Nginx Cache Manager")

CACHE_DIR = Path("/var/cache/nginx")
PURGE_SCRIPT = Path("/usr/local/bin/purge_cache.sh")

# Public service endpoints for health checks
SEMANTIC_MODEL_PROVIDER_URL = "http://semantic-model-provider:8000/health"
COMPLEMENTARY_DATA_PROVIDER_URL = "http://complementary-data-provider:8000/health"

# Infrastructure endpoints for admin health checks
INFRASTRUCTURE_ENDPOINTS = {
    "mongodb": "http://mongodb:27017",
    "jena-fuseki": "http://jena-fuseki:3030/$/ping",
    "rabbitmq": "http://rabbitmq:15672/api/healthchecks/node"
}

# All service endpoints for admin health checks
SERVICE_ENDPOINTS = {
    "semantic-model-provider": "http://semantic-model-provider:8000/health",
    "complementary-data-provider": "http://complementary-data-provider:8000/health",
    "complementary-data-receptor": "http://complementary-data-receptor:8000/health",
    "semantic-model-aggregator": "http://semantic-model-aggregator:8000/health",
    "semantic-model-generator": "http://semantic-model-generator:8000/health",
    "semantic-model-data-receptor": "http://semantic-model-data-receptor:8000/health",
    "semantic-model-status-manager": "http://semantic-model-status-manager:8000/health",
    "foundational-semantic-model-generator": "http://foundational-semantic-model-generator:8000/health",
    "score-analysis-project": "http://score-analysis-project:8000/health",
    "score-analysis-project-tacxtac": "http://score-analysis-project-tacxtac:8000/health",
    "score-csv-receptor": "http://score-csv-receptor:8000/health",
    "score-csv-provider": "http://score-csv-provider:8000/health"
}


@app.post("/purge")
async def purge_cache():
    """
    Purge all nginx cache contents
    Only accessible from internal Docker network
    """
    try:
        if not PURGE_SCRIPT.exists():
            raise HTTPException(status_code=500, detail="Purge script not found")
        
        # Execute purge script
        result = subprocess.run(
            [str(PURGE_SCRIPT)],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0:
            logger.info(f"Cache purged successfully: {result.stdout}")
            return JSONResponse({
                "status": "success",
                "message": "Cache purged successfully",
                "output": result.stdout.strip()
            })
        else:
            logger.error(f"Cache purge failed: {result.stderr}")
            raise HTTPException(
                status_code=500,
                detail=f"Cache purge failed: {result.stderr}"
            )
            
    except subprocess.TimeoutExpired:
        logger.error("Cache purge timeout")
        raise HTTPException(status_code=500, detail="Cache purge timeout")
    except Exception as e:
        logger.error(f"Cache purge error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    """Health check endpoint for cache manager itself"""
    return {"status": "healthy"}


@app.get("/aggregate-health")
async def aggregate_health():
    """
    Aggregate health check for public-facing services
    Queries both semantic-model-provider and complementary-data-provider
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    health_results = []
    
    async with httpx.AsyncClient(timeout=5.0) as client:
        # Check semantic-model-provider
        try:
            response = await client.get(SEMANTIC_MODEL_PROVIDER_URL)
            if response.status_code == 200:
                data = response.json()
                # Extract health info from semantic-model-provider response
                health_results.append({
                    "service": "semantic-model-provider",
                    "status": "ok",
                    "fuseki": data.get("response", {}).get("health", [{}])[0].get("fuseki", "unknown")
                })
            else:
                health_results.append({
                    "service": "semantic-model-provider",
                    "status": "error",
                    "message": f"HTTP {response.status_code}"
                })
        except Exception as e:
            logger.error(f"Error checking semantic-model-provider: {e}")
            health_results.append({
                "service": "semantic-model-provider",
                "status": "error",
                "message": str(e)
            })
        
        # Check complementary-data-provider
        try:
            response = await client.get(COMPLEMENTARY_DATA_PROVIDER_URL)
            if response.status_code == 200:
                data = response.json()
                # Extract health info from complementary-data-provider response
                health_results.append({
                    "service": "complementary-data-provider",
                    "status": "ok",
                    "mongodb": data.get("response", {}).get("health", [{}])[0].get("mongodb", "unknown")
                })
            else:
                health_results.append({
                    "service": "complementary-data-provider",
                    "status": "error",
                    "message": f"HTTP {response.status_code}"
                })
        except Exception as e:
            logger.error(f"Error checking complementary-data-provider: {e}")
            health_results.append({
                "service": "complementary-data-provider",
                "status": "error",
                "message": str(e)
            })
    
    # Calculate metadata
    total_services = len(health_results)
    healthy_services = sum(1 for service in health_results if service.get("status") == "ok")
    unhealthy_services = total_services - healthy_services
    
    return {
        "response": {
            "metadata": {
                "timestamp": timestamp,
                "totalServices": total_services,
                "healthyServices": healthy_services,
                "unhealthyServices": unhealthy_services
            },
            "health": health_results
        }
    }


@app.get("/admin-health")
async def admin_health():
    """
    Aggregated health check for all internal services and infrastructure
    Queries all services and infrastructure components (MongoDB, Fuseki, RabbitMQ)
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    infrastructure_results = []
    service_results = []
    
    healthy_services = 0
    unhealthy_services = 0
    infrastructure_healthy = True
    
    async with httpx.AsyncClient(timeout=5.0) as client:
        # Check infrastructure components
        # MongoDB
        try:
            response = await client.get(INFRASTRUCTURE_ENDPOINTS["mongodb"])
            infrastructure_results.append({
                "name": "mongodb",
                "type": "database",
                "status": "ok",
                "details": {
                    "connection": "connected",
                    "database": "qualitact"
                }
            })
        except Exception as e:
            logger.error(f"Error checking mongodb: {e}")
            infrastructure_results.append({
                "name": "mongodb",
                "type": "database",
                "status": "error",
                "details": {
                    "connection": "not_connected",
                    "error": str(e)
                }
            })
            infrastructure_healthy = False
        
        # Jena Fuseki
        try:
            response = await client.get(INFRASTRUCTURE_ENDPOINTS["jena-fuseki"])
            if response.status_code == 200:
                infrastructure_results.append({
                    "name": "jena-fuseki",
                    "type": "database",
                    "status": "ok",
                    "details": {
                        "connection": "connected",
                        "dataset": "qualiTact"
                    }
                })
            else:
                infrastructure_results.append({
                    "name": "jena-fuseki",
                    "type": "database",
                    "status": "error",
                    "details": {
                        "connection": "not_connected",
                        "error": f"HTTP {response.status_code}"
                    }
                })
                infrastructure_healthy = False
        except Exception as e:
            logger.error(f"Error checking jena-fuseki: {e}")
            infrastructure_results.append({
                "name": "jena-fuseki",
                "type": "database",
                "status": "error",
                "details": {
                    "connection": "not_connected",
                    "error": str(e)
                }
            })
            infrastructure_healthy = False
        
        # RabbitMQ
        try:
            # RabbitMQ management API requires basic auth
            response = await client.get(
                INFRASTRUCTURE_ENDPOINTS["rabbitmq"],
                auth=("admin", "admin")
            )
            if response.status_code == 200:
                infrastructure_results.append({
                    "name": "rabbitmq",
                    "type": "message-broker",
                    "status": "ok",
                    "details": {
                        "connection": "connected",
                        "management": "accessible"
                    }
                })
            else:
                infrastructure_results.append({
                    "name": "rabbitmq",
                    "type": "message-broker",
                    "status": "error",
                    "details": {
                        "connection": "not_connected",
                        "error": f"HTTP {response.status_code}"
                    }
                })
                infrastructure_healthy = False
        except Exception as e:
            logger.error(f"Error checking rabbitmq: {e}")
            infrastructure_results.append({
                "name": "rabbitmq",
                "type": "message-broker",
                "status": "error",
                "details": {
                    "connection": "not_connected",
                    "error": str(e)
                }
            })
            infrastructure_healthy = False
        
        # Check all services
        for service_name, service_url in SERVICE_ENDPOINTS.items():
            try:
                response = await client.get(service_url)
                if response.status_code == 200:
                    data = response.json()
                    health_data = data.get("response", {}).get("health", [{}])[0]
                    
                    # Extract dependencies from health response
                    dependencies = {k: v for k, v in health_data.items() if k != "status"}
                    
                    service_results.append({
                        "name": service_name,
                        "status": "ok",
                        "dependencies": dependencies
                    })
                    healthy_services += 1
                else:
                    service_results.append({
                        "name": service_name,
                        "status": "unhealthy",
                        "dependencies": {
                            "error": f"HTTP {response.status_code}"
                        }
                    })
                    unhealthy_services += 1
            except Exception as e:
                logger.error(f"Error checking {service_name}: {e}")
                service_results.append({
                    "name": service_name,
                    "status": "unhealthy",
                    "dependencies": {
                        "error": str(e)
                    }
                })
                unhealthy_services += 1
    
    total_services = len(SERVICE_ENDPOINTS)
    
    return {
        "response": {
            "metadata": {
                "timestamp": timestamp,
                "totalServices": total_services,
                "healthyServices": healthy_services,
                "unhealthyServices": unhealthy_services,
                "infrastructureStatus": "healthy" if infrastructure_healthy else "unhealthy"
            },
            "infrastructure": infrastructure_results,
            "services": service_results
        }
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8080, log_level="info")
