"""Tests for the API endpoints via FastAPI TestClient."""

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from datasentinel.main import app
from datasentinel.database import init_db, engine
from datasentinel.models import Base


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """Initialize test database before each test."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_health_check():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "DataSentinel"


@pytest.mark.asyncio
async def test_create_and_list_tenants():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create tenant
        response = await client.post("/api/tenants", json={
            "name": "test_tenant",
            "warehouse_dsn": "auto",
            "config": {"zscore_threshold": 3.0}
        })
        assert response.status_code == 200
        tenant = response.json()
        assert tenant["name"] == "test_tenant"
        tenant_id = tenant["id"]

        # List tenants
        response = await client.get("/api/tenants")
        assert response.status_code == 200
        tenants = response.json()
        assert len(tenants) >= 1
        assert any(t["name"] == "test_tenant" for t in tenants)

        # Get tenant by ID
        response = await client.get(f"/api/tenants/{tenant_id}")
        assert response.status_code == 200
        assert response.json()["name"] == "test_tenant"


@pytest.mark.asyncio
async def test_duplicate_tenant_rejected():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/tenants", json={"name": "dup_test"})
        response = await client.post("/api/tenants", json={"name": "dup_test"})
        assert response.status_code == 409


@pytest.mark.asyncio
async def test_stats_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/stats")
        assert response.status_code == 200
        stats = response.json()
        assert "total_tenants" in stats
        assert "open_incidents" in stats


@pytest.mark.asyncio
async def test_tenant_id_required_for_incidents():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/incidents")
        assert response.status_code == 400
