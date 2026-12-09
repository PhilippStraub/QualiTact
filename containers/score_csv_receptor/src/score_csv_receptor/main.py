from fastapi import FastAPI
from score_csv_receptor.health import router as health_router, set_provider
from score_csv_receptor.logger import setup_logging
from score_csv_receptor.provider_service import CSVProvider
import logging
import asyncio
import traceback
import uvicorn

# Configure logging
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="Score CSV Provider Service")
app.include_router(health_router)

# Instantiate provider
provider = CSVProvider()

# Make provider available for health checks
set_provider(provider)

# Startup Event: Start provider
@app.on_event("startup")
async def startup_event():
    logger.info("Starting CSV Provider as background task...")
    
    async def start_provider_with_error_handling():
        try:
            await provider.start()
        except Exception as e:
            logger.error(f"Critical error in CSV Provider: {e}")
            logger.error(f"Traceback:\n{traceback.format_exc()}")
            # Service stays alive for health checks, but provider is down
    
    asyncio.create_task(start_provider_with_error_handling())

# Shutdown Event: Clean up connections
@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down CSV Provider Service...")
    await provider.stop()

def main():
    uvicorn.run("score_csv_receptor.main:app", host="0.0.0.0", port=8000, reload=True)

if __name__ == "__main__":
    main()
