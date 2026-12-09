import logging
import sys
from semantic_model_status_manager.config import LOG_LEVEL


def setup_logging():
    """Configure logging for the service"""
    log_level = getattr(logging, LOG_LEVEL.upper(), logging.INFO)
    
    # Root logger konfigurieren
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    # Set log level for aio_pika to WARNING to reduce noise
    logging.getLogger("aio_pika").setLevel(logging.WARNING)
    logging.getLogger("aiormq").setLevel(logging.WARNING)
