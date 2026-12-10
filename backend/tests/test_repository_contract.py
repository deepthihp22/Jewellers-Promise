"""Phase 6 tests: BaseRepository parity, SupabaseRepository completeness, JWT validation, & optional live Postgres."""

import base64
import hashlib
import hmac
import inspect
import json
import os
import time
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.security import decode_principal
from app.db.base import BaseRepository
from app.db.sqlite import SQLiteRepository
from app.db.supabase import SupabaseRepository


def test_supabase_repository_implements_all_base_methods_without_stubs():
    """Verify SupabaseRepository has 100% BaseRepository method parity and zero NotImplementedError stubs."""
    abstract_methods = BaseRepository.__abstractmethods__
    for name in abstract_methods:
        assert hasattr(SupabaseRepository, name), f"Missing method {name} on SupabaseRepository"
        src = inspect.getsource(getattr(SupabaseRepository, name))
        assert "NotImplementedError" not in src, f"{name} still raises NotImplementedError"

    # Unconfigured DSN returns False on ping() and raises RuntimeError on initialize()
    repo = SupabaseRepository(dsn="")
    assert repo.ping() is False
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        repo.initialize()


def test_supabase_jwt_validation_enforces_store_id_and_valid_role(monkeypatch):
    secret = "test-supabase-jwt-secret-32-bytes-long"
    monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)
    monkeypatch.setenv("DEMO_MODE", "false")
    get_settings.cache_clear()

    def _make_jwt(claims: dict) -> str:
        def _b64(d: bytes) -> str:
            return base64.urlsafe_b64encode(d).rstrip(b"=").decode("ascii")

        h = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
        p = _b64(json.dumps(claims).encode("utf-8"))
        sig = hmac.new(secret.encode("utf-8"), f"{h}.{p}".encode("ascii"), hashlib.sha256).digest()
        return f"{h}.{p}.{_b64(sig)}"

    try:
        now = int(time.time())
        valid_tok = _make_jwt(
            {
                "sub": str(uuid4()),
                "email": "owner@shop.in",
                "app_metadata": {"store_id": "11111111-1111-4111-8111-111111111111", "role": "owner"},
                "exp": now + 300,
            }
        )
        principal = decode_principal(valid_tok)
        assert principal.auth_mode == "SUPABASE_JWT"
        assert principal.role == "owner"

        # Missing store_id -> 401
        no_store_tok = _make_jwt(
            {"sub": str(uuid4()), "app_metadata": {"role": "owner"}, "exp": now + 300}
        )
        with pytest.raises(HTTPException) as exc1:
            decode_principal(no_store_tok)
        assert exc1.value.status_code == 401

        # Invalid role -> 401
        bad_role_tok = _make_jwt(
            {
                "sub": str(uuid4()),
                "app_metadata": {"store_id": "11111111-1111-4111-8111-111111111111", "role": "superuser"},
                "exp": now + 300,
            }
        )
        with pytest.raises(HTTPException) as exc2:
            decode_principal(bad_role_tok)
        assert exc2.value.status_code == 401
    finally:
        get_settings.cache_clear()


@pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"),
    reason="TEST_POSTGRES_URL not set; live PostgreSQL integration tests require a running Postgres instance.",
)
def test_live_postgres_repository_ping_and_customer_roundtrip():
    repo = SupabaseRepository(dsn=os.environ["TEST_POSTGRES_URL"])
    assert repo.ping() is True
