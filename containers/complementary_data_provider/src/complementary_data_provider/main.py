"""
Complementary Data Provider Service

Main entry point for the FastAPI service that provides complementary data
(tactics and quality attributes) from MongoDB.
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
import uvicorn

from complementary_data_provider.logger import setup_logger
from complementary_data_provider.mongodb_client import MongoDBClient
from complementary_data_provider import api_routes, health

# Setup logging
logger = setup_logger()

# MongoDB client instance
mongodb_client = MongoDBClient()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events
    """
    # Startup
    logger.info("Starting Complementary Data Provider service...")
    
    try:
        # Connect to MongoDB
        await mongodb_client.connect()
        
        # Set MongoDB client in route modules
        api_routes.set_mongodb_client(mongodb_client)
        health.set_mongodb_client(mongodb_client)
        
        logger.info("Complementary Data Provider service started successfully")
        
    except Exception as e:
        logger.error(f"Failed to start service: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down Complementary Data Provider service...")
    
    # Close MongoDB connection
    await mongodb_client.close()
    
    logger.info("Complementary Data Provider service stopped")


# Create FastAPI app
app = FastAPI(
    title="Complementary Data Provider",
    description="Service for providing complementary data (tactics and quality attributes) from MongoDB",
    version="0.1.0",
    lifespan=lifespan
)

# CORS is handled by Nginx reverse proxy

# Include routers
app.include_router(health.router)
app.include_router(api_routes.internal_router)
app.include_router(api_routes.public_router)


def main():
    """Main entry point for the service"""
    uvicorn.run(
        "complementary_data_provider.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_config=None  # Use our custom logging configuration
    )


if __name__ == "__main__":
    main()
