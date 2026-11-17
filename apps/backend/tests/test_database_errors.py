import asyncio
import json
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.api.deps import get_current_user
from app.db.session import get_db
from app.main import app


class MissingTable(Exception):
    sqlstate = "42P01"


@pytest.mark.parametrize("error,expected", [
    (ProgrammingError("SELECT hidden", {"secret": "private"}, MissingTable()), "scripts/migrate.sh"),
    (OperationalError("SELECT hidden", {"secret": "private"}, Exception()), "PostgreSQL"),
])
def test_database_error_is_actionable_and_has_cors(error, expected):
    def unavailable_db():
        raise error
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="admin")
    app.dependency_overrides[get_db] = unavailable_db
    async def invoke():
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
                 "path": "/api/v1/production-optimization/overview", "raw_path": b"/api/v1/production-optimization/overview",
                 "query_string": b"", "headers": [(b"host", b"testserver"), (b"origin", b"http://localhost:3000")],
                 "server": ("testserver", 80), "client": ("127.0.0.1", 1234), "root_path": ""}
        messages = []
        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}
        async def send(message):
            messages.append(message)
        await app(scope, receive, send)
        return messages
    try:
        messages = asyncio.run(invoke())
        start = next(m for m in messages if m["type"] == "http.response.start")
        assert start["status"] == 503
        assert (b"access-control-allow-origin", b"http://localhost:3000") in start["headers"]
        body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body").decode()
        assert expected in json.loads(body)["detail"]
        assert "private" not in body and "SELECT hidden" not in body
    finally:
        app.dependency_overrides.clear()
