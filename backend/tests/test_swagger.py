import pytest
from httpx import ASGITransport, AsyncClient

from main import create_app


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
async def client(app):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        follow_redirects=False,
    ) as ac:
        yield ac


@pytest.mark.asyncio
async def test_swagger_docs_available(client):
    """Verify Swagger UI HTML is served at /docs."""
    resp = await client.get("/docs")
    assert resp.status_code == 200
    assert "swagger-ui" in resp.text.lower() or "html" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_openapi_schema_contains_security_schemes(client):
    """Verify OpenAPI JSON schema defines BearerAuth and ApiKeyAuth for Swagger testing."""
    resp = await client.get("/openapi.json")
    assert resp.status_code == 200
    data = resp.json()
    assert data["openapi"].startswith("3.")
    assert "components" in data
    assert "securitySchemes" in data["components"]
    assert "BearerAuth" in data["components"]["securitySchemes"]
    assert "ApiKeyAuth" in data["components"]["securitySchemes"]
    assert data["components"]["securitySchemes"]["BearerAuth"]["type"] == "http"
    assert data["components"]["securitySchemes"]["ApiKeyAuth"]["type"] == "apiKey"


@pytest.mark.asyncio
async def test_swagger_aliases_redirect(client):
    """Verify /api/docs and /api/openapi.json redirect to /docs and /openapi.json."""
    resp_docs = await client.get("/api/docs")
    assert resp_docs.status_code in (302, 307)
    assert resp_docs.headers["location"] == "/docs"

    resp_openapi = await client.get("/api/openapi.json")
    assert resp_openapi.status_code in (302, 307)
    assert resp_openapi.headers["location"] == "/openapi.json"


@pytest.mark.asyncio
async def test_redoc_available(client):
    """Verify ReDoc documentation endpoint is served at /redoc."""
    resp = await client.get("/redoc")
    assert resp.status_code == 200
    assert "redoc" in resp.text.lower() or "html" in resp.headers.get("content-type", "")
