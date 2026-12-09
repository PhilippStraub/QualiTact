from fastapi import FastAPI
import logging
import asyncio
import uvicorn

from complementary_data_receptor.health import (
    router as health_router,
    set_mongodb_client as health_set_mongodb,
    set_rabbitmq_consumer as health_set_rabbitmq,
    set_sync_service as health_set_sync
)
from complementary_data_receptor.api_routes import (
    router as api_router,
    set_mongodb_client as api_set_mongodb,
    set_cache_invalidator as api_set_cache_invalidator
)
from complementary_data_receptor.logger import setup_logging
from complementary_data_receptor.mongodb_client import MongoDBClient
from complementary_data_receptor.sync_service import SyncService
from complementary_data_receptor.rabbitmq_consumer import RabbitMQConsumer
from complementary_data_receptor.cache_invalidation import CacheInvalidator
from complementary_data_receptor.config import NGINX_URL

# Configure logging
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Complementary Data Receptor Service",
    description="Service for managing complementary data (tactics and quality attributes) synchronized with semantic model",
    version="0.1.0"
)

# CORS is handled by Nginx reverse proxy

# Include routers
app.include_router(health_router)
app.include_router(api_router)

# Instantiate services
mongodb = MongoDBClient()
cache_invalidator = CacheInvalidator(NGINX_URL)
sync_service = None
rabbitmq_consumer = None

# Make services available for health checks and API routes
health_set_mongodb(mongodb)
api_set_mongodb(mongodb)
api_set_cache_invalidator(cache_invalidator)


@app.on_event("startup")
async def startup_event():
    """Startup event: Initialize services and perform initial sync"""
    global sync_service, rabbitmq_consumer
    
    logger.info("Starting Complementary Data Receptor Service...")
    
    try:
        # Connect to MongoDB
        await mongodb.connect()
        logger.info("MongoDB connection established successfully")
        
        # Initialize sync service
        sync_service = SyncService(mongodb)
        health_set_sync(sync_service)
        logger.info("Sync service initialized")
        
        # Perform initial synchronization with semantic_model_provider
        logger.info("Performing initial synchronization with semantic_model_provider...")
        result = await sync_service.perform_full_sync()
        logger.info(
            f"Initial synchronization complete: "
            f"{result['tactics_created']} new tactics, "
            f"{result['quality_attributes_created']} new quality attributes, "
            f"{result['tactics_deleted']} tactics removed, "
            f"{result['quality_attributes_deleted']} quality attributes removed"
        )
        
        # Initialize and start RabbitMQ consumer as background task
        rabbitmq_consumer = RabbitMQConsumer(sync_service)
        health_set_rabbitmq(rabbitmq_consumer)
        
        async def start_consumer_with_error_handling():
            try:
                await rabbitmq_consumer.start()
            except Exception as e:
                logger.error(f"Critical error in RabbitMQ consumer: {e}")
                # Service stays alive for health checks and API, but consumer is down
        
        asyncio.create_task(start_consumer_with_error_handling())
        logger.info("RabbitMQ consumer started as background task")
        
    except Exception as e:
        logger.error(f"Failed to initialize service during startup: {e}")
        logger.warning("Service will start but may not function properly")


@app.on_event("shutdown")
async def shutdown_event():
    """Shutdown event: Close connections"""
    logger.info("Shutting down Complementary Data Receptor Service...")
    
    if rabbitmq_consumer:
        await rabbitmq_consumer.close()
        logger.info("RabbitMQ consumer closed")
    
    await mongodb.close()
    logger.info("MongoDB connection closed")


def main():
    """Main entry point for the service"""
    uvicorn.run(
        "complementary_data_receptor.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )


if __name__ == "__main__":
    main()
