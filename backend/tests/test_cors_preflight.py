"""Focused tests for production CORS preflight and Vercel origin configuration."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


def test_cors_preflight_allows_configured_vercel_origin_and_strips_trailing_slash(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://tolatwin.vercel.app/,http://localhost:3000")
    monkeypatch.setenv("ALLOWED_ORIGIN_REGEX", "")
    get_settings.cache_clear()
    try:
        app = create_app()
        with TestClient(app) as client:
            for path in ("/api/v1/auth/register", "/api/v1/auth/login"):
                resp = client.options(
                    path,
                    headers={
                        "Origin": "https://tolatwin.vercel.app",
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "Content-Type,Authorization",
                    },
                )
                assert resp.status_code == 200
                assert resp.headers.get("access-control-allow-origin") == "https://tolatwin.vercel.app"
                assert resp.headers.get("access-control-allow-credentials") == "true"
                allow_headers = (resp.headers.get("access-control-allow-headers") or "").lower()
                assert "content-type" in allow_headers
                assert "authorization" in allow_headers
    finally:
        get_settings.cache_clear()


def test_cors_origin_regex_allows_vercel_previews_and_rejects_unknown_origin(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("ALLOWED_ORIGIN_REGEX", r"https://.*\.vercel\.app")
    get_settings.cache_clear()
    try:
        app = create_app()
        with TestClient(app) as client:
            allowed_resp = client.options(
                "/api/v1/auth/login",
                headers={
                    "Origin": "https://jewellers-promise-preview.vercel.app",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type,Authorization",
                },
            )
            assert allowed_resp.status_code == 200
            assert (
                allowed_resp.headers.get("access-control-allow-origin")
                == "https://jewellers-promise-preview.vercel.app"
            )

            blocked_resp = client.options(
                "/api/v1/auth/login",
                headers={
                    "Origin": "https://untrusted-domain.example.com",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type",
                },
            )
            assert "access-control-allow-origin" not in blocked_resp.headers
    finally:
        get_settings.cache_clear()
