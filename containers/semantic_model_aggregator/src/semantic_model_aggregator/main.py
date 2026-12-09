from fastapi import FastAPI
from semantic_model_aggregator.health import router as health_router, set_aggregator
from semantic_model_aggregator.logger import setup_logging
from semantic_model_aggregator.aggregator import Aggregator
import logging
import asyncio
import uvicorn

# Logging konfigurieren
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="Semantic Model Aggregator")
app.include_router(health_router)

# Aggregator instanziieren
aggregator = Aggregator()

# Aggregator für Health-Checks verfügbar machen
set_aggregator(aggregator)

# Startup Event: Aggregator starten
@app.on_event("startup")
async def startup_event():
    logger.info("Starte Aggregator als Hintergrundtask...")
    
    async def start_aggregator_with_error_handling():
        try:
            await aggregator.start()
        except Exception as e:
            logger.error(f"Kritischer Fehler im Aggregator: {e}")
            # Service bleibt am Leben für Health-Checks, aber Aggregator ist down
    
    asyncio.create_task(start_aggregator_with_error_handling())

def main():
    uvicorn.run("semantic_model_aggregator.main:app", host="0.0.0.0", port=8000, reload=True)

if __name__ == "__main__":
    main()
