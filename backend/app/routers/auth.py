"""Authentication router (/api/v1/auth/*) for Shopkeeper Registration, Login & Password Reset."""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Literal, Optional
from uuid import uuid4, uuid5, NAMESPACE_DNS

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.crypto import sha256_hex
from app.core.security import (
    AuthPrincipal,
    get_current_principal,
    hash_password,
    hash_pin,
    issue_shop_access_token,
    issue_signed_demo_token,
    verify_password,
)
from app.db import get_repository
from app.db.sqlite import DEMO_KARIGAR_ID, DEMO_OWNER_ID, DEMO_STORE_ID

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _normalize_mobile(raw: str) -> str:
    digits = "".join(ch for ch in raw.strip() if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) < 10 or len(digits) > 15:
        raise ValueError("Mobile number must contain 10 to 15 digits.")
    return digits


def _normalize_identifier(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.upper().startswith("SHOP-"):
        return cleaned
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits or cleaned


class ShopRegisterRequest(BaseModel):
    shop_name: str = Field(..., min_length=2, max_length=140)
    owner_name: str = Field(..., min_length=2, max_length=120)
    mobile_number: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    city: str = Field(..., min_length=2, max_length=80)
    state: str = Field(..., min_length=2, max_length=80)
    email: Optional[str] = Field(default=None, max_length=140)
    gstin: Optional[str] = Field(default=None, max_length=20)


class ShopLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=64, description="Registered mobile number or Shop ID")
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=64)


class ResetPasswordRequest(BaseModel):
    reset_token: str = Field(..., min_length=8, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class DemoLoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    role: Literal["owner", "manager", "staff", "karigar", "customer", "auditor"] = "owner"
    store_id: Optional[str] = None
    full_name: Optional[str] = None


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_shop(body: ShopRegisterRequest):
    """Register a new jewellery shop with a unique Shop ID and PBKDF2-hashed password."""
    try:
        mobile = _normalize_mobile(body.mobile_number)
        salt, pwd_hash = hash_password(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    repo = get_repository()
    if repo.get_shop_account_by_identifier(mobile):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A shop account with this mobile number is already registered.",
        )

    now = datetime.now(timezone.utc).isoformat()
    store_id = str(uuid4())
    user_id = str(uuid4())
    shop_code = f"SHOP-{secrets.token_hex(3).upper()}"
    email = (body.email or f"{shop_code.lower()}@shop.tolatwin.local").strip().lower()

    store = {
        "id": store_id,
        "name": body.shop_name.strip(),
        "legal_name": body.shop_name.strip(),
        "gstin": body.gstin.strip().upper() if body.gstin else None,
        "bis_registration_no": None,
        "city": body.city.strip(),
        "state": body.state.strip(),
        "address": None,
        "phone": mobile,
        "is_demo": 0,
        "created_at": now,
        "updated_at": now,
    }
    profile = {
        "id": user_id,
        "email": email,
        "full_name": body.owner_name.strip(),
        "phone": mobile,
        "preferred_language": "en",
        "created_at": now,
        "updated_at": now,
    }
    member = {
        "id": str(uuid4()),
        "store_id": store_id,
        "user_id": user_id,
        "role": "owner",
        "is_active": 1,
        "created_at": now,
        "updated_at": now,
    }
    account = {
        "id": str(uuid4()),
        "store_id": store_id,
        "user_id": user_id,
        "shop_code": shop_code,
        "mobile_number": mobile,
        "password_salt": salt,
        "password_hash": pwd_hash,
        "role": "owner",
        "reset_token_hash": None,
        "reset_expires_at": None,
        "is_active": 1,
        "created_at": now,
        "updated_at": now,
    }

    try:
        repo.create_shop_account_atomic(store, profile, member, account)
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Shop registration conflicted with an existing mobile number or email.",
            ) from exc
        raise

    token = issue_shop_access_token(
        user_id=user_id,
        email=email,
        full_name=body.owner_name.strip(),
        store_id=store_id,
        role="owner",
        shop_code=shop_code,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "shop_code": shop_code,
        "store_name": body.shop_name.strip(),
        "principal": {
            "user_id": user_id,
            "email": email,
            "full_name": body.owner_name.strip(),
            "store_id": store_id,
            "role": "owner",
            "auth_mode": "SHOP_AUTH_JWT",
            "shop_code": shop_code,
        },
    }


@router.post("/login")
def login_shop(body: ShopLoginRequest):
    """Authenticate a shopkeeper using registered mobile number OR Shop ID + password."""
    lookup_ident = _normalize_identifier(body.identifier)

    repo = get_repository()
    account = repo.get_shop_account_by_identifier(lookup_ident)
    if not account or not verify_password(body.password, account["password_salt"], account["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Shop ID / mobile number or password.",
        )

    token = issue_shop_access_token(
        user_id=account["user_id"],
        email=account.get("email") or "",
        full_name=account.get("full_name") or account["shop_code"],
        store_id=account["store_id"],
        role=account["role"],
        shop_code=account["shop_code"],
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "shop_code": account["shop_code"],
        "store_name": account.get("store_name"),
        "principal": {
            "user_id": account["user_id"],
            "email": account.get("email") or "",
            "full_name": account.get("full_name") or account["shop_code"],
            "store_id": account["store_id"],
            "role": account["role"],
            "auth_mode": "SHOP_AUTH_JWT",
            "shop_code": account["shop_code"],
        },
    }


@router.post("/logout")
def logout_shop(principal: AuthPrincipal = Depends(get_current_principal)):
    """Acknowledge session sign-out for the authenticated shopkeeper."""
    return {"status": "signed_out", "user_id": principal.user_id}


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest):
    """Initiate password reset by storing a hashed short-lived reset token."""
    lookup_ident = _normalize_identifier(body.identifier)

    repo = get_repository()
    account = repo.get_shop_account_by_identifier(lookup_ident)
    if account:
        raw_token = secrets.token_urlsafe(24)
        token_hash = sha256_hex(raw_token.encode("utf-8"))
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
        repo.set_shop_reset_token(account["id"], token_hash, expires_at)

    return {
        "status": "accepted",
        "message": "If an account matches that Shop ID or mobile number, a password reset request has been recorded.",
    }


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest):
    """Complete password reset using a valid, non-expired reset token."""
    try:
        salt, pwd_hash = hash_password(body.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    token_hash = sha256_hex(body.reset_token.strip().encode("utf-8"))
    now_iso = datetime.now(timezone.utc).isoformat()
    repo = get_repository()
    updated = repo.reset_shop_password(token_hash, salt, pwd_hash, now_iso)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )
    return {"status": "password_updated", "shop_code": updated["shop_code"]}


@router.post("/demo-login")
def demo_login(body: DemoLoginRequest):
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled when DEMO_MODE=false.",
        )

    store_id = body.store_id or DEMO_STORE_ID
    if body.role == "owner" and body.email == "meena@jewellerspromise.demo":
        user_id = DEMO_OWNER_ID
        full_name = body.full_name or "Meena Jewellers (Demo)"
    elif body.role == "karigar" and body.email == "murugan@jewellerspromise.demo":
        user_id = DEMO_KARIGAR_ID
        full_name = body.full_name or "Murugan S. (Demo)"
    else:
        user_id = str(uuid5(NAMESPACE_DNS, f"{store_id}:{body.email}:{body.role}"))
        full_name = body.full_name or body.email.split("@")[0].replace(".", " ").title()

    token = issue_signed_demo_token(
        user_id=user_id,
        email=body.email,
        full_name=full_name,
        store_id=store_id,
        role=body.role,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "principal": {
            "user_id": user_id,
            "email": body.email,
            "full_name": full_name,
            "store_id": store_id,
            "role": body.role,
            "auth_mode": "DEMO_SIGNED_TOKEN",
        },
    }


@router.get("/me")
def get_me(principal: AuthPrincipal = Depends(get_current_principal)):
    repo = get_repository()
    store = repo.get_store(principal.store_id)
    return {
        "user_id": principal.user_id,
        "email": principal.email,
        "full_name": principal.full_name,
        "store_id": principal.store_id,
        "store_name": store.get("name") if store else None,
        "shop_code": principal.shop_code,
        "role": principal.role,
        "auth_mode": principal.auth_mode,
    }


class SetPinRequest(BaseModel):
    pin: str = Field(..., min_length=4, max_length=8, description="4 to 8 numeric digits")


@router.post("/pin", status_code=status.HTTP_204_NO_CONTENT)
def set_my_pin(
    body: SetPinRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Set or rotate the authenticated user's own confirmation PIN (stored PBKDF2-hashed)."""
    salt, pin_hash = hash_pin(body.pin)
    repo = get_repository()
    repo.upsert_user_pin(
        principal.store_id,
        principal.user_id,
        salt,
        pin_hash,
        email=principal.email,
        full_name=principal.full_name,
    )
    return None
