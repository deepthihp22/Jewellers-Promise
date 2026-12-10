"""Order Management router (/api/v1/orders/*) with atomic lifecycle & ledger integration."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Literal, Optional, Tuple
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.engines.old_gold_valuation import quantize_money, quantize_weight
from app.services.ledger import LedgerService
from app.services.ledger_stub import Phase1LedgerStub, get_ledger_service

router = APIRouter(prefix="/orders", tags=["Orders"])

ORDER_TRANSITIONS: Dict[str, Tuple[str, ...]] = {
    "DRAFT": ("CONFIRMED", "CANCELLED"),
    "CONFIRMED": ("IN_PRODUCTION", "CANCELLED"),
    "IN_PRODUCTION": ("READY", "CANCELLED"),
    "READY": ("COMPLETED", "CANCELLED"),
    "COMPLETED": (),
    "CANCELLED": (),
}


class OrderCreateRequest(BaseModel):
    customer_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=200)
    metal_type: Literal["GOLD", "SILVER", "PLATINUM"] = "GOLD"
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"] = "22K"
    estimated_weight_g: Decimal = Field(..., gt=Decimal("0"))
    wastage_allowance_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    quoted_rate_per_gram_inr: Decimal = Field(..., gt=Decimal("0"))
    inventory_item_id: Optional[str] = None
    karigar_job_card_id: Optional[str] = None
    due_date: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    confirm_immediately: bool = False


class OrderUpdateRequest(BaseModel):
    status: Optional[Literal["CONFIRMED", "IN_PRODUCTION", "READY", "COMPLETED", "CANCELLED"]] = None
    karigar_job_card_id: Optional[str] = None
    inventory_item_id: Optional[str] = None
    due_date: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    note: Optional[str] = Field(default=None, max_length=300)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_order(
    body: OrderCreateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    cust = repo.get_customer(principal.store_id, body.customer_id)
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found in this store.")
    if body.inventory_item_id:
        if not repo.get_inventory_item(principal.store_id, body.inventory_item_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found in this store.")
    if body.karigar_job_card_id:
        if not repo.get_job_card(principal.store_id, body.karigar_job_card_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Karigar job card not found in this store.")

    now = datetime.now(timezone.utc).isoformat()
    order_id = str(uuid4())
    order_code = f"ORD-{now[2:4]}{now[5:7]}-{order_id[:5].upper()}"
    initial_status = "CONFIRMED" if body.confirm_immediately else "DRAFT"

    est_w = quantize_weight(body.estimated_weight_g)
    wastage_w = quantize_weight(body.wastage_allowance_g)
    rate = quantize_money(body.quoted_rate_per_gram_inr)

    order_row = {
        "id": order_id,
        "store_id": principal.store_id,
        "order_code": order_code,
        "customer_id": cust["id"],
        "karigar_job_card_id": body.karigar_job_card_id,
        "inventory_item_id": body.inventory_item_id,
        "title": body.title.strip(),
        "metal_type": body.metal_type,
        "purity_karat": body.purity_karat,
        "estimated_weight_g": str(est_w),
        "wastage_allowance_g": str(wastage_w),
        "quoted_rate_per_gram_inr": str(rate),
        "due_date": body.due_date,
        "status": initial_status,
        "notes": body.notes,
        "created_by": principal.user_id,
        "created_at": now,
        "updated_at": now,
    }
    event_row = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "order_id": order_id,
        "event_type": "ORDER_CREATED",
        "from_status": None,
        "to_status": initial_status,
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "note": f"Order created for {cust['display_name']}",
        "created_at": now,
    }
    ledger_bundle = (
        None
        if isinstance(get_ledger_service(), Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type="ORDER_CREATED",
            entity_type="order",
            entity_id=order_id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"Created order {order_code} ({body.title.strip()}, {est_w}g {body.purity_karat})",
            payload={"order_code": order_code, "customer_id": cust["id"], "status": initial_status},
        )
    )
    return repo.create_order_atomic(order_row, event_row, ledger_bundle=ledger_bundle)


@router.get("")
def list_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    customer_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_orders(
        principal.store_id, status=status_filter, customer_id=customer_id, search=search
    )
    return {"items": items, "total": len(items), "demo_data_included": False}


@router.get("/{order_id}")
def get_order(
    order_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    order = repo.get_order(principal.store_id, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found in this store.")
    return order


@router.patch("/{order_id}")
def update_order(
    order_id: str,
    body: OrderUpdateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    existing = repo.get_order(principal.store_id, order_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found in this store.")

    current_status = existing["status"]
    target_status = body.status or current_status
    if body.status and body.status != current_status:
        allowed = ORDER_TRANSITIONS.get(current_status, ())
        if body.status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invalid order transition '{current_status}' -> '{body.status}'. Allowed: {allowed}",
            )

    if body.karigar_job_card_id:
        if not repo.get_job_card(principal.store_id, body.karigar_job_card_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Karigar job card not found in this store.")
    if body.inventory_item_id:
        if not repo.get_inventory_item(principal.store_id, body.inventory_item_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found in this store.")

    now = datetime.now(timezone.utc).isoformat()
    updates = {
        "status": target_status,
        "karigar_job_card_id": body.karigar_job_card_id,
        "inventory_item_id": body.inventory_item_id,
        "due_date": body.due_date,
        "notes": body.notes,
        "updated_at": now,
    }
    event = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "order_id": existing["id"],
        "event_type": f"ORDER_{target_status}" if body.status else "ORDER_UPDATED",
        "from_status": current_status,
        "to_status": target_status,
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "note": body.note or f"Order updated ({current_status} -> {target_status})",
        "created_at": now,
    }
    ledger_bundle = (
        None
        if isinstance(get_ledger_service(), Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type=event["event_type"],
            entity_type="order",
            entity_id=existing["id"],
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"{existing['order_code']}: {event['note']}",
            payload={"order_code": existing["order_code"], "status": target_status},
        )
    )
    return repo.update_order_atomic(
        principal.store_id, existing["id"], updates, event, ledger_bundle=ledger_bundle
    )
