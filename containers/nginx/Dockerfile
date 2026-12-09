FROM nginx:alpine

# Install curl for health checks and Python for cache manager
RUN apk add --no-cache curl python3 py3-pip

# Install Python dependencies for cache manager
RUN pip3 install --no-cache-dir fastapi uvicorn httpx --break-system-packages

# Copy cache management files
COPY purge_cache.sh /usr/local/bin/purge_cache.sh
RUN chmod +x /usr/local/bin/purge_cache.sh

COPY cache_manager.py /usr/local/bin/cache_manager.py

# Copy nginx configuration
COPY nginx.conf /etc/nginx/nginx.conf

# Create directories for API docs (separate from frontend volume mount)
RUN mkdir -p /usr/share/nginx/api-docs/swagger-ui

# Copy OpenAPI specification to separate directory
COPY openapi.yaml /usr/share/nginx/api-docs/openapi.yaml

# Copy Swagger UI to separate directory
COPY swagger-ui.html /usr/share/nginx/api-docs/swagger-ui/index.html

# Create cache directory
RUN mkdir -p /var/cache/nginx && \
    chown -R nginx:nginx /var/cache/nginx

# Expose HTTP port
EXPOSE 80

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost/api/health || exit 1

# Start script that runs both nginx and cache manager
COPY start.sh /usr/local/bin/start.sh
RUN chmod +x /usr/local/bin/start.sh

CMD ["/usr/local/bin/start.sh"]
