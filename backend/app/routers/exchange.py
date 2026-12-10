"""Gold Exchange & Paired Billing router (/api/v1/exchange/*)."""

import json
import sqlite3
from datetime import datetime, timezone

try:
    from psycopg.errors import UniqueViolation as PgUniqueViolation
except ImportError:  # pragma: no cover
    PgUniqueViolation = sqlite3.IntegrityError  # type: ignore[misc,assignment]
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.crypto import canonical_json_bytes, sha256_hex
from app.core.security import AuthPrincipal, get_current_principal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.engines.billing import NewJewelleryBillingInput, calculate_new_jewellery_billing
from app.engines.old_gold_valuation import (
    OldGoldValuationInput,
    calculate_old_gold_valuation,
)
from app.services.ledger import LedgerService
from app.services.ledger_stub import Phase1LedgerStub, get_ledger_service

router = APIRouter(prefix="/exchange", tags=["Gold Exchange"])


class PairedNewJewelleryInput(BaseModel):
    description: str = Field(default="New Gold Jewellery", min_length=1, max_length=200)
    gold_weight_g: Decimal = Field(..., gt=Decimal("0"))
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"] = "22K"
    applicable_rate_per_gram: Decimal = Field(..., gt=Decimal("0"))
    rate_status: Literal["LIVE", "CACHED", "MANUAL", "DEMO"] = "DEMO"
    making_charge_type: Literal["PER_GRAM", "PERCENTAGE", "FLAT", "NONE"] = "PERCENTAGE"
    making_charge_value: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    other_disclosed_charges_inr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    supply_scope: Literal["INTRA_STATE", "INTER_STATE"] = "INTRA_STATE"
    billing_mode: Literal["STANDARD_NEW_JEWELLERY", "SECOND_HAND_MARGIN_RULE_32_5"] = (
        "STANDARD_NEW_JEWELLERY"
    )
    original_purchase_cost_for_margin_inr: Optional[Decimal] = Field(default=None, ge=Decimal("0"))


class ExchangeQuoteRequest(OldGoldValuationInput):
    paired_new_jewellery: Optional[PairedNewJewelleryInput] = None


class ExchangeTransactionRequest(ExchangeQuoteRequest):
    customer_display_name: str = Field(..., min_length=1, max_length=120)
    item_description: str = Field(..., min_length=1, max_length=240)
    notes: Optional[str] = Field(default=None, max_length=500)


def _compute_quote(body: ExchangeQuoteRequest) -> Dict[str, Any]:
    val_result = calculate_old_gold_valuation(body)
    response: Dict[str, Any] = val_result.model_dump(mode="json")

    if body.paired_new_jewellery is not None:
        pj = body.paired_new_jewellery
        billing_input = NewJewelleryBillingInput(
            gold_weight_g=pj.gold_weight_g,
            purity_karat=pj.purity_karat,
            applicable_rate_per_gram=pj.applicable_rate_per_gram,
            rate_status=pj.rate_status,
            making_charge_type=pj.making_charge_type,
            making_charge_value=pj.making_charge_value,
            other_disclosed_charges_inr=pj.other_disclosed_charges_inr,
            exchange_credit_inr=val_result.net_exchange_value_inr,
            supply_scope=pj.supply_scope,
            billing_mode=pj.billing_mode,
            original_purchase_cost_for_margin_inr=pj.original_purchase_cost_for_margin_inr,
        )
        billing_result = calculate_new_jewellery_billing(billing_input)
        response["paired_billing"] = billing_result.model_dump(mode="json")
    else:
        response["paired_billing"] = None

    return response


@router.post("/quote")
def create_exchange_quote(
    body: ExchangeQuoteRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return _compute_quote(body)


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_exchange_transaction(
    body: ExchangeTransactionRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
    repo: BaseRepository = Depends(get_repository),
):
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required for exchange transaction creation.",
        )

    idem_key = idempotency_key.strip()
    endpoint = "POST /api/v1/exchange/transactions"
    req_hash = sha256_hex(canonical_json_bytes(body.model_dump(mode="json")))

    existing = repo.get_idempotency_record(principal.store_id, endpoint, idem_key)
    if existing:
        if existing["request_sha256"] != req_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key was already used with a different request payload.",
            )
        return JSONResponse(
            status_code=existing["response_status"],
            content=existing["response_body"],
        )

    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()
    val_result = calculate_old_gold_valuation(body)
    paired_billing = None
    if body.paired_new_jewellery is not None:
        pj = body.paired_new_jewellery
        paired_billing = calculate_new_jewellery_billing(
            NewJewelleryBillingInput(
                gold_weight_g=pj.gold_weight_g,
                purity_karat=pj.purity_karat,
                applicable_rate_per_gram=pj.applicable_rate_per_gram,
                rate_status=pj.rate_status,
                making_charge_type=pj.making_charge_type,
                making_charge_value=pj.making_charge_value,
                other_disclosed_charges_inr=pj.other_disclosed_charges_inr,
                exchange_credit_inr=val_result.net_exchange_value_inr,
                supply_scope=pj.supply_scope,
                billing_mode=pj.billing_mode,
                original_purchase_cost_for_margin_inr=pj.original_purchase_cost_for_margin_inr,
            )
        )

    tx_id = str(uuid4())
    tx_code = f"TXN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{tx_id[:6].upper()}"
    tx_type = "EXCHANGE" if paired_billing else "OLD_GOLD_BUY"
    net_settlement = (
        paired_billing.final_payable_amount_inr
        if paired_billing
        else val_result.net_exchange_value_inr
    )
    gross_payable = (
        paired_billing.gross_invoice_total_inr
        if paired_billing
        else val_result.indicative_gold_value_inr
    )
    gst_total = paired_billing.total_gst_inr if paired_billing else Decimal("0.00")

    tx_record = {
        "id": tx_id,
        "store_id": principal.store_id,
        "customer_id": None,
        "customer_display_name": body.customer_display_name.strip(),
        "transaction_code": tx_code,
        "transaction_type": tx_type,
        "status": "FINALIZED",
        "currency": "INR",
        "gross_payable_inr": str(gross_payable),
        "gst_total_inr": str(gst_total),
        "exchange_credit_inr": str(val_result.net_exchange_value_inr),
        "net_settlement_inr": str(net_settlement),
        "notes": body.notes,
        "is_demo": 1 if settings.demo_mode else 0,
        "created_by": principal.user_id,
        "created_at": now,
        "updated_at": now,
    }

    old_item = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "transaction_id": tx_id,
        "inventory_item_id": None,
        "item_role": "OLD_GOLD_IN",
        "description": body.item_description.strip(),
        "gross_weight_g": str(val_result.original_gross_weight_g),
        "stone_weight_g": str(val_result.stone_weight_g),
        "non_gold_weight_g": str(val_result.other_non_gold_weight_g),
        "net_weight_g": str(val_result.net_gold_weight_g),
        "tested_purity_fraction": str(val_result.tested_purity_fraction),
        "hallmark_karat": val_result.hallmark_claimed_karat,
        "huid": None,
        "gold_rate_per_gram": str(val_result.applicable_rate_per_gram_inr),
        "making_charge_type": None,
        "making_charge_value": "0.00",
        "created_at": now,
    }

    old_breakdown = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "transaction_id": tx_id,
        "breakdown_kind": "OLD_GOLD_VALUATION",
        "gross_weight_g": str(val_result.original_gross_weight_g),
        "removed_non_gold_g": str(val_result.removed_non_gold_weight_g),
        "net_gold_weight_g": str(val_result.net_gold_weight_g),
        "tested_purity_fraction": str(val_result.tested_purity_fraction),
        "fine_gold_content_g": str(val_result.fine_gold_content_g),
        "applicable_rate_per_gram": str(val_result.applicable_rate_per_gram_inr),
        "indicative_gold_value_inr": str(val_result.indicative_gold_value_inr),
        "making_charges_inr": "0.00",
        "other_charges_inr": str(val_result.other_disclosed_charges_inr),
        "deductions_total_inr": str(val_result.deductions_total_inr),
        "taxable_value_inr": "0.00",
        "cgst_inr": "0.00",
        "sgst_inr": "0.00",
        "igst_inr": "0.00",
        "exchange_credit_inr": str(val_result.net_exchange_value_inr),
        "final_amount_inr": str(val_result.net_exchange_value_inr),
        "calculation_metadata": json.dumps(
            {
                "rounding_rule": val_result.rounding_rule,
                "purity_conversion_rule": val_result.purity_conversion_rule,
                "calculation_steps": val_result.calculation_steps,
            }
        ),
        "created_at": now,
    }

    new_item_record = None
    new_bd_record = None
    if paired_billing and body.paired_new_jewellery:
        pj = body.paired_new_jewellery
        new_item_record = {
            "id": str(uuid4()),
            "store_id": principal.store_id,
            "transaction_id": tx_id,
            "inventory_item_id": None,
            "item_role": "NEW_JEWELLERY_OUT",
            "description": pj.description,
            "gross_weight_g": str(paired_billing.gold_weight_g),
            "stone_weight_g": "0.0000",
            "non_gold_weight_g": "0.0000",
            "net_weight_g": str(paired_billing.gold_weight_g),
            "tested_purity_fraction": None,
            "hallmark_karat": pj.purity_karat,
            "huid": None,
            "gold_rate_per_gram": str(paired_billing.applicable_rate_per_gram_inr),
            "making_charge_type": pj.making_charge_type,
            "making_charge_value": str(pj.making_charge_value),
            "created_at": now,
        }
        new_bd_record = {
            "id": str(uuid4()),
            "store_id": principal.store_id,
            "transaction_id": tx_id,
            "breakdown_kind": "NEW_JEWELLERY_BILLING",
            "gross_weight_g": str(paired_billing.gold_weight_g),
            "removed_non_gold_g": "0.0000",
            "net_gold_weight_g": str(paired_billing.gold_weight_g),
            "tested_purity_fraction": None,
            "fine_gold_content_g": None,
            "applicable_rate_per_gram": str(paired_billing.applicable_rate_per_gram_inr),
            "indicative_gold_value_inr": str(paired_billing.gold_value_inr),
            "making_charges_inr": str(paired_billing.making_charges_inr),
            "other_charges_inr": str(paired_billing.other_disclosed_charges_inr),
            "deductions_total_inr": "0.00",
            "taxable_value_inr": str(paired_billing.taxable_value_inr),
            "cgst_inr": str(paired_billing.cgst_inr),
            "sgst_inr": str(paired_billing.sgst_inr),
            "igst_inr": str(paired_billing.igst_inr),
            "exchange_credit_inr": str(paired_billing.exchange_credit_inr),
            "final_amount_inr": str(paired_billing.final_payable_amount_inr),
            "calculation_metadata": json.dumps(
                {
                    "gst_policy_version": paired_billing.gst_policy_version,
                    "calculation_steps": paired_billing.calculation_steps,
                }
            ),
            "created_at": now,
        }

    deduction_rows = [
        {
            "id": str(uuid4()),
            "store_id": principal.store_id,
            "transaction_id": tx_id,
            "label": d.label,
            "deduction_type": d.deduction_type,
            "amount_inr": str(d.amount_inr),
            "percentage_equivalent": str(d.percentage_of_gold_value),
            "disclosed_to_customer": 1 if d.disclosed_to_customer else 0,
            "reason": d.reason,
            "created_at": now,
        }
        for d in val_result.deductions
    ]

    ledger_svc = get_ledger_service()
    if isinstance(ledger_svc, Phase1LedgerStub):
        saved_tx = repo.create_exchange_transaction(
            transaction=tx_record,
            item=old_item,
            breakdown=old_breakdown,
            deductions=deduction_rows,
            new_jewellery_item=new_item_record,
            new_jewellery_breakdown=new_bd_record,
        )
        stub_res = ledger_svc.issue_exchange_certificate_and_qr(
            store_id=principal.store_id,
            transaction_id=tx_id,
            canonical_payload={"transaction_code": tx_code, "net_settlement_inr": str(net_settlement)},
            actor_id=principal.user_id,
        )
        response_payload = {
            "transaction": saved_tx,
            "breakdown": val_result.model_dump(mode="json"),
            "paired_billing": paired_billing.model_dump(mode="json") if paired_billing else None,
            "certificate": stub_res["certificate"],
            "qr_verification": stub_res["qr_verification"],
            "ledger_stub_reason": stub_res.get("stub_reason"),
        }
        repo.save_idempotency_record(
            store_id=principal.store_id,
            endpoint=endpoint,
            idempotency_key=idem_key,
            request_sha256=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=response_payload,
        )
        return response_payload

    cert_summary = {
        "gross_weight_g": str(val_result.original_gross_weight_g),
        "net_gold_weight_g": str(val_result.net_gold_weight_g),
        "tested_purity_fraction": str(val_result.tested_purity_fraction),
        "fine_gold_content_g": str(val_result.fine_gold_content_g),
        "deductions_total_inr": str(val_result.deductions_total_inr),
        "net_settlement_inr": str(net_settlement),
    }
    prepared = LedgerService.prepare_exchange_certificate_and_qr(
        store_id=principal.store_id,
        transaction_id=tx_id,
        transaction_code=tx_code,
        net_settlement_inr=str(net_settlement),
        summary=cert_summary,
        actor_id=principal.user_id,
    )

    # Pre-assemble response body (transaction details hydrated after atomic commit)
    response_payload = {
        "transaction": tx_record,
        "breakdown": val_result.model_dump(mode="json"),
        "paired_billing": paired_billing.model_dump(mode="json") if paired_billing else None,
        "certificate": prepared["certificate"],
        "qr_verification": prepared["qr_verification"],
        "ledger_stub_reason": None,
    }

    try:
        bundle_res = repo.create_exchange_bundle_atomic(
            transaction=tx_record,
            item=old_item,
            breakdown=old_breakdown,
            deductions=deduction_rows,
            new_jewellery_item=new_item_record,
            new_jewellery_breakdown=new_bd_record,
            signing_keys=prepared["signing_keys"],
            certificate=prepared["certificate_row"],
            session=prepared["session_row"],
            ledger_builder=prepared["ledger_builder"],
            idempotency_record={
                "store_id": principal.store_id,
                "endpoint": endpoint,
                "idempotency_key": idem_key,
                "request_sha256": req_hash,
                "response_status": status.HTTP_201_CREATED,
                "response_body": response_payload,
            },
        )
    except (sqlite3.IntegrityError, PgUniqueViolation) as exc:
        # Handle concurrent race on Idempotency-Key safely
        raced = repo.get_idempotency_record(principal.store_id, endpoint, idem_key)
        if raced:
            if raced["request_sha256"] != req_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency-Key was already used with a different request payload.",
                ) from exc
            return JSONResponse(
                status_code=raced["response_status"],
                content=raced["response_body"],
            )
        raise

    response_payload["transaction"] = bundle_res["transaction"]
    return response_payload


@router.get("/transactions")
def list_exchange_transactions(
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_exchange_transactions(principal.store_id)
    return {
        "items": items,
        "total": len(items),
        "demo_data_included": any(i.get("is_demo") for i in items),
    }


@router.get("/transactions/{transaction_id}")
def get_exchange_transaction(
    transaction_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    tx = repo.get_exchange_transaction(principal.store_id, transaction_id)
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found in this store.",
        )
    return tx
