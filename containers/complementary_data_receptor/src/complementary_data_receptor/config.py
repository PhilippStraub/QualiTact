import os
import sys

# MongoDB Configuration
MONGODB_URL = os.getenv("MONGODB_URL")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "qualitact")

# Collections
TACTICS_COLLECTION = "tactics"
QUALITY_ATTRIBUTES_COLLECTION = "quality_attributes"

# RabbitMQ Configuration
RABBITMQ_URL = os.getenv("RABBITMQ_URL")
UPDATE_INFO_QUEUE = os.getenv("UPDATE_INFO_QUEUE", "update_info_queue")
UPDATE_INFO_DLQ = os.getenv("UPDATE_INFO_DLQ", "update_info_dlq")
# Use same DLX as semantic_model_aggregator for consistency
DEAD_LETTER_EXCHANGE = "aggregator_dlx"

# Semantic Model Provider Configuration
SEMANTIC_MODEL_PROVIDER_URL = os.getenv("SEMANTIC_MODEL_PROVIDER_URL", "http://semantic-model-provider:8000")

# Nginx Configuration
NGINX_URL = os.getenv("NGINX_URL", "http://nginx:80")

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Validation of critical environment variables
missing_vars = []

if not MONGODB_URL:
    missing_vars.append("MONGODB_URL")

if not RABBITMQ_URL:
    missing_vars.append("RABBITMQ_URL")

if missing_vars:
    print(f"ERROR: Missing environment variables: {', '.join(missing_vars)}")
    print("Please set the required environment variables.")
    sys.exit(1)
