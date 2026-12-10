"""Customer Management router (/api/v1/customers/*) with privacy-preserving phone masking."""

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository

router = APIRouter(prefix="/customers", tags=["Customers"])


def _mask_phone(raw: Optional[str]) -> Optional[str]:
    if not raw or not raw.strip():
        return None
    digits = "".join(ch for ch in raw.strip() if ch.isdigit())
    if len(digits) < 4:
        return "****"
    return f"{'*' * max(4, len(digits) - 4)}{digits[-4:]}"


class CustomerCreateRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=24)
    preferred_language: Literal["en", "kn", "hi", "ta"] = "en"


class CustomerUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=24)
    preferred_language: Optional[Literal["en", "kn", "hi", "ta"]] = None


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer(
    body: CustomerCreateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    now = datetime.now(timezone.utc).isoformat()
    customer = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "display_name": body.display_name.strip(),
        "phone_masked": _mask_phone(body.phone),
        "preferred_language": body.preferred_language,
        "created_at": now,
        "updated_at": now,
    }
    return repo.create_customer(customer)


@router.get("")
def list_customers(
    search: Optional[str] = Query(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_customers(principal.store_id, search=search)
    return {"items": items, "total": len(items), "demo_data_included": False}


@router.get("/{customer_id}")
def get_customer(
    customer_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    cust = repo.get_customer(principal.store_id, customer_id)
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found in this store.")
    return cust


@router.patch("/{customer_id}")
def update_customer(
    customer_id: str,
    body: CustomerUpdateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    updates = {
        "display_name": body.display_name.strip() if body.display_name else None,
        "phone_masked": _mask_phone(body.phone) if body.phone is not None else None,
        "preferred_language": body.preferred_language,
    }
    updated = repo.update_customer(principal.store_id, customer_id, updates)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found in this store.")
    return updated
