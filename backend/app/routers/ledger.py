"""Digital Ledger & Signing Key Metadata router (/api/v1/ledger/*)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.crypto import get_key_manager
from app.core.security import AuthPrincipal, get_current_principal, require_roles
from app.db import get_repository
from app.services.ledger import LedgerService

router = APIRouter(prefix="/ledger", tags=["Digital Ledger"])


class LedgerAppendRequest(BaseModel):
    event_type: str = Field(..., min_length=2, max_length=80)
    entity_type: str = Field(..., min_length=2, max_length=80)
    entity_id: str = Field(..., min_length=1, max_length=120)
    description: str = Field(..., min_length=2, max_length=400)
    payload: Dict[str, Any] = Field(default_factory=dict)


@router.get("/records")
def list_ledger_records(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
):
    repo = get_repository()
    items = repo.list_ledger_entries(principal.store_id, limit=limit, offset=offset)
    total = repo.count_ledger_entries(principal.store_id)
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "demo_data_included": False,
    }


@router.post("/records", status_code=status.HTTP_201_CREATED)
def append_ledger_record(
    body: LedgerAppendRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager")),
):
    service = LedgerService()
    return service.append_event(
        store_id=principal.store_id,
        event_type=body.event_type,
        entity_type=body.entity_type,
        entity_id=body.entity_id,
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=body.description,
        payload=body.payload,
    )


@router.get("/verify")
def verify_ledger_chain(
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
):
    service = LedgerService()
    return service.verify_chain(principal.store_id)


@router.post("/checkpoints", status_code=status.HTTP_201_CREATED)
def create_checkpoint(
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
):
    service = LedgerService()
    try:
        return service.create_checkpoint(principal.store_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/checkpoints")
def list_checkpoints(
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
):
    repo = get_repository()
    items = repo.list_ledger_checkpoints(principal.store_id)
    return {"items": items, "total": len(items), "demo_data_included": False}


@router.get("/keys")
def list_signing_keys(
    _principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
):
    """Return public Ed25519 key metadata only (never private keys)."""
    keys = get_key_manager().list_public_keys()
    return {"items": keys, "total": len(keys)}


@router.post("/keys/rotate", status_code=status.HTTP_201_CREATED)
def rotate_signing_key(
    principal: AuthPrincipal = Depends(require_roles("owner")),
):
    """Safely rotate the active Ed25519 signing key while keeping rotated public keys for verification."""
    key_mgr = get_key_manager()
    new_rec = key_mgr.rotate_key()
    repo = get_repository()
    for krec in key_mgr.list_public_keys():
        repo.upsert_signing_key_metadata(krec)
    LedgerService(repo).append_event(
        store_id=principal.store_id,
        event_type="SIGNING_KEY_ROTATED",
        entity_type="signing_key",
        entity_id=new_rec.key_id,
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"Rotated active Ed25519 signing key to {new_rec.key_id}",
        payload={"new_key_id": new_rec.key_id, "algorithm": new_rec.algorithm},
    )
    return {
        "key_id": new_rec.key_id,
        "algorithm": new_rec.algorithm,
        "public_key_b64": new_rec.public_key_b64,
        "status": new_rec.status,
        "created_at": new_rec.created_at,
    }
