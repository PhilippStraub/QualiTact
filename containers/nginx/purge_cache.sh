#!/bin/sh
# Nginx Cache Purge Script
# Removes all cached content from nginx cache directory

set -e

CACHE_DIR="/var/cache/nginx"

if [ -d "$CACHE_DIR" ]; then
    echo "Purging nginx cache: $CACHE_DIR"
    
    # Remove all cache files (keep directory structure)
    find "$CACHE_DIR" -type f -delete
    
    # Get remaining file count
    REMAINING=$(find "$CACHE_DIR" -type f | wc -l)
    
    echo "Cache purged successfully. Remaining files: $REMAINING"
    exit 0
else
    echo "Cache directory not found: $CACHE_DIR"
    exit 1
fi
