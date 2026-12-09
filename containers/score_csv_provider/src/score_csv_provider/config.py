import os
import sys

# MongoDB Configuration
MONGODB_URL = os.getenv("MONGODB_URL")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "qualitact")

# GridFS Collection Identifier (used by score_csv_receptor)
GRIDFS_COLLECTION_ID = "qualitact_scores"

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Validation of critical environment variables
missing_vars = []

if not MONGODB_URL:
    missing_vars.append("MONGODB_URL")

if missing_vars:
    print(f"ERROR: Missing environment variables: {', '.join(missing_vars)}")
    print("Please set the required environment variables.")
    sys.exit(1)
