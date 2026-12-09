import os
import sys

QUALITACT_API_BASE_URL = os.getenv("QUALITACT_API_BASE_URL", "http://nginx:80")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

if not QUALITACT_API_BASE_URL:
    print("ERROR: Missing environment variable: QUALITACT_API_BASE_URL")
    sys.exit(1)
