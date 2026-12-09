import os
import sys

# Fuseki Configuration
FUSEKI_URL = os.getenv("FUSEKI_URL")
FUSEKI_DATASET = os.getenv("FUSEKI_DATASET", "qualiTact")
FUSEKI_USER = os.getenv("FUSEKI_USER")
FUSEKI_PASSWORD = os.getenv("FUSEKI_PASSWORD")
GRAPH_URI = os.getenv("GRAPH_URI", "http://example.org/qualitact")

# Complementary Data Provider Configuration
COMPLEMENTARY_DATA_PROVIDER_URL = os.getenv("COMPLEMENTARY_DATA_PROVIDER_URL", "http://complementary-data-provider:8000")

# Nginx Gateway Configuration (for invalidating the gateway's proxy_cache)
NGINX_URL = os.getenv("NGINX_URL", "http://nginx:80")

# Score Thresholds
DEFAULT_MIN_QA_SCORE = float(os.getenv("DEFAULT_MIN_QA_SCORE", "0.1"))
DEFAULT_MIN_TACTIC_SCORE = float(os.getenv("DEFAULT_MIN_TACTIC_SCORE", "0.1"))

# Caching
CACHE_DURATION_SECONDS = int(os.getenv("CACHE_DURATION_SECONDS", "86400"))  # 24 hours

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Validation of critical environment variables
missing_vars = []

if not FUSEKI_URL:
    missing_vars.append("FUSEKI_URL")

if missing_vars:
    print(f"ERROR: Missing environment variables: {', '.join(missing_vars)}")
    print("Please set the required environment variables.")
    sys.exit(1)
