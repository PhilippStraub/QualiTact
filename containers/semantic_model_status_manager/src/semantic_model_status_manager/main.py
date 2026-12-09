from fastapi import FastAPI
from semantic_model_status_manager.health import router as health_router, set_consumer as set_health_consumer, set_aggregator as set_health_aggregator
from semantic_model_status_manager.api import router as api_router, set_aggregator as set_api_aggregator
from semantic_model_status_manager.logger import setup_logging
from semantic_model_status_manager.status_aggregator import StatusAggregator
from semantic_model_status_manager.status_consumer import StatusConsumer
import logging
import asyncio
import traceback
import uvicorn

# Logging konfigurieren
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Semantic Model Status Manager",
    description=(
        "Microservice for tracking semantic model creation process status. "
        "Consumes status events via RabbitMQ and provides REST API for status queries."
    ),
    version="0.1.0"
)

# Include routers
app.include_router(health_router)
app.include_router(api_router)

# Aggregator und Consumer instanziieren
aggregator = StatusAggregator()
consumer = StatusConsumer(aggregator)

# Instanzen für Health-Checks und API verfügbar machen
set_health_consumer(consumer)
set_health_aggregator(aggregator)
set_api_aggregator(aggregator)


# Startup Event: Consumer starten
@app.on_event("startup")
async def startup_event():
    logger.info("Starting Semantic Model Status Manager...")
    logger.info("Initializing Status Consumer as background task...")
    
    async def start_consumer_with_error_handling():
        try:
            await consumer.start()
        except Exception as e:
            logger.error(f"Critical error in Consumer: {e}")
            logger.error(f"Traceback:\n{traceback.format_exc()}")
            # Service bleibt am Leben für Health-Checks, aber Consumer ist down
    
    asyncio.create_task(start_consumer_with_error_handling())


# Shutdown Event: Consumer schließen
@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down Semantic Model Status Manager...")
    await consumer.close()


def main():
    uvicorn.run(
        "semantic_model_status_manager.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )


if __name__ == "__main__":
    main()
