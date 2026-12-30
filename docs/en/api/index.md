# API Documentation

The Kamerplanter REST API follows OpenAPI 3.0. All endpoints are available under `/api/v1/`. Tenant-specific endpoints use `/api/v1/t/{tenant_slug}/`.

## Interactive API Docs (with running backend)

- **Swagger UI**: `http://localhost:8000/api/v1/docs`
- **ReDoc**: `http://localhost:8000/api/v1/redoc`

## In This Section

- [Overview](overview.md) — Base URL, pagination, error format
- [Authentication](authentication.md) — JWT, OAuth2/OIDC
- [Error Handling](error-handling.md) — HTTP status codes, error schema
- [Service Accounts](service-accounts.md) — M2M access via API key
- [MCP Server](mcp-server.md) — external LLM clients as a Kamerplanter tool (REQ-033)
