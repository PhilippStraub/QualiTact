from fastapi import FastAPI
from semantic_model_data_receptor.health import router as health_router, set_dispatcher as set_health_dispatcher
from semantic_model_data_receptor.api import router as api_router, set_dispatcher as set_api_dispatcher
from semantic_model_data_receptor.logger import setup_logging
from semantic_model_data_receptor.dispatcher_service import DataDispatcher
import logging
import asyncio
import traceback
import uvicorn

# Logging konfigurieren
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Semantic Model Data Receptor",
    description=(
        "Microservice for receiving semantic model updates via REST API and "
        "distributing them to processing queues"
    ),
    version="0.1.0"
)

# Include routers
app.include_router(health_router)
app.include_router(api_router)

# Dispatcher instanziieren
dispatcher = DataDispatcher()

# Dispatcher für Health-Checks und API verfügbar machen
set_health_dispatcher(dispatcher)
set_api_dispatcher(dispatcher)


# Startup Event: Dispatcher starten
@app.on_event("startup")
async def startup_event():
    logger.info("Starting Semantic Model Data Receptor...")
    logger.info("Initializing Data Dispatcher as background task...")
    
    async def start_dispatcher_with_error_handling():
        try:
            await dispatcher.start()
        except Exception as e:
            logger.error(f"Critical error in Dispatcher: {e}")
            logger.error(f"Traceback:\n{traceback.format_exc()}")
            # Service bleibt am Leben für Health-Checks, aber Dispatcher ist down
    
    asyncio.create_task(start_dispatcher_with_error_handling())


# Shutdown Event: Dispatcher schließen
@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down Semantic Model Data Receptor...")
    await dispatcher.close()


def main():
    uvicorn.run(
        "semantic_model_data_receptor.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )


if __name__ == "__main__":
    main()
