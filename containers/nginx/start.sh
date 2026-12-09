#!/bin/sh
# Start script for nginx container
# Runs both nginx and cache manager service

set -e

echo "Starting Nginx Cache Manager service..."
python3 /usr/local/bin/cache_manager.py &
CACHE_MANAGER_PID=$!

echo "Starting Nginx..."
nginx -g 'daemon off;' &
NGINX_PID=$!

# Exit as soon as either process dies, so Docker's restart policy
# (restart: unless-stopped) actually retries the container. `wait` on
# both PIDs used to block until the LAST one exited, so a crashed nginx
# (e.g. upstream host not yet resolvable at boot) left cache_manager
# running forever - the container stayed "Up" but nginx was dead and
# never came back.
while kill -0 "$NGINX_PID" 2>/dev/null && kill -0 "$CACHE_MANAGER_PID" 2>/dev/null; do
    sleep 1
done

kill "$NGINX_PID" "$CACHE_MANAGER_PID" 2>/dev/null
wait "$NGINX_PID" 2>/dev/null
exit $?
