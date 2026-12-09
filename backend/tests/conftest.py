"""Pytest fixtures for Jewellers Promise Phase 1 backend tests."""

import asyncio
from pathlib import Path
import sys
from typing import Any

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import reset_repository
from app.db.sqlite import DEMO_STORE_ID, SQLiteRepository
from app.main import create_app


class ASGISyncClient:
    """Socket-free synchronous wrapper over httpx.ASGITransport."""

    def __init__(self, app: Any):
        self.app = app

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        async def _send() -> httpx.Response:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app),
                base_url="http://testserver",
            ) as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(_send())

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_jewellers_promise.db"


@pytest.fixture()
def client(db_path: Path):
    repo = SQLiteRepository(db_path=db_path)
    repo.initialize()
    reset_repository(repo)
    app = create_app()
    yield ASGISyncClient(app)
    reset_repository(None)


def get_demo_token(
    client: ASGISyncClient,
    role: str = "owner",
    store_id: str = DEMO_STORE_ID,
    email: str = "meena@jewellerspromise.demo",
) -> str:
    resp = client.post(
        "/api/v1/auth/demo-login",
        json={"email": email, "role": role, "store_id": store_id},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
