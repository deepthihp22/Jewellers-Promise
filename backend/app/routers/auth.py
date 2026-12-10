"""Authentication router (/api/v1/auth/*)."""

from typing import Literal, Optional
from uuid import uuid5, NAMESPACE_DNS

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import AuthPrincipal, get_current_principal, hash_pin, issue_signed_demo_token
from app.db import get_repository
from app.db.sqlite import DEMO_KARIGAR_ID, DEMO_OWNER_ID, DEMO_STORE_ID

router = APIRouter(prefix="/auth", tags=["Authentication"])


class DemoLoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    role: Literal["owner", "manager", "staff", "karigar", "customer", "auditor"] = "owner"
    store_id: Optional[str] = None
    full_name: Optional[str] = None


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
    return {
        "user_id": principal.user_id,
        "email": principal.email,
        "full_name": principal.full_name,
        "store_id": principal.store_id,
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
