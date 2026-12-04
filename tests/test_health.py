import asyncio

import httpx
import pytest

from app.db.session import get_db
from app.main import app


@pytest.mark.asyncio
async def test_health_check() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "db": "connected"}

        v1_response = await client.get("/api/v1/health")
        assert v1_response.status_code == 200
        assert v1_response.json() == {"status": "ok", "db": "connected"}


@pytest.mark.asyncio
async def test_health_check_returns_503_when_db_fails() -> None:
    async def broken_db():
        class BrokenSession:
            async def execute(self, *args, **kwargs):
                raise ConnectionError("Simulated database failure")
        yield BrokenSession()

    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = broken_db
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            assert response.status_code == 503
            body = response.json()
            assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
            assert "Database connection failed" in body["detail"]
    finally:
        if prev_override:
            app.dependency_overrides[get_db] = prev_override
        else:
            app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_concurrent_health_requests_no_locking_or_leaks() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        responses = await asyncio.gather(*(client.get("/health") for _ in range(15)))
        assert all(r.status_code == 200 for r in responses)
        assert all(r.json() == {"status": "ok", "db": "connected"} for r in responses)
