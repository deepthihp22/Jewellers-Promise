"""Standalone Billing, Invoices, Payments & Refunds router (/api/v1/billing/*)."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import sqlite3

try:
    from psycopg.errors import UniqueViolation as PgUniqueViolation
except ImportError:  # pragma: no cover
    PgUniqueViolation = sqlite3.IntegrityError  # type: ignore[misc,assignment]
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.crypto import canonical_json_bytes, sha256_hex
from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.engines.billing import NewJewelleryBillingInput, calculate_new_jewellery_billing
from app.engines.old_gold_valuation import quantize_money, quantize_weight
from app.services.ledger import LedgerService
from app.services.ledger_stub import Phase1LedgerStub, get_ledger_service

router = APIRouter(prefix="/billing", tags=["Billing & Payments"])

PaymentMethod = Literal[
    "CASH",
    "UPI_RECORDED",
    "CARD_RECORDED",
    "BANK_TRANSFER",
    "CHEQUE",
    "EXCHANGE_CREDIT",
]


class InvoiceLineItemRequest(BaseModel):
    inventory_item_id: Optional[str] = None
    description: str = Field(..., min_length=1, max_length=200)
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"] = "22K"
    gold_weight_g: Decimal = Field(..., gt=Decimal("0"))
    wastage_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    applicable_rate_per_gram_inr: Decimal = Field(..., gt=Decimal("0"))
    rate_status: Literal["LIVE", "CACHED", "MANUAL", "DEMO"] = "DEMO"
    making_charge_type: Literal["PER_GRAM", "PERCENTAGE", "FLAT", "NONE"] = "PERCENTAGE"
    making_charge_value: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    other_charges_inr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    stone_value_inr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    original_purchase_cost_for_margin_inr: Optional[Decimal] = Field(default=None, ge=Decimal("0"))


class InvoiceCreateRequest(BaseModel):
    customer_id: str = Field(..., min_length=1)
    order_id: Optional[str] = None
    supply_scope: Literal["INTRA_STATE", "INTER_STATE"] = "INTRA_STATE"
    billing_mode: Literal["STANDARD_NEW_JEWELLERY", "SECOND_HAND_MARGIN_RULE_32_5"] = (
        "STANDARD_NEW_JEWELLERY"
    )
    items: List[InvoiceLineItemRequest] = Field(..., min_length=1, max_length=50)
    discount_inr: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    exchange_credit_inr: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    notes: Optional[str] = Field(default=None, max_length=500)


class PaymentRecordRequest(BaseModel):
    payment_method: PaymentMethod
    amount_inr: Decimal = Field(..., gt=Decimal("0"))
    reference_note: Optional[str] = Field(default=None, max_length=300)


class RefundRecordRequest(BaseModel):
    payment_method: PaymentMethod = "CASH"
    amount_inr: Decimal = Field(..., gt=Decimal("0"))
    reason: str = Field(..., min_length=3, max_length=300)


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(
    body: InvoiceCreateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    cust = repo.get_customer(principal.store_id, body.customer_id)
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found in this store.")
    if body.order_id and not repo.get_order(principal.store_id, body.order_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found in this store.")

    discount = quantize_money(body.discount_inr)
    if discount > Decimal("0.00") and principal.role not in ("owner", "manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner or manager can authorize invoice discounts.",
        )

    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()
    invoice_id = str(uuid4())
    invoice_number = f"INV-{now[2:4]}{now[5:7]}-{invoice_id[:5].upper()}"

    subtotal = Decimal("0.00")
    total_margin_taxable = Decimal("0.00")
    item_rows: List[Dict[str, Any]] = []

    for idx, line in enumerate(body.items):
        if line.inventory_item_id and not repo.get_inventory_item(principal.store_id, line.inventory_item_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Inventory item '{line.inventory_item_id}' not found in this store.",
            )
        eff_weight = quantize_weight(line.gold_weight_g + line.wastage_g)
        other_total = quantize_money(line.other_charges_inr + line.stone_value_inr)
        res = calculate_new_jewellery_billing(
            NewJewelleryBillingInput(
                gold_weight_g=eff_weight,
                purity_karat=line.purity_karat,
                applicable_rate_per_gram=line.applicable_rate_per_gram_inr,
                rate_status=line.rate_status,
                making_charge_type=line.making_charge_type,
                making_charge_value=line.making_charge_value,
                other_disclosed_charges_inr=other_total,
                exchange_credit_inr=Decimal("0.00"),
                supply_scope=body.supply_scope,
                billing_mode=body.billing_mode,
                original_purchase_cost_for_margin_inr=line.original_purchase_cost_for_margin_inr,
            )
        )
        line_pre_tax = quantize_money(res.gold_value_inr + res.making_charges_inr + res.other_disclosed_charges_inr)
        subtotal = quantize_money(subtotal + line_pre_tax)
        total_margin_taxable = quantize_money(total_margin_taxable + res.taxable_value_inr)

        item_rows.append(
            {
                "id": str(uuid4()),
                "store_id": principal.store_id,
                "invoice_id": invoice_id,
                "inventory_item_id": line.inventory_item_id,
                "description": line.description.strip(),
                "purity_karat": line.purity_karat,
                "gold_weight_g": str(quantize_weight(line.gold_weight_g)),
                "wastage_g": str(quantize_weight(line.wastage_g)),
                "applicable_rate_per_gram_inr": str(quantize_money(line.applicable_rate_per_gram_inr)),
                "rate_status": line.rate_status,
                "making_charge_type": line.making_charge_type,
                "making_charge_value": str(quantize_money(line.making_charge_value)),
                "making_charges_inr": str(res.making_charges_inr),
                "other_charges_inr": str(quantize_money(line.other_charges_inr)),
                "stone_value_inr": str(quantize_money(line.stone_value_inr)),
                "line_taxable_inr": str(res.taxable_value_inr),
                "line_gst_inr": str(res.total_gst_inr),
                "line_total_inr": str(res.gross_invoice_total_inr),
                "calculation_metadata": json.dumps(
                    {
                        "line_index": idx,
                        "effective_gold_weight_g": str(eff_weight),
                        "calculation_steps": res.calculation_steps,
                    }
                ),
                "created_at": now,
            }
        )

    if discount > subtotal:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Authorized discount ({discount}) cannot exceed invoice subtotal ({subtotal}).",
        )

    if body.billing_mode == "STANDARD_NEW_JEWELLERY":
        taxable_value = quantize_money(subtotal - discount)
    else:
        taxable_value = quantize_money(max(Decimal("0.00"), total_margin_taxable - discount))

    if body.supply_scope == "INTRA_STATE":
        cgst = quantize_money(taxable_value * settings.cgst_rate)
        sgst = quantize_money(taxable_value * settings.sgst_rate)
        igst = Decimal("0.00")
        gst_total = quantize_money(cgst + sgst)
    else:
        cgst = Decimal("0.00")
        sgst = Decimal("0.00")
        igst = quantize_money(taxable_value * settings.gst_rate_total)
        gst_total = igst

    gross_total = quantize_money(subtotal - discount + gst_total)
    exchange_credit = quantize_money(body.exchange_credit_inr)
    net_payable = quantize_money(gross_total - exchange_credit)
    outstanding = quantize_money(max(Decimal("0.00"), net_payable))
    inv_status = "PAID" if outstanding == Decimal("0.00") else "ISSUED"

    invoice_row = {
        "id": invoice_id,
        "store_id": principal.store_id,
        "invoice_number": invoice_number,
        "customer_id": cust["id"],
        "order_id": body.order_id,
        "supply_scope": body.supply_scope,
        "billing_mode": body.billing_mode,
        "subtotal_inr": str(subtotal),
        "discount_inr": str(discount),
        "taxable_value_inr": str(taxable_value),
        "cgst_inr": str(cgst),
        "sgst_inr": str(sgst),
        "igst_inr": str(igst),
        "gst_total_inr": str(gst_total),
        "gst_policy_version": settings.gst_policy_version,
        "gross_total_inr": str(gross_total),
        "exchange_credit_inr": str(exchange_credit),
        "net_payable_inr": str(net_payable),
        "paid_amount_inr": "0.00",
        "refunded_amount_inr": "0.00",
        "outstanding_balance_inr": str(outstanding),
        "status": inv_status,
        "notes": body.notes,
        "created_by": principal.user_id,
        "created_at": now,
        "updated_at": now,
    }
    ledger_bundle = (
        None
        if isinstance(get_ledger_service(), Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type="INVOICE_CREATED",
            entity_type="invoice",
            entity_id=invoice_id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"Issued invoice {invoice_number} (Net INR {net_payable}, GST INR {gst_total})",
            payload={
                "invoice_number": invoice_number,
                "customer_id": cust["id"],
                "net_payable_inr": str(net_payable),
                "gst_total_inr": str(gst_total),
            },
        )
    )
    return repo.create_invoice_atomic(invoice_row, item_rows, ledger_bundle=ledger_bundle)


@router.get("/invoices")
def list_invoices(
    customer_id: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_invoices(principal.store_id, customer_id=customer_id, status=status_filter)
    return {"items": items, "total": len(items), "demo_data_included": False}


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    inv = repo.get_invoice(principal.store_id, invoice_id)
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found in this store.")
    return inv


def _compute_payment_request_hash(
    entry_kind: str,
    payment_method: str,
    amount_inr: Decimal,
    reason: Optional[str] = None,
) -> str:
    canonical_payload = {
        "entry_kind": entry_kind,
        "payment_method": payment_method,
        "amount_inr": str(quantize_money(amount_inr)),
        "reason": reason.strip() if (entry_kind == "REFUND" and reason) else None,
    }
    return sha256_hex(canonical_json_bytes(canonical_payload))


def _resolve_existing_payment_idempotency(
    repo: BaseRepository,
    store_id: str,
    invoice: Dict[str, Any],
    endpoint: str,
    idem_key: str,
    req_hash: str,
    *,
    entry_kind: str,
    payment_method: str,
    amount_inr: Decimal,
    reason: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    existing_idem = repo.get_idempotency_record(store_id, endpoint, idem_key)
    if existing_idem:
        if existing_idem["request_sha256"] != req_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key was already used with a different request payload.",
            )
        return repo.get_invoice(store_id, invoice["id"]) or invoice

    existing_payment = repo.get_payment_by_idempotency(store_id, invoice["id"], idem_key)
    if existing_payment:
        matches = (
            existing_payment.get("entry_kind") == entry_kind
            and existing_payment.get("payment_method") == payment_method
            and quantize_money(Decimal(str(existing_payment.get("amount_inr")))) == quantize_money(amount_inr)
        )
        if entry_kind == "REFUND":
            existing_note = existing_payment.get("reference_note")
            matches = matches and (
                (existing_note.strip() if isinstance(existing_note, str) else existing_note)
                == (reason.strip() if reason else None)
            )
        if not matches:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key was already used with a different request payload.",
            )
        return repo.get_invoice(store_id, invoice["id"]) or invoice

    return None


@router.post("/invoices/{invoice_id}/payments", status_code=status.HTTP_201_CREATED)
def record_payment(
    invoice_id: str,
    body: PaymentRecordRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required when recording a payment.",
        )
    idem_key = idempotency_key.strip()

    inv = repo.get_invoice(principal.store_id, invoice_id)
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found in this store.")

    endpoint = f"POST /api/v1/billing/invoices/{inv['id']}/payments"
    req_hash = _compute_payment_request_hash("PAYMENT", body.payment_method, body.amount_inr)
    replayed = _resolve_existing_payment_idempotency(
        repo,
        principal.store_id,
        inv,
        endpoint,
        idem_key,
        req_hash,
        entry_kind="PAYMENT",
        payment_method=body.payment_method,
        amount_inr=body.amount_inr,
    )
    if replayed is not None:
        return replayed

    if inv["status"] in ("CANCELLED", "REFUNDED", "PAID"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot record payment on invoice with status '{inv['status']}'.",
        )

    amount = quantize_money(body.amount_inr)
    outstanding = Decimal(inv["outstanding_balance_inr"])
    if amount > outstanding:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Payment amount ({amount}) exceeds outstanding balance ({outstanding}).",
        )

    now = datetime.now(timezone.utc).isoformat()
    pay_id = str(uuid4())
    pay_code = f"PAY-{now[2:4]}{now[5:7]}-{pay_id[:5].upper()}"
    new_paid = quantize_money(Decimal(inv["paid_amount_inr"]) + amount)
    new_outstanding = quantize_money(outstanding - amount)
    new_status = "PAID" if new_outstanding == Decimal("0.00") else "PARTIALLY_PAID"

    payment_row = {
        "id": pay_id,
        "store_id": principal.store_id,
        "invoice_id": inv["id"],
        "payment_code": pay_code,
        "entry_kind": "PAYMENT",
        "payment_method": body.payment_method,
        "amount_inr": str(amount),
        "reference_note": body.reference_note,
        "idempotency_key": idem_key,
        "authorized_by": None,
        "created_by": principal.user_id,
        "created_at": now,
    }
    invoice_updates = {
        "paid_amount_inr": str(new_paid),
        "refunded_amount_inr": inv["refunded_amount_inr"],
        "outstanding_balance_inr": str(new_outstanding),
        "status": new_status,
        "updated_at": now,
    }
    ledger_bundle = (
        None
        if isinstance(get_ledger_service(), Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type="PAYMENT_RECORDED",
            entity_type="invoice",
            entity_id=inv["id"],
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"{inv['invoice_number']}: recorded {body.payment_method} payment INR {amount} ({pay_code})",
            payload={
                "invoice_number": inv["invoice_number"],
                "payment_code": pay_code,
                "amount_inr": str(amount),
                "outstanding_balance_inr": str(new_outstanding),
            },
        )
    )
    idem_record = {
        "store_id": principal.store_id,
        "idempotency_key": idem_key,
        "endpoint": endpoint,
        "request_sha256": req_hash,
        "response_status": status.HTTP_201_CREATED,
        "response_body": {"invoice_id": inv["id"], "payment_id": pay_id, "entry_kind": "PAYMENT"},
    }
    try:
        return repo.record_payment_or_refund_atomic(
            principal.store_id,
            inv["id"],
            payment_row,
            invoice_updates,
            ledger_bundle=ledger_bundle,
            idempotency_record=idem_record,
        )
    except (sqlite3.IntegrityError, PgUniqueViolation) as exc:
        raced = _resolve_existing_payment_idempotency(
            repo,
            principal.store_id,
            inv,
            endpoint,
            idem_key,
            req_hash,
            entry_kind="PAYMENT",
            payment_method=body.payment_method,
            amount_inr=body.amount_inr,
        )
        if raced is not None:
            return raced
        raise exc


@router.post("/invoices/{invoice_id}/refunds", status_code=status.HTTP_201_CREATED)
def record_refund(
    invoice_id: str,
    body: RefundRecordRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager")),
    repo: BaseRepository = Depends(get_repository),
):
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required when recording a refund.",
        )
    idem_key = idempotency_key.strip()

    inv = repo.get_invoice(principal.store_id, invoice_id)
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found in this store.")

    endpoint = f"POST /api/v1/billing/invoices/{inv['id']}/refunds"
    req_hash = _compute_payment_request_hash("REFUND", body.payment_method, body.amount_inr, reason=body.reason)
    replayed = _resolve_existing_payment_idempotency(
        repo,
        principal.store_id,
        inv,
        endpoint,
        idem_key,
        req_hash,
        entry_kind="REFUND",
        payment_method=body.payment_method,
        amount_inr=body.amount_inr,
        reason=body.reason,
    )
    if replayed is not None:
        return replayed

    paid = Decimal(inv["paid_amount_inr"])
    already_refunded = Decimal(inv["refunded_amount_inr"])
    refundable = quantize_money(paid - already_refunded)
    amount = quantize_money(body.amount_inr)

    if amount > refundable:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Refund amount ({amount}) exceeds net refundable paid amount ({refundable}).",
        )

    now = datetime.now(timezone.utc).isoformat()
    ref_id = str(uuid4())
    ref_code = f"REF-{now[2:4]}{now[5:7]}-{ref_id[:5].upper()}"
    new_refunded = quantize_money(already_refunded + amount)
    net_paid = quantize_money(paid - new_refunded)
    net_payable = Decimal(inv["net_payable_inr"])
    new_outstanding = quantize_money(max(Decimal("0.00"), net_payable - net_paid))
    new_status = "REFUNDED" if new_refunded >= paid else "PARTIALLY_PAID"

    refund_row = {
        "id": ref_id,
        "store_id": principal.store_id,
        "invoice_id": inv["id"],
        "payment_code": ref_code,
        "entry_kind": "REFUND",
        "payment_method": body.payment_method,
        "amount_inr": str(amount),
        "reference_note": body.reason.strip(),
        "idempotency_key": idem_key,
        "authorized_by": principal.user_id,
        "created_by": principal.user_id,
        "created_at": now,
    }
    invoice_updates = {
        "paid_amount_inr": inv["paid_amount_inr"],
        "refunded_amount_inr": str(new_refunded),
        "outstanding_balance_inr": str(new_outstanding),
        "status": new_status,
        "updated_at": now,
    }
    ledger_bundle = (
        None
        if isinstance(get_ledger_service(), Phase1LedgerStub)
        else LedgerService.build_ledger_bundle(
            store_id=principal.store_id,
            event_type="REFUND_RECORDED",
            entity_type="invoice",
            entity_id=inv["id"],
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"{inv['invoice_number']}: authorized refund INR {amount} ({ref_code})",
            payload={
                "invoice_number": inv["invoice_number"],
                "payment_code": ref_code,
                "amount_inr": str(amount),
                "reason": body.reason.strip(),
            },
        )
    )
    idem_record = {
        "store_id": principal.store_id,
        "idempotency_key": idem_key,
        "endpoint": endpoint,
        "request_sha256": req_hash,
        "response_status": status.HTTP_201_CREATED,
        "response_body": {"invoice_id": inv["id"], "payment_id": ref_id, "entry_kind": "REFUND"},
    }
    try:
        return repo.record_payment_or_refund_atomic(
            principal.store_id,
            inv["id"],
            refund_row,
            invoice_updates,
            ledger_bundle=ledger_bundle,
            idempotency_record=idem_record,
        )
    except (sqlite3.IntegrityError, PgUniqueViolation) as exc:
        raced = _resolve_existing_payment_idempotency(
            repo,
            principal.store_id,
            inv,
            endpoint,
            idem_key,
            req_hash,
            entry_kind="REFUND",
            payment_method=body.payment_method,
            amount_inr=body.amount_inr,
            reason=body.reason,
        )
        if raced is not None:
            return raced
        raise exc
