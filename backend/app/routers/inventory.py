"""Inventory router (/api/v1/inventory/*)."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.core.security import AuthPrincipal, get_current_principal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.engines.gold_rates import PURITY_FACTORS
from app.engines.huid import validate_huid_syntax, validate_lifecycle_transition
from app.engines.old_gold_valuation import quantize_money, quantize_weight
from app.services.ledger import LedgerService
from app.services.ledger_stub import Phase1LedgerStub, get_ledger_service

router = APIRouter(prefix="/inventory", tags=["Inventory"])


class InventoryCreateRequest(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=1, max_length=80)
    metal_type: Literal["GOLD", "SILVER", "PLATINUM"] = "GOLD"
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"] = "22K"
    purity_fineness: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    gross_weight_g: Decimal = Field(..., gt=Decimal("0"))
    stone_weight_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    huid: Optional[str] = Field(default=None, max_length=16)
    supplier: Optional[str] = Field(default=None, max_length=120)
    purchase_cost_inr: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    location: str = Field(default="Main Vault", max_length=120)
    lifecycle_status: Literal["IN_STOCK", "AT_KARIGAR", "UNDER_REPAIR", "SOLD", "MELTED"] = "IN_STOCK"

    @model_validator(mode="after")
    def validate_weights(self):
        if self.stone_weight_g >= self.gross_weight_g:
            raise ValueError("stone_weight_g must be strictly less than gross_weight_g.")
        return self


class InventoryStatusPatchRequest(BaseModel):
    lifecycle_status: Literal["IN_STOCK", "AT_KARIGAR", "UNDER_REPAIR", "SOLD", "MELTED"]
    note: Optional[str] = Field(default=None, max_length=300)


@router.get("")
def list_inventory(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    karat: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_inventory(
        principal.store_id,
        search=search,
        status=status_filter,
        karat=karat,
        category=category,
    )
    return {
        "items": items,
        "total": len(items),
        "demo_data_included": any(i.get("is_demo") for i in items),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_inventory_item(
    body: InventoryCreateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    settings = get_settings()
    huid_check = validate_huid_syntax(body.huid)
    if body.huid and body.huid.strip() and not huid_check.syntax_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=huid_check.message,
        )

    gross = quantize_weight(body.gross_weight_g)
    stone = quantize_weight(body.stone_weight_g)
    net = quantize_weight(gross - stone)
    fineness = body.purity_fineness or PURITY_FACTORS[body.purity_karat]

    now = datetime.now(timezone.utc).isoformat()
    item_id = str(uuid4())
    item_record = {
        "id": item_id,
        "store_id": principal.store_id,
        "sku": body.sku.strip().upper(),
        "name": body.name.strip(),
        "category": body.category.strip(),
        "metal_type": body.metal_type,
        "purity_karat": body.purity_karat,
        "purity_fineness": str(fineness.quantize(Decimal("0.0001"))),
        "gross_weight_g": str(gross),
        "stone_weight_g": str(stone),
        "net_weight_g": str(net),
        "huid": huid_check.normalized_huid,
        "huid_status": huid_check.status,
        "supplier": body.supplier,
        "purchase_cost_inr": str(quantize_money(body.purchase_cost_inr)) if body.purchase_cost_inr is not None else None,
        "photo_url": None,
        "location": body.location.strip(),
        "lifecycle_status": body.lifecycle_status,
        "is_demo": 1 if settings.demo_mode else 0,
        "created_at": now,
        "updated_at": now,
    }
    history_record = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "inventory_item_id": item_id,
        "from_status": None,
        "to_status": body.lifecycle_status,
        "note": "Initial inventory registration",
        "changed_by": principal.user_id,
        "created_at": now,
    }
    ledger_svc = get_ledger_service()
    ledger_bundle = (
        None
        if isinstance(ledger_svc, Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type="INVENTORY_CREATED",
            entity_type="inventory_item",
            entity_id=item_id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"Registered inventory {item_record['sku']} ({item_record['purity_karat']}, {net}g net)",
            payload={"sku": item_record["sku"], "net_weight_g": str(net), "status": body.lifecycle_status},
        )
    )
    try:
        created = repo.create_inventory_item(item_record, history_record, ledger_bundle=ledger_bundle)
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An inventory item with this SKU or HUID already exists in this store.",
            ) from exc
        raise
    return {"item": created, "huid_check": huid_check.model_dump()}


@router.patch("/{item_id}/status")
def update_inventory_status(
    item_id: str,
    body: InventoryStatusPatchRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    existing = repo.get_inventory_item(principal.store_id, item_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Inventory item '{item_id}' not found in this store.",
        )

    current_status = existing["lifecycle_status"]
    try:
        validate_lifecycle_transition(current_status, body.lifecycle_status)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    now = datetime.now(timezone.utc).isoformat()
    history_entry = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "inventory_item_id": existing["id"],
        "from_status": current_status,
        "to_status": body.lifecycle_status,
        "note": body.note or f"Transitioned {current_status} -> {body.lifecycle_status}",
        "changed_by": principal.user_id,
        "created_at": now,
    }
    ledger_svc = get_ledger_service()
    ledger_bundle = (
        None
        if isinstance(ledger_svc, Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type="INVENTORY_STATUS_CHANGED",
            entity_type="inventory_item",
            entity_id=existing["id"],
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"Inventory {existing['sku']} transitioned {current_status} -> {body.lifecycle_status}",
            payload={"sku": existing["sku"], "from_status": current_status, "to_status": body.lifecycle_status},
        )
    )
    updated = repo.update_inventory_status(
        principal.store_id, existing["id"], body.lifecycle_status, history_entry, ledger_bundle=ledger_bundle
    )
    return updated
