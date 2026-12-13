"""Authentication, Store-scoped RBAC, JWT verification, and Rate Limiting."""

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings


bearer_scheme = HTTPBearer(auto_error=False)


VALID_ROLES = ("owner", "manager", "staff", "karigar", "customer", "auditor")


@dataclass
class AuthPrincipal:
    user_id: str
    email: str
    full_name: str
    store_id: str
    role: str  # owner | manager | staff | karigar | customer | auditor
    auth_mode: str  # SUPABASE_JWT | SHOP_AUTH_JWT | DEMO_SIGNED_TOKEN
    shop_code: Optional[str] = None


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _get_signing_secret() -> bytes:
    settings = get_settings()
    if settings.auth_token_secret.strip():
        return settings.auth_token_secret.strip().encode("utf-8")
    # Derive a deterministic server-side secret from persistent configured secrets
    # so container restarts or multi-worker deployments never invalidate valid JWTs.
    for candidate in (
        settings.supabase_jwt_secret,
        settings.supabase_service_role_key,
        settings.ed25519_private_key_b64,
    ):
        cleaned = (candidate or "").strip()
        if cleaned:
            return hashlib.sha256(f"tolatwin-shop-auth-v1:{cleaned}".encode("utf-8")).digest()
    # Local single-node fallback when no cloud secrets are configured
    secret_file = settings.data_dir / "keys" / "auth_hmac.secret"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip().encode("utf-8")
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated, encoding="utf-8")
    return generated.encode("utf-8")


def issue_shop_access_token(
    user_id: str,
    email: str,
    full_name: str,
    store_id: str,
    role: str = "owner",
    shop_code: Optional[str] = None,
    ttl_seconds: int = 86400,
) -> str:
    """Issue a server-signed HS256 JWT for authenticated shopkeeper sessions."""
    if role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{role}'. Allowed: {VALID_ROLES}",
        )
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    now = int(time.time())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user_id,
                "email": email,
                "full_name": full_name,
                "store_id": store_id,
                "role": role,
                "shop_code": shop_code,
                "iss": "jewelers-promise-shop",
                "iat": now,
                "exp": now + ttl_seconds,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def issue_signed_demo_token(
    user_id: str,
    email: str,
    full_name: str,
    store_id: str,
    role: str = "owner",
    ttl_seconds: int = 86400,
) -> str:
    """Issue a server-signed HS256 token strictly for DEMO_MODE."""
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled when DEMO_MODE=false.",
        )
    if role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{role}'. Allowed: {VALID_ROLES}",
        )
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    now = int(time.time())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user_id,
                "email": email,
                "full_name": full_name,
                "store_id": store_id,
                "role": role,
                "iss": "jewelers-promise-demo",
                "iat": now,
                "exp": now + ttl_seconds,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_hs256_jwt(token: str, secret: bytes) -> Dict:
    """Verify HS256 JWT signature and expiration without trusting unverified claims."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT.")
    header_b64, payload_b64, sig_b64 = parts
    header = json.loads(_b64url_decode(header_b64))
    if header.get("alg") != "HS256":
        raise ValueError("Unsupported JWT algorithm.")
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Invalid JWT signature.")
    claims = json.loads(_b64url_decode(payload_b64))
    exp = claims.get("exp")
    if exp is not None and int(exp) < int(time.time()):
        raise ValueError("JWT expired.")
    return claims


def decode_principal(token: str) -> AuthPrincipal:
    """Decode and validate either Supabase JWT or server-signed demo token."""
    settings = get_settings()

    # 1. Try Supabase JWT secret if configured
    if settings.supabase_jwt_secret:
        try:
            claims = verify_hs256_jwt(token, settings.supabase_jwt_secret.encode("utf-8"))
            app_meta = claims.get("app_metadata", {}) or {}
            user_meta = claims.get("user_metadata", {}) or {}
            store_id = app_meta.get("store_id") or claims.get("store_id")
            if not store_id:
                raise ValueError("Supabase JWT missing store_id claim.")
            role = app_meta.get("role", "staff")
            if role not in VALID_ROLES:
                raise ValueError(f"Unsupported role '{role}' in JWT.")
            return AuthPrincipal(
                user_id=claims["sub"],
                email=claims.get("email", ""),
                full_name=user_meta.get("full_name", claims.get("email", "Jeweller")),
                store_id=str(store_id),
                role=role,
                auth_mode="SUPABASE_JWT",
            )
        except Exception:
            if not settings.demo_mode:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired authentication token.",
                )

    # 2. Try Shopkeeper Auth JWT (works in all modes) and Demo signed token (when DEMO_MODE=true)
    try:
        claims = verify_hs256_jwt(token, _get_signing_secret())
        issuer = claims.get("iss")
        if issuer == "jewelers-promise-shop":
            return AuthPrincipal(
                user_id=claims["sub"],
                email=claims.get("email", ""),
                full_name=claims.get("full_name", "Shopkeeper"),
                store_id=claims["store_id"],
                role=claims.get("role", "owner"),
                auth_mode="SHOP_AUTH_JWT",
                shop_code=claims.get("shop_code"),
            )
        if issuer == "jewelers-promise-demo" and settings.demo_mode:
            return AuthPrincipal(
                user_id=claims["sub"],
                email=claims["email"],
                full_name=claims.get("full_name", "Demo Jeweller"),
                store_id=claims["store_id"],
                role=claims.get("role", "owner"),
                auth_mode="DEMO_SIGNED_TOKEN",
            )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {exc}",
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication token could not be verified.",
    )


async def get_current_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> AuthPrincipal:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_principal(credentials.credentials)


def require_roles(*allowed_roles: str):
    async def _guard(principal: AuthPrincipal = Depends(get_current_principal)) -> AuthPrincipal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.role}' is not permitted for this operation.",
            )
        return principal

    return _guard


def enforce_store_ownership(principal: AuthPrincipal, record_store_id: str) -> None:
    """Prevent IDOR across stores by checking store_id ownership server-side."""
    if str(principal.store_id) != str(record_store_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: resource belongs to a different store.",
        )


class SlidingWindowRateLimiter:
    """Thread-safe, bounded in-memory per-IP/route sliding-window rate limiter (single-worker process)."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60, max_keys: int = 10_000):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.time()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._buckets) >= self.max_keys and key not in self._buckets:
                stale = [k for k, q in self._buckets.items() if not q or q[-1] < cutoff]
                for k in stale:
                    del self._buckets[k]
                if len(self._buckets) >= self.max_keys:
                    self._buckets.pop(next(iter(self._buckets)), None)
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry shortly.",
                )
            bucket.append(now)


_rate_limiter = SlidingWindowRateLimiter()


def rate_limit_dependency(scope: str = "default", limit: int = 60):
    limiter = SlidingWindowRateLimiter(max_requests=limit, window_seconds=60)

    async def _limit(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        limiter.check(f"{scope}:{client_ip}")

    return _limit


PIN_PBKDF2_ITERATIONS = 120_000
PIN_MAX_ATTEMPTS = 5
PIN_LOCKOUT_SECONDS = 900  # 15 minutes


def validate_pin_format(pin: str) -> str:
    cleaned = pin.strip()
    if not cleaned.isdigit() or not (4 <= len(cleaned) <= 8):
        raise ValueError("PIN must be 4 to 8 numeric digits.")
    return cleaned


def hash_pin(pin: str, salt_hex: Optional[str] = None) -> tuple[str, str]:
    """Hash a numeric PIN using PBKDF2-HMAC-SHA256 with a random salt."""
    cleaned = validate_pin_format(pin)
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", cleaned.encode("utf-8"), salt, PIN_PBKDF2_ITERATIONS)
    return salt.hex(), digest.hex()


def verify_pin(pin: str, salt_hex: str, expected_hash_hex: str) -> bool:
    """Constant-time PIN verification against stored PBKDF2-HMAC-SHA256 hash."""
    try:
        _, actual_hash = hash_pin(pin, salt_hex=salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(actual_hash, expected_hash_hex)


def hash_password(password: str, salt_hex: Optional[str] = None) -> tuple[str, str]:
    """Hash a shopkeeper password using PBKDF2-HMAC-SHA256 with a 16-byte random salt."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PIN_PBKDF2_ITERATIONS)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected_hash_hex: str) -> bool:
    """Constant-time password verification against stored PBKDF2-HMAC-SHA256 hash."""
    try:
        _, actual_hash = hash_password(password, salt_hex=salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(actual_hash, expected_hash_hex)
