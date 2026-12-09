from fastapi import FastAPI
from score_csv_provider.health import router as health_router, set_mongodb_client as health_set_client
from score_csv_provider.api_routes import router as api_router, set_mongodb_client as api_set_client
from score_csv_provider.logger import setup_logging
from score_csv_provider.mongodb_client import MongoDBClient
import logging
import uvicorn

# Configure logging
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Score CSV Provider Service",
    description="Microservice for providing CSV score files from MongoDB GridFS via REST API",
    version="0.1.0"
)

# Include routers
app.include_router(health_router)
app.include_router(api_router)

# Instantiate MongoDB client
mongodb = MongoDBClient()

# Make MongoDB client available for health checks and API routes
health_set_client(mongodb)
api_set_client(mongodb)


@app.on_event("startup")
async def startup_event():
    """Startup event: Connect to MongoDB"""
    logger.info("Starting Score CSV Provider Service...")
    
    try:
        await mongodb.connect()
        logger.info("MongoDB connection established successfully")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB during startup: {e}")
        logger.warning("Service will start but endpoints may not work properly")


@app.on_event("shutdown")
async def shutdown_event():
    """Shutdown event: Close MongoDB connection"""
    logger.info("Shutting down Score CSV Provider Service...")
    await mongodb.close()
    logger.info("MongoDB connection closed")


def main():
    """Main entry point for the service"""
    uvicorn.run(
        "score_csv_provider.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )


if __name__ == "__main__":
    main()
