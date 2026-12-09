from fastapi import FastAPI
import logging
import uvicorn

from semantic_model_provider.health import router as health_router, set_fuseki_client as health_set_client
from semantic_model_provider.api_routes import router as api_router, set_fuseki_client as api_set_client
from semantic_model_provider.logger import setup_logging
from semantic_model_provider.fuseki_client import FusekiClient

# Configure logging
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Semantic Model Provider Service",
    description="REST API for providing QualiTact semantic models from Apache Jena Fuseki",
    version="0.1.0"
)

# CORS and compression are handled by Nginx reverse proxy

# Include routers
app.include_router(health_router)
app.include_router(api_router)

# Instantiate Fuseki client
fuseki = FusekiClient()

# Make Fuseki client available for health checks and API routes
health_set_client(fuseki)
api_set_client(fuseki)


@app.on_event("startup")
async def startup_event():
    """Startup event: Check Fuseki connectivity"""
    logger.info("Starting Semantic Model Provider Service...")
    
    try:
        is_connected = await fuseki.check_health()
        if is_connected:
            logger.info("Fuseki connection verified successfully")
        else:
            logger.warning("Fuseki is not reachable during startup - service will start but may not function properly")
    except Exception as e:
        logger.error(f"Failed to verify Fuseki connection during startup: {e}")
        logger.warning("Service will start but endpoints may not work properly")


@app.on_event("shutdown")
async def shutdown_event():
    """Shutdown event"""
    logger.info("Shutting down Semantic Model Provider Service...")


def main():
    """Main entry point for the service"""
    uvicorn.run(
        "semantic_model_provider.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False  # Set to True for development
    )


if __name__ == "__main__":
    main()
