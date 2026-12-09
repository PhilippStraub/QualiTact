from fastapi import FastAPI
from foundational_semantic_model_generator.health import router as health_router, set_generator
from foundational_semantic_model_generator.logger import setup_logging
from foundational_semantic_model_generator.generator import Generator
import logging
import asyncio
import uvicorn

# Logging konfigurieren
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="Foundational Semantic Model Generator")
app.include_router(health_router)

# Generator instanziieren
generator = Generator()

# Generator für Health-Checks verfügbar machen
set_generator(generator)

# Startup Event: Generator starten
@app.on_event("startup")
async def startup_event():
    logger.info("Starte Foundational Generator als Hintergrundtask...")
    
    async def start_generator_with_error_handling():
        try:
            await generator.start()
        except Exception as e:
            logger.error(f"Kritischer Fehler im Generator: {e}")
            # Service bleibt am Leben für Health-Checks, aber Generator ist down
    
    asyncio.create_task(start_generator_with_error_handling())

def main():
    uvicorn.run("foundational_semantic_model_generator.main:app", host="0.0.0.0", port=8000, reload=True)

if __name__ == "__main__":
    main()
