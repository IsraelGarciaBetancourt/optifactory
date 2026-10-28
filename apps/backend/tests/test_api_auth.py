import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.user import User
from app.services.auth import create_access_token


def request(method: str, path: str, token: str | None = None) -> int:
    async def invoke() -> int:
        headers = [(b"host", b"testserver"), (b"content-type", b"application/json")]
        if token:
            headers.append((b"authorization", f"Bearer {token}".encode()))
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
                 "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"",
                 "headers": headers, "server": ("testserver", 80), "client": ("127.0.0.1", 1234), "root_path": ""}
        messages = []
        async def receive():
            return {"type": "http.request", "body": b"{}", "more_body": False}
        async def send(message):
            messages.append(message)
        await app(scope, receive, send)
        return next(message["status"] for message in messages if message["type"] == "http.response.start")
    return asyncio.run(invoke())


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/v1/production-optimization/overview"),
    ("POST", "/api/v1/production-optimization/runs"),
    ("POST", f"/api/v1/production-optimization/runs/{uuid4()}/experiments"),
    ("GET", f"/api/v1/production-optimization/runs/{uuid4()}/report.xlsx"),
    ("GET", f"/api/v1/production-optimization/runs/{uuid4()}/report.pdf"),
    ("POST", f"/api/v1/datasets/{uuid4()}/activate"),
    ("GET", "/api/v1/etl/overview"),
    ("GET", "/api/v1/production-resources/overview"),
    ("GET", "/api/v1/commercial-data/overview"),
    ("GET", "/api/v1/economic-analysis/overview"),
    ("GET", "/api/v1/machinery-planning/overview"),
    ("GET", "/api/v1/inventory/overview"),
])
def test_module_routes_require_authentication(method: str, path: str) -> None:
    assert request(method, path) in (401, 403)


def test_valid_token_reaches_protected_endpoint() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(id=uuid4(), username="tester", email="test@example.org", hashed_password="unused", role="viewer", is_active=True)
        db.add(user)
        db.commit()
        token = create_access_token(user)
        app.dependency_overrides[get_db] = lambda: db
        try:
            assert request("GET", "/api/v1/production-optimization/overview", token) == 404
            assert request("GET", "/api/v1/production-optimization/overview", "invalid") == 401
        finally:
            app.dependency_overrides.clear()
    engine.dispose()


def test_viewer_can_read_but_only_admin_can_start_jobs_or_change_datasets() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        viewer = User(id=uuid4(), username="viewer", email="viewer@example.org", hashed_password="unused", role="viewer", is_active=True)
        admin = User(id=uuid4(), username="admin", email="admin@example.org", hashed_password="unused", role="admin", is_active=True)
        db.add_all([viewer, admin]); db.commit()
        viewer_token, admin_token = create_access_token(viewer), create_access_token(admin)
        app.dependency_overrides[get_db] = lambda: db
        try:
            assert request("GET", "/api/v1/production-optimization/overview", viewer_token) == 404
            for path in ("/api/v1/production-optimization/runs", f"/api/v1/production-optimization/runs/{uuid4()}/reference", f"/api/v1/production-optimization/runs/{uuid4()}/experiments", f"/api/v1/datasets/{uuid4()}/activate"):
                assert request("POST", path, viewer_token) == 403
            assert request("POST", "/api/v1/production-optimization/runs", admin_token) == 422
            assert request("POST", f"/api/v1/datasets/{uuid4()}/activate", admin_token) == 404
        finally:
            app.dependency_overrides.clear()
    engine.dispose()
