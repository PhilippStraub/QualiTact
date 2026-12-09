from fastapi import FastAPI
from score_analysis_project.health import router as health_router, set_analyzer
from score_analysis_project.logger import setup_logging
from score_analysis_project.analyzer_service import ScoreAnalyzer
import logging
import asyncio
import traceback
import uvicorn

# Logging konfigurieren
setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="Score Analysis Service (Tactics x Tactics)")
app.include_router(health_router)

# Analyzer instanziieren
analyzer = ScoreAnalyzer()

# Analyzer für Health-Checks verfügbar machen
set_analyzer(analyzer)

# Startup Event: Analyzer starten
@app.on_event("startup")
async def startup_event():
    logger.info("Starte Score Analyzer als Hintergrundtask...")
    
    async def start_analyzer_with_error_handling():
        try:
            await analyzer.start()
        except Exception as e:
            logger.error(f"Kritischer Fehler im Analyzer: {e}")
            logger.error(f"Traceback:\n{traceback.format_exc()}")
            # Service bleibt am Leben für Health-Checks, aber Analyzer ist down
    
    asyncio.create_task(start_analyzer_with_error_handling())

def main():
    uvicorn.run("score_analysis_project.main:app", host="0.0.0.0", port=8000, reload=True)

if __name__ == "__main__":
    main()
