"""Atomic Karigar Job Card service with dual-party PIN confirmation & fine-gold reconciliation."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException, status

from app.core.config import get_settings
from app.core.crypto import canonical_json_bytes, sha256_hex
from app.core.security import (
    AuthPrincipal,
    PIN_LOCKOUT_SECONDS,
    PIN_MAX_ATTEMPTS,
    enforce_store_ownership,
    hash_pin,
    verify_pin,
)
from app.db.base import BaseRepository
from app.engines.fine_gold_reconciliation import (
    FineGoldReconciliationInput,
    karat_to_purity_fraction,
    reconcile_fine_gold,
)
from app.engines.old_gold_valuation import quantize_money, quantize_weight
from app.services.ledger import LedgerService
from app.services.ledger_stub import Phase1LedgerStub, get_ledger_service

VALID_JOB_STATUSES = (
    "DRAFT",
    "AWAITING_CONFIRMATION",
    "ISSUED",
    "IN_PROGRESS",
    "RETURNED",
    "RECONCILIATION",
    "SETTLED",
    "DISPUTED",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _job_ledger_bundle(
    *,
    store_id: str,
    event_type: str,
    entity_id: str,
    actor_id: Optional[str],
    actor_role: Optional[str],
    description: str,
    payload: Dict[str, Any],
):
    if isinstance(get_ledger_service(), Phase1LedgerStub):
        return None
    return LedgerService.build_ledger_bundle(
        store_id=store_id,
        event_type=event_type,
        entity_type="karigar_job_card",
        entity_id=entity_id,
        actor_id=actor_id,
        actor_role=actor_role,
        description=description,
        payload=payload,
    )


def _compute_terms_hash(job: Dict[str, Any], handover_ref: str) -> str:
    payload = {
        "job_code": job["job_code"],
        "karigar_name": job["karigar_name"],
        "purity_karat": job["purity_karat"],
        "issued_purity_fraction": str(job["issued_purity_fraction"]),
        "issued_gold_g": str(job["issued_gold_g"]),
        "wastage_allowance_g": str(job["wastage_allowance_g"]),
        "labour_rate_inr": str(job["labour_rate_inr"]),
        "due_date": job.get("due_date") or "",
        "handover_ref": handover_ref,
    }
    return sha256_hex(canonical_json_bytes(payload))


def _ensure_job_access(principal: AuthPrincipal, job: Dict[str, Any]) -> None:
    enforce_store_ownership(principal, job["store_id"])
    if principal.role == "karigar":
        karigar_uid = job.get("karigar_user_id")
        if karigar_uid and str(karigar_uid) != str(principal.user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Karigar can only access job cards assigned to their account.",
            )


def _verify_actor_pin(repo: BaseRepository, principal: AuthPrincipal, pin: str) -> Dict[str, Any]:
    pin_record = repo.get_user_pin(principal.store_id, principal.user_id)
    if not pin_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No confirmation PIN is configured for your account. Set your PIN first.",
        )

    now = datetime.now(timezone.utc)
    locked_until_raw = pin_record.get("locked_until")
    if locked_until_raw:
        locked_until = datetime.fromisoformat(locked_until_raw)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="PIN verification is temporarily locked due to repeated failed attempts.",
            )

    if not verify_pin(pin, pin_record["pin_salt"], pin_record["pin_hash"]):
        attempts = int(pin_record.get("failed_attempts") or 0) + 1
        lock_ts: Optional[str] = None
        if attempts >= PIN_MAX_ATTEMPTS:
            lock_ts = (now + timedelta(seconds=PIN_LOCKOUT_SECONDS)).isoformat()
        repo.record_pin_attempt(principal.store_id, principal.user_id, attempts, lock_ts)
        if lock_ts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many invalid PIN attempts. Confirmation locked for 15 minutes.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid confirmation PIN.",
        )

    if int(pin_record.get("failed_attempts") or 0) > 0 or locked_until_raw:
        repo.record_pin_attempt(principal.store_id, principal.user_id, 0, None)
    return pin_record


def create_job_card(
    repo: BaseRepository,
    principal: AuthPrincipal,
    *,
    karigar_name: str,
    karigar_user_id: Optional[str],
    inventory_item_id: Optional[str],
    design_name: str,
    purity_karat: str,
    issued_purity_fraction: Optional[Decimal],
    quantity: int,
    issued_gold_g: Decimal,
    expected_min_g: Decimal,
    expected_max_g: Decimal,
    wastage_allowance_g: Decimal,
    labour_rate_inr: Decimal,
    gold_rate_per_gram_inr: Optional[Decimal],
    tolerance_g: Decimal,
    due_date: Optional[str],
    request_confirmation: bool = True,
) -> Dict[str, Any]:
    purity_frac = (
        issued_purity_fraction
        if issued_purity_fraction is not None
        else karat_to_purity_fraction(purity_karat)
    )
    if purity_frac <= Decimal("0") or purity_frac > Decimal("1"):
        raise ValueError("issued_purity_fraction must be in (0, 1].")
    if issued_gold_g <= Decimal("0"):
        raise ValueError("issued_gold_g must be > 0.")
    if expected_min_g < Decimal("0") or expected_max_g < expected_min_g:
        raise ValueError("expected_max_g must be >= expected_min_g >= 0.")
    if wastage_allowance_g < Decimal("0") or labour_rate_inr < Decimal("0") or tolerance_g < Decimal("0"):
        raise ValueError("wastage_allowance_g, labour_rate_inr, and tolerance_g must be >= 0.")

    issued_gross = quantize_weight(issued_gold_g)
    issued_fine = quantize_weight(issued_gross * purity_frac)
    now = _now_iso()
    job_id = str(uuid4())
    job_code = f"JOB-{now[2:4]}{now[5:7]}-{job_id[:4].upper()}"
    initial_status = "AWAITING_CONFIRMATION" if request_confirmation else "DRAFT"

    reserve_inv = None
    if inventory_item_id:
        inv_item = repo.get_inventory_item(principal.store_id, inventory_item_id)
        if not inv_item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found.")
        if inv_item["lifecycle_status"] != "IN_STOCK":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Inventory item '{inv_item['sku']}' is '{inv_item['lifecycle_status']}', not IN_STOCK.",
            )
        reserve_inv = {
            "inventory_item_id": inv_item["id"],
            "changed_by": principal.user_id,
            "changed_at": now,
            "note": f"Reserved for Karigar job {job_code}",
        }

    job_row = {
        "id": job_id,
        "store_id": principal.store_id,
        "job_code": job_code,
        "karigar_user_id": karigar_user_id,
        "karigar_name": karigar_name.strip(),
        "inventory_item_id": reserve_inv["inventory_item_id"] if reserve_inv else None,
        "design_name": design_name.strip(),
        "purity_karat": purity_karat,
        "issued_purity_fraction": str(purity_frac),
        "quantity": quantity,
        "issued_gold_g": str(issued_gross),
        "issued_fine_gold_g": str(issued_fine),
        "expected_min_g": str(quantize_weight(expected_min_g)),
        "expected_max_g": str(quantize_weight(expected_max_g)),
        "wastage_allowance_g": str(quantize_weight(wastage_allowance_g)),
        "labour_rate_inr": str(quantize_money(labour_rate_inr)),
        "gold_rate_per_gram_inr": str(quantize_money(gold_rate_per_gram_inr)) if gold_rate_per_gram_inr else None,
        "tolerance_g": str(quantize_weight(tolerance_g)),
        "status": initial_status,
        "due_date": due_date,
        "is_demo": 0,
        "created_at": now,
        "updated_at": now,
    }

    event_row = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job_id,
        "event_type": "JOB_CREATED",
        "from_status": None,
        "to_status": initial_status,
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps(
            {
                "job_code": job_code,
                "issued_gold_g": str(issued_gross),
                "issued_purity_fraction": str(purity_frac),
                "issued_fine_gold_g": str(issued_fine),
                "inventory_item_id": job_row["inventory_item_id"],
            }
        ),
        "note": f"Job card created for {karigar_name.strip()}",
        "created_at": now,
    }

    ledger_bundle = _job_ledger_bundle(
        store_id=principal.store_id,
        event_type="JOB_CREATED",
        entity_id=job_id,
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"Created Karigar job {job_code} ({issued_gross}g @ {purity_frac})",
        payload={"job_code": job_code, "status": initial_status},
    )
    return repo.create_job_card_atomic(
        job_row, event_row, reserve_inventory=reserve_inv, ledger_bundle=ledger_bundle
    )


def request_job_confirmation(
    repo: BaseRepository,
    principal: AuthPrincipal,
    job_id: str,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    _ensure_job_access(principal, job)
    if job["status"] != "DRAFT":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot request confirmation from status '{job['status']}'.",
        )
    now = _now_iso()
    event = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "event_type": "CONFIRMATION_REQUESTED",
        "from_status": "DRAFT",
        "to_status": "AWAITING_CONFIRMATION",
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps({"handover_ref": "ISSUE"}),
        "note": note or "Dual-party confirmation requested for handover",
        "created_at": now,
    }
    return repo.record_intermediate_handover_atomic(
        principal.store_id, job["id"], "AWAITING_CONFIRMATION", event
    )


def submit_party_confirmation(
    repo: BaseRepository,
    principal: AuthPrincipal,
    job_id: str,
    *,
    pin: str,
    handover_type: str = "ISSUE_HANDOVER",
    handover_ref: str = "ISSUE",
    note: Optional[str] = None,
) -> Dict[str, Any]:
    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    _ensure_job_access(principal, job)

    if handover_type == "ISSUE_HANDOVER" and job["status"] not in ("DRAFT", "AWAITING_CONFIRMATION"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Issue handover confirmation not allowed in status '{job['status']}'.",
        )

    # Determine party_role strictly from authenticated JWT role
    if principal.role in ("owner", "manager", "staff"):
        party_role = "jeweller"
    elif principal.role == "karigar":
        party_role = "karigar"
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{principal.role}' cannot submit handover confirmation.",
        )

    existing_confs = [
        c for c in job.get("confirmations", []) if c.get("handover_ref") == handover_ref
    ]
    for c in existing_confs:
        if c["party_role"] == party_role:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"'{party_role}' has already confirmed handover '{handover_ref}'.",
            )
        if c.get("actor_id") and str(c["actor_id"]) == str(principal.user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Same actor cannot confirm both jeweller and karigar parties.",
            )

    # Verify authenticated actor's own PIN
    _verify_actor_pin(repo, principal, pin)
    # Store a fresh verification hash snapshot (never plaintext)
    snap_salt, snap_hash = hash_pin(pin)

    now = _now_iso()
    terms_hash = _compute_terms_hash(job, handover_ref)
    conf_row = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "party_role": party_role,
        "actor_id": principal.user_id,
        "handover_type": handover_type,
        "handover_ref": handover_ref,
        "pin_salt": snap_salt,
        "pin_hash": snap_hash,
        "terms_hash": terms_hash,
        "failed_attempts": 0,
        "locked_until": None,
        "confirmed_at": now,
        "created_at": now,
    }

    other_party = "karigar" if party_role == "jeweller" else "jeweller"
    both_confirmed = any(c["party_role"] == other_party for c in existing_confs)

    new_status: Optional[str] = None
    handover_confirmed_at: Optional[str] = None
    material_event: Optional[Dict[str, Any]] = None

    if handover_type == "ISSUE_HANDOVER":
        if both_confirmed:
            new_status = "ISSUED"
            handover_confirmed_at = now
            material_event = {
                "id": str(uuid4()),
                "store_id": principal.store_id,
                "job_card_id": job["id"],
                "event_kind": "ISSUE",
                "alloy_weight_g": str(job["issued_gold_g"]),
                "purity_fraction": str(job["issued_purity_fraction"]),
                "fine_gold_g": str(
                    job.get("issued_fine_gold_g")
                    or quantize_weight(
                        Decimal(job["issued_gold_g"]) * Decimal(job["issued_purity_fraction"])
                    )
                ),
                "measurement_source": "MANUAL",
                "evidence_asset_id": None,
                "actor_id": principal.user_id,
                "note": note or f"Dual-party handover confirmed ({party_role} completed)",
                "created_at": now,
            }
        elif job["status"] == "DRAFT":
            new_status = "AWAITING_CONFIRMATION"

    event_row = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "event_type": "HANDOVER_ISSUED" if new_status == "ISSUED" else f"PARTY_CONFIRMED_{party_role.upper()}",
        "from_status": job["status"],
        "to_status": new_status or job["status"],
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps(
            {
                "party_role": party_role,
                "handover_type": handover_type,
                "handover_ref": handover_ref,
                "terms_hash": terms_hash,
                "both_confirmed": both_confirmed,
            }
        ),
        "note": note or f"{party_role.title()} confirmed {handover_type} ({handover_ref})",
        "created_at": now,
    }

    target_status = new_status or job["status"]
    ledger_bundle = _job_ledger_bundle(
        store_id=principal.store_id,
        event_type=event_row["event_type"],
        entity_id=job["id"],
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"{job['job_code']}: {event_row['note']}",
        payload={"job_code": job["job_code"], "party_role": party_role, "status": target_status},
    )
    return repo.record_job_confirmation_atomic(
        principal.store_id,
        job["id"],
        conf_row,
        event_row,
        new_status=new_status,
        handover_confirmed_at=handover_confirmed_at,
        material_event=material_event,
        ledger_bundle=ledger_bundle,
    )


def record_intermediate_handover(
    repo: BaseRepository,
    principal: AuthPrincipal,
    job_id: str,
    *,
    stage_name: str,
    alloy_weight_g: Optional[Decimal] = None,
    purity_fraction: Optional[Decimal] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    _ensure_job_access(principal, job)

    if job["status"] not in ("ISSUED", "IN_PROGRESS"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Intermediate handover requires status ISSUED or IN_PROGRESS, got '{job['status']}'.",
        )

    now = _now_iso()
    material_event = None
    if alloy_weight_g is not None and alloy_weight_g > Decimal("0"):
        eff_purity = purity_fraction or Decimal(job["issued_purity_fraction"])
        fine_g = quantize_weight(alloy_weight_g * eff_purity)
        material_event = {
            "id": str(uuid4()),
            "store_id": principal.store_id,
            "job_card_id": job["id"],
            "event_kind": "ISSUE",
            "alloy_weight_g": str(quantize_weight(alloy_weight_g)),
            "purity_fraction": str(eff_purity),
            "fine_gold_g": str(fine_g),
            "measurement_source": "MANUAL",
            "evidence_asset_id": None,
            "actor_id": principal.user_id,
            "note": note or f"Intermediate stage: {stage_name}",
            "created_at": now,
        }

    event = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "event_type": "INTERMEDIATE_HANDOVER",
        "from_status": job["status"],
        "to_status": "IN_PROGRESS",
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps({"stage_name": stage_name}),
        "note": note or f"Intermediate handover: {stage_name}",
        "created_at": now,
    }
    return repo.record_intermediate_handover_atomic(
        principal.store_id, job["id"], "IN_PROGRESS", event, material_event=material_event
    )


def record_job_return(
    repo: BaseRepository,
    principal: AuthPrincipal,
    job_id: str,
    *,
    returned_piece_g: Decimal,
    returned_purity_fraction: Optional[Decimal],
    recovered_scrap_g: Decimal,
    recovered_scrap_purity_fraction: Optional[Decimal],
    documented_process_loss_g: Decimal,
    measurement_source: str = "MANUAL",
    note: Optional[str] = None,
) -> Dict[str, Any]:
    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    _ensure_job_access(principal, job)

    if job["status"] not in ("ISSUED", "IN_PROGRESS"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot record return when job status is '{job['status']}' (must be ISSUED or IN_PROGRESS).",
        )
    if (
        returned_piece_g <= Decimal("0")
        and recovered_scrap_g <= Decimal("0")
        and documented_process_loss_g <= Decimal("0")
    ):
        raise ValueError("At least one returned weight, scrap weight, or documented loss must be > 0.")

    issued_purity = Decimal(job["issued_purity_fraction"])
    ret_purity = returned_purity_fraction or issued_purity
    scrap_purity = recovered_scrap_purity_fraction or issued_purity
    now = _now_iso()

    mat_events: List[Dict[str, Any]] = []
    if returned_piece_g > Decimal("0"):
        ret_w = quantize_weight(returned_piece_g)
        mat_events.append(
            {
                "id": str(uuid4()),
                "store_id": principal.store_id,
                "job_card_id": job["id"],
                "event_kind": "RETURN",
                "alloy_weight_g": str(ret_w),
                "purity_fraction": str(ret_purity),
                "fine_gold_g": str(quantize_weight(ret_w * ret_purity)),
                "measurement_source": measurement_source,
                "evidence_asset_id": None,
                "actor_id": principal.user_id,
                "note": note or "Returned ornament",
                "created_at": now,
            }
        )
    if recovered_scrap_g > Decimal("0"):
        scrap_w = quantize_weight(recovered_scrap_g)
        mat_events.append(
            {
                "id": str(uuid4()),
                "store_id": principal.store_id,
                "job_card_id": job["id"],
                "event_kind": "SCRAP",
                "alloy_weight_g": str(scrap_w),
                "purity_fraction": str(scrap_purity),
                "fine_gold_g": str(quantize_weight(scrap_w * scrap_purity)),
                "measurement_source": measurement_source,
                "evidence_asset_id": None,
                "actor_id": principal.user_id,
                "note": note or "Recovered scrap & dust",
                "created_at": now,
            }
        )
    if documented_process_loss_g > Decimal("0"):
        loss_w = quantize_weight(documented_process_loss_g)
        mat_events.append(
            {
                "id": str(uuid4()),
                "store_id": principal.store_id,
                "job_card_id": job["id"],
                "event_kind": "LOSS",
                "alloy_weight_g": str(loss_w),
                "purity_fraction": str(issued_purity),
                "fine_gold_g": str(quantize_weight(loss_w * issued_purity)),
                "measurement_source": measurement_source,
                "evidence_asset_id": None,
                "actor_id": principal.user_id,
                "note": note or "Documented process loss",
                "created_at": now,
            }
        )

    updates = {
        "returned_piece_g": str(quantize_weight(returned_piece_g)),
        "returned_purity_fraction": str(ret_purity),
        "recovered_scrap_g": str(quantize_weight(recovered_scrap_g)),
        "recovered_scrap_purity_fraction": str(scrap_purity),
        "documented_process_loss_g": str(quantize_weight(documented_process_loss_g)),
        "status": "RETURNED",
        "return_confirmed_at": now,
        "updated_at": now,
    }
    event = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "event_type": "RETURN_RECORDED",
        "from_status": job["status"],
        "to_status": "RETURNED",
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps(
            {
                "returned_piece_g": updates["returned_piece_g"],
                "recovered_scrap_g": updates["recovered_scrap_g"],
                "documented_process_loss_g": updates["documented_process_loss_g"],
            }
        ),
        "note": note or "Returned ornament, scrap, and documented loss recorded",
        "created_at": now,
    }
    ledger_bundle = _job_ledger_bundle(
        store_id=principal.store_id,
        event_type="JOB_RETURN_RECORDED",
        entity_id=job["id"],
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"{job['job_code']}: recorded return ({updates['returned_piece_g']}g, scrap {updates['recovered_scrap_g']}g)",
        payload={
            "job_code": job["job_code"],
            "returned_piece_g": updates["returned_piece_g"],
            "recovered_scrap_g": updates["recovered_scrap_g"],
            "documented_process_loss_g": updates["documented_process_loss_g"],
        },
    )
    return repo.record_job_return_atomic(
        principal.store_id, job["id"], updates, event, mat_events, ledger_bundle=ledger_bundle
    )


def reconcile_job_card(
    repo: BaseRepository,
    principal: AuthPrincipal,
    job_id: str,
    *,
    gold_rate_per_gram_inr: Optional[Decimal] = None,
    tolerance_g: Optional[Decimal] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    _ensure_job_access(principal, job)

    if job["status"] not in ("RETURNED", "RECONCILIATION"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Reconciliation requires status RETURNED or RECONCILIATION, got '{job['status']}'.",
        )
    if job.get("returned_piece_g") is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot reconcile job before return weights are recorded.",
        )

    eff_rate = gold_rate_per_gram_inr
    if eff_rate is None and job.get("gold_rate_per_gram_inr"):
        eff_rate = Decimal(job["gold_rate_per_gram_inr"])
    if eff_rate is None:
        rates = repo.list_gold_rates(principal.store_id)
        rate_24k = next((r for r in rates if r["purity_karat"] == "24K"), None)
        eff_rate = Decimal(rate_24k["rate_per_gram"]) if rate_24k else Decimal("8650.00")

    eff_tol = tolerance_g if tolerance_g is not None else Decimal(job.get("tolerance_g") or "0.0500")
    issued_purity = Decimal(job["issued_purity_fraction"])
    returned_purity = Decimal(job.get("returned_purity_fraction") or issued_purity)
    scrap_purity = Decimal(job.get("recovered_scrap_purity_fraction") or issued_purity)

    recon_input = FineGoldReconciliationInput(
        issued_gross_weight_g=Decimal(job["issued_gold_g"]),
        issued_purity=issued_purity,
        returned_gross_weight_g=Decimal(job["returned_piece_g"] or "0"),
        returned_purity=returned_purity,
        recovered_scrap_weight_g=Decimal(job.get("recovered_scrap_g") or "0"),
        recovered_scrap_purity=scrap_purity,
        documented_process_loss_g=Decimal(job.get("documented_process_loss_g") or "0"),
        documented_loss_purity=issued_purity,
        allowed_wastage_g=Decimal(job.get("wastage_allowance_g") or "0"),
        gold_rate_per_gram_inr=eff_rate,
        tolerance_g=eff_tol,
    )
    recon = reconcile_fine_gold(recon_input)
    recon_dict = recon.model_dump(mode="json")

    now = _now_iso()
    updates = {
        "signed_variance_g": str(recon.unexplained_variance_g),
        "reconciliation_json": json.dumps(recon_dict),
        "reconciliation_status": recon.reconciliation_status,
        "investigation_flag": 1 if recon.investigation_flag else 0,
        "gold_rate_per_gram_inr": str(quantize_money(eff_rate)),
        "tolerance_g": str(quantize_weight(eff_tol)),
        "status": "RECONCILIATION",
        "updated_at": now,
    }
    event = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "event_type": "RECONCILIATION_COMPUTED",
        "from_status": job["status"],
        "to_status": "RECONCILIATION",
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps(
            {
                "unexplained_variance_g": str(recon.unexplained_variance_g),
                "reconciliation_status": recon.reconciliation_status,
                "investigation_flag": recon.investigation_flag,
                "inr_impact": str(recon.inr_impact),
            }
        ),
        "note": note or recon.neutral_explanation,
        "created_at": now,
    }

    audit_report = None
    if recon.investigation_flag and recon.investigation_finding:
        settings = get_settings()
        audit_report = {
            "id": str(uuid4()),
            "store_id": principal.store_id,
            "explainer_id": "fine_gold_reconciliation_v1",
            "entity_type": "karigar_job_card",
            "entity_id": job["id"],
            "input_hash": sha256_hex(canonical_json_bytes(recon_input.model_dump(mode="json"))),
            "policy_version": settings.gst_policy_version,
            "provider": "DETERMINISTIC_EXPLAINER",
            "output_json": json.dumps(recon.investigation_finding.model_dump(mode="json")),
            "created_by": principal.user_id,
            "created_at": now,
        }

    ledger_bundle = _job_ledger_bundle(
        store_id=principal.store_id,
        event_type="JOB_RECONCILED",
        entity_id=job["id"],
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"{job['job_code']}: {recon.reconciliation_status} (variance {recon.unexplained_variance_g}g fine)",
        payload={
            "job_code": job["job_code"],
            "reconciliation_status": recon.reconciliation_status,
            "unexplained_variance_g": str(recon.unexplained_variance_g),
            "investigation_flag": recon.investigation_flag,
        },
    )
    return repo.save_job_reconciliation_atomic(
        principal.store_id, job["id"], updates, event, audit_report=audit_report, ledger_bundle=ledger_bundle
    )


def settle_or_dispute_job(
    repo: BaseRepository,
    principal: AuthPrincipal,
    job_id: str,
    *,
    resolution: str,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    if resolution not in ("SETTLED", "DISPUTED"):
        raise ValueError("resolution must be 'SETTLED' or 'DISPUTED'.")

    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    _ensure_job_access(principal, job)

    if job["status"] in ("SETTLED", "DISPUTED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is already closed with status '{job['status']}'.",
        )
    if job["status"] != "RECONCILIATION" or not job.get("reconciliation"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Job must complete fine-gold reconciliation before settlement or dispute.",
        )

    issue_confs = {
        c["party_role"]
        for c in job.get("confirmations", [])
        if c.get("handover_ref") == "ISSUE" and c.get("confirmed_at")
    }
    if not {"jeweller", "karigar"}.issubset(issue_confs):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot settle or dispute a job without completed dual-party handover confirmations.",
        )

    now = _now_iso()
    return_inv = None
    if resolution == "SETTLED" and job.get("inventory_item_id"):
        return_inv = {
            "inventory_item_id": job["inventory_item_id"],
            "changed_by": principal.user_id,
            "changed_at": now,
            "note": f"Returned to stock upon settlement of {job['job_code']}",
        }

    updates = {
        "status": resolution,
        "settlement_note": note,
        "settled_at": now,
        "settled_by": principal.user_id,
        "updated_at": now,
    }
    event = {
        "id": str(uuid4()),
        "store_id": principal.store_id,
        "job_card_id": job["id"],
        "event_type": f"JOB_{resolution}",
        "from_status": job["status"],
        "to_status": resolution,
        "actor_id": principal.user_id,
        "actor_role": principal.role,
        "payload_json": json.dumps({"resolution": resolution, "note": note or ""}),
        "note": note or f"Job marked {resolution}",
        "created_at": now,
    }

    ledger_bundle = _job_ledger_bundle(
        store_id=principal.store_id,
        event_type=f"JOB_{resolution}",
        entity_id=job["id"],
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"{job['job_code']} marked {resolution}",
        payload={"job_code": job["job_code"], "resolution": resolution},
    )
    return repo.settle_or_dispute_job_atomic(
        principal.store_id,
        job["id"],
        updates,
        event,
        return_inventory=return_inv,
        ledger_bundle=ledger_bundle,
    )
