# QualiTact Nginx Reverse Proxy

This directory contains the Nginx reverse proxy configuration that serves as the API gateway for the QualiTact system.

## Overview

Nginx acts as a reverse proxy and API gateway, providing:
- **Unified API endpoint** for frontend-backend communication
- **Rate limiting** for public endpoints (100 requests/minute/IP)
- **Response caching** for GET requests (24-hour TTL)
- **CORS handling** at the gateway level
- **Network isolation** between public and internal services
- **URL path normalization** for consistent external API

## Architecture

```
┌─────────────┐
│   Browser   │
└──────┬──────┘
       │ HTTP
       ▼
┌─────────────────────┐
│   Nginx (Port 80)   │  ◄── frontend-network
│  Reverse Proxy      │
└──────┬──────────────┘
       │
       │ ◄── backend-network
       │
       ├──► semantic-model-provider:8000
       ├──► complementary-data-provider:8000
       ├──► complementary-data-receptor:8000
       ├──► semantic-model-data-receptor:8000
       ├──► score-csv-provider:8000
       └──► semantic-model-status-manager:8000
```

### Network Isolation

**Frontend Network:**
- Nginx (accessible from host)
- External access only to Nginx port 80

**Backend Network:**
- All microservices
- Infrastructure (MongoDB, RabbitMQ, Fuseki)
- Internal service-to-service communication
- No direct external access

## Routing Table

### Public Endpoints (`/api/*`)

| External Path | Internal Service | Internal Path | Cache | Rate Limit |
|---------------|------------------|---------------|-------|------------|
| `GET /api/health` | semantic-model-provider | `/health` | No | Yes |
| `GET /api/model` | semantic-model-provider | `/api/model` | 24h | Yes |
| `GET /api/model/quality-attributes` | semantic-model-provider | `/api/model/quality-attributes` | 24h | Yes |
| `GET /api/model/quality-attributes/{id}` | complementary-data-provider | `/api/model/quality-attributes/{id}` | 1h | Yes |
| `GET /api/model/quality-attributes/{id}/definition` | complementary-data-provider | `/api/model/quality-attributes/{id}/definition` | 1h | Yes |
| `GET /api/model/tactics` | semantic-model-provider | `/api/model/tactics` | 24h | Yes |
| `GET /api/model/tactics/{id}` | complementary-data-provider | `/api/model/tactics/{id}` | 1h | Yes |
| `GET /api/model/tactics/{id}/definition` | complementary-data-provider | `/api/model/tactics/{id}/definition` | 1h | Yes |
| `GET /api/model/tactics/{id}/examples` | complementary-data-provider | `/api/model/tactics/{id}/examples` | 1h | Yes |
| `GET /api/model/tactics/design-tactics` | semantic-model-provider | `/api/model/tactics/design-tactics` | 24h | Yes |
| `GET /api/model/tactics/implementation-tactics` | semantic-model-provider | `/api/model/tactics/implementation-tactics` | 24h | Yes |

### Admin Endpoints (`/api/admin/*`)

| External Path | Internal Service | Internal Path | Method | Cache |
|---------------|------------------|---------------|--------|-------|
| `GET /api/admin/health` | semantic-model-provider | `/health` | GET | No |
| `POST /api/admin/model/update` | semantic-model-data-receptor | `/model/update` | POST | No |
| `GET /api/admin/model/update/status` | semantic-model-status-manager | `/model/update/status` | GET | No |
| `GET /api/admin/model/csv` | score-csv-provider | `/model/csv` | GET | No |
| `GET /api/admin/model/csv/version` | score-csv-provider | `/model/csv/version` | GET | No |
| `GET /api/admin/model/cache/stats` | semantic-model-provider | `/api/model/cache/stats` | GET | No |
| `POST /api/admin/model/cache/clear` | semantic-model-provider | `/api/model/cache/clear` | POST | No |
| `PUT /api/admin/model/quality-attributes/{id}/definition` | complementary-data-receptor | `/api/model/quality-attributes/{id}/definition` | PUT | No |
| `PUT /api/admin/model/tactics/{id}/definition` | complementary-data-receptor | `/api/model/tactics/{id}/definition` | PUT | No |
| `POST /api/admin/model/tactics/{id}/examples` | complementary-data-receptor | `/api/model/tactics/{id}/examples` | POST | No |
| `PUT /api/admin/model/tactics/{id}/examples/{eid}` | complementary-data-receptor | `/api/model/tactics/{id}/examples/{eid}` | PUT | No |
| `DELETE /api/admin/model/tactics/{id}/examples/{eid}` | complementary-data-receptor | `/api/model/tactics/{id}/examples/{eid}` | DELETE | No |

### Frontend

| Path | Location | Description |
|------|----------|-------------|
| `/` | `/usr/share/nginx/html/index.html` | Frontend SPA |
| `/index.html` | `/usr/share/nginx/html/index.html` | Frontend entry point |
| `/js/*`, `/style.css` | `/usr/share/nginx/html/*` | Static assets |

## Configuration Files

- **`nginx.conf`** - Main Nginx configuration with routing, caching, rate limiting
- **`Dockerfile`** - Container build configuration
- **`openapi.yaml`** - Aggregated OpenAPI specification for external API
- **`test_endpoints.ps1`** - PowerShell test script for all endpoints

## Features

### 1. Rate Limiting

Public endpoints are rate-limited to **100 requests per minute per IP address**:

```nginx
limit_req_zone $binary_remote_addr zone=public_api_limit:10m rate=100r/m;
```

- Burst allowance: 20 requests
- `429 Too Many Requests` response when exceeded
- Admin endpoints are not rate-limited

### 2. Caching

GET requests are cached with the following strategy:

```nginx
proxy_cache_path /var/cache/nginx levels=1:2 keys_zone=api_cache:10m max_size=100m inactive=24h;
```

- **Full model (`/api/model`)**: 24-hour cache
- **Detailed resources (tactics, QAs)**: 1-hour cache
- **Cache-Control headers** respected
- **X-Cache-Status header** added: `HIT` or `MISS`
- **ETag support** for conditional requests

### 3. CORS

CORS headers are added at the Nginx level:

```nginx
Access-Control-Allow-Origin: *
Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS
Access-Control-Allow-Headers: Content-Type, Authorization
```

Backend services no longer need CORS middleware.

### 4. Compression

Gzip compression is enabled for:
- `application/json`
- `application/rdf+xml`
- `text/turtle`
- Minimum size: 1000 bytes

Backend services no longer need compression middleware.

### 5. Security Headers

Standard security headers are added to all responses:

```nginx
X-Content-Type-Options: nosniff
X-Frame-Options: SAMEORIGIN
X-XSS-Protection: 1; mode=block
```

### 6. Health Monitoring

Nginx container has built-in health check:

```dockerfile
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost/api/health || exit 1
```

## Usage

### Starting the System

```powershell
# From the containers directory
docker-compose up -d

# Check Nginx logs
docker-compose logs -f nginx

# Check all services are healthy
docker-compose ps
```

### Testing Endpoints

```powershell
# Run the comprehensive test script
.\nginx\test_endpoints.ps1

# Test a single endpoint
Invoke-WebRequest -Uri "http://localhost/api/health"

# Check cache behavior
Invoke-WebRequest -Uri "http://localhost/api/model" | Select-Object -ExpandProperty Headers
```

### Viewing API Documentation

The aggregated OpenAPI specification is available at:
- **Specification**: `http://localhost/openapi.yaml`

To view with Swagger UI, you can use:

```powershell
# Serve the spec file locally
docker run -p 8080:8080 -e SWAGGER_JSON=/openapi.yaml -v ${PWD}/nginx/openapi.yaml:/openapi.yaml swaggerapi/swagger-ui
```

Then open: `http://localhost:8080`

### Clearing Cache

> ⚠️ **There are TWO independent cache layers.** Clearing only one is the most
> common cause of "I updated the model but still get the old one":
>
> | Layer | Where | TTL | Cleared by |
> |-------|-------|-----|------------|
> | Nginx `proxy_cache` | nginx container, `/var/cache/nginx` (named volume `nginx_cache`) | 24h | `POST /api/admin/cache/purge` |
> | Provider in-memory cache | `semantic-model-provider` RAM | 24h (`CACHE_DURATION_SECONDS`) | `POST /api/admin/model/cache/clear` |
>
> Requesting the backend directly (`http://localhost:8009/api/model`) bypasses
> Nginx and only ever shows the provider layer — so a stale Nginx cache is
> invisible there. Always verify *through* Nginx via the `X-Cache-Status` header.

```powershell
# Recommended: clears BOTH layers in one call
# (provider clears its own cache and then purges the Nginx gateway cache)
Invoke-WebRequest -Uri "http://localhost/api/admin/model/cache/clear" -Method POST

# Nginx gateway cache only
Invoke-WebRequest -Uri "http://localhost/api/admin/cache/purge" -Method POST

# Verify the response is served fresh (expect MISS right after a purge)
(Invoke-WebRequest -Uri "http://localhost/api/model").Headers['X-Cache-Status']

# Manual fallback (e.g. if the gateway is misbehaving)
docker exec nginx sh /usr/local/bin/purge_cache.sh
```

> ℹ️ A `docker-compose restart nginx` does **not** clear the cache — it lives in
> the persistent `nginx_cache` volume and survives container restarts. Use the
> purge endpoint or `purge_cache.sh` instead.

### Monitoring Logs

```powershell
# Nginx access logs
docker exec nginx tail -f /var/log/nginx/access.log

# Nginx error logs
docker exec nginx tail -f /var/log/nginx/error.log

# Watch for cache hits/misses
docker exec nginx tail -f /var/log/nginx/access.log | Select-String "X-Cache-Status"
```

## Development vs Production

### Development Mode (Current)

- All service ports exposed for debugging
- CORS allows all origins (`*`)
- No authentication on admin endpoints
- Rate limiting is lenient (100/min)
- Detailed error messages

### Production Considerations

1. **Remove direct port mappings** from backend services in docker-compose.yaml
2. **Enable HTTPS** (TLS/SSL certificates)
3. **Implement authentication** (OAuth 2.0 with GitHub)
4. **Restrict CORS origins** to known domains
5. **Tighten rate limits** (e.g., 10-20 requests/minute)
6. **Add API keys** for admin endpoints
7. **Enable detailed logging** to external systems (ELK stack)
8. **Add monitoring** (Prometheus + Grafana)
9. **Set up alerts** for rate limit violations
10. **Use read-only volumes** for frontend assets

## Troubleshooting

### Service Communication Issues

If backend services can't communicate:

```powershell
# Check Docker networks
docker network ls
docker network inspect containers_backend-network

# Ensure services are on the correct network
docker-compose ps
```

### Nginx Configuration Errors

```powershell
# Test configuration syntax
docker exec nginx nginx -t

# Reload configuration without restart
docker exec nginx nginx -s reload

# View full configuration
docker exec nginx cat /etc/nginx/nginx.conf
```

### Frontend Not Loading

```powershell
# Check if frontend files are mounted
docker exec nginx ls -la /usr/share/nginx/html/

# Check Nginx default server logs
docker exec nginx cat /var/log/nginx/error.log
```

### Rate Limiting Not Working

```powershell
# Check rate limit zone in Nginx config
docker exec nginx nginx -T | grep limit_req

# Monitor rate limit hits in logs
docker exec nginx tail -f /var/log/nginx/error.log | grep limiting
```

## File Structure

```
containers/nginx/
├── Dockerfile              # Nginx container build configuration
├── nginx.conf              # Main Nginx configuration
├── openapi.yaml            # Aggregated OpenAPI specification
├── test_endpoints.ps1      # Endpoint testing script
└── README.md               # This file
```

## Related Documentation

- [Endpoint Overview](../../../04_Research/04_QualiTact-Project-Analysis/05_API%20QualiTact/endpoint-overview.md)
- [Docker Compose Configuration](../docker-compose.yaml)
- [Semantic Model Provider API Design](../semantic_model_provider/API_DESIGN.md)

## Future Enhancements

- [ ] Implement OAuth 2.0 authentication with GitHub
- [ ] Add Prometheus metrics endpoint (`/metrics`)
- [ ] Implement request/response logging to ELK stack
- [ ] Add WebSocket support for real-time updates
- [ ] Implement API versioning (e.g., `/api/v1/`, `/api/v2/`)
- [ ] Add GraphQL endpoint as alternative to REST
- [ ] Implement request ID tracking for distributed tracing
- [ ] Add A/B testing support with traffic splitting
- [ ] Implement circuit breaker pattern for backend services
- [ ] Add gRPC gateway support

## License

Copyright (c) 2026 QualiTact Project - MIT License
