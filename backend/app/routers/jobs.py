"""Karigar Job Work & Fine-Gold Reconciliation router (/api/v1/jobs/*)."""

from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.security import AuthPrincipal, get_current_principal, require_roles
from app.db import get_repository
from app.services import job_cards as job_service

router = APIRouter(prefix="/jobs", tags=["Karigar Jobs"])


class JobCreateRequest(BaseModel):
    karigar_name: str = Field(..., min_length=1, max_length=120)
    karigar_user_id: Optional[str] = None
    inventory_item_id: Optional[str] = None
    design_name: str = Field(..., min_length=1, max_length=200)
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"] = "22K"
    issued_purity_fraction: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    quantity: int = Field(default=1, ge=1, le=500)
    issued_gold_g: Decimal = Field(..., gt=Decimal("0"))
    expected_min_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    expected_max_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    wastage_allowance_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    labour_rate_inr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    gold_rate_per_gram_inr: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    tolerance_g: Decimal = Field(default=Decimal("0.0500"), ge=Decimal("0"))
    due_date: Optional[str] = None
    request_confirmation: bool = True


class RequestConfirmationBody(BaseModel):
    note: Optional[str] = Field(default=None, max_length=300)


class PartyConfirmationRequest(BaseModel):
    pin: str = Field(..., min_length=4, max_length=8)
    handover_type: Literal["ISSUE_HANDOVER", "INTERMEDIATE_HANDOVER", "RETURN_HANDOVER"] = "ISSUE_HANDOVER"
    handover_ref: str = Field(default="ISSUE", min_length=1, max_length=64)
    note: Optional[str] = Field(default=None, max_length=300)


class IntermediateHandoverRequest(BaseModel):
    stage_name: str = Field(..., min_length=1, max_length=120)
    alloy_weight_g: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    purity_fraction: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    note: Optional[str] = Field(default=None, max_length=300)


class JobReturnRequest(BaseModel):
    returned_piece_g: Decimal = Field(..., ge=Decimal("0"))
    returned_purity_fraction: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    recovered_scrap_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    recovered_scrap_purity_fraction: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    documented_process_loss_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    measurement_source: Literal["MANUAL", "CAMERA_READ", "MEASURED", "IMPORTED", "SIMULATED"] = "MANUAL"
    note: Optional[str] = Field(default=None, max_length=300)


class JobReconcileRequest(BaseModel):
    gold_rate_per_gram_inr: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    tolerance_g: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    note: Optional[str] = Field(default=None, max_length=300)


class JobSettleRequest(BaseModel):
    resolution: Literal["SETTLED", "DISPUTED"] = "SETTLED"
    note: Optional[str] = Field(default=None, max_length=500)


class JobDisputeRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_job(
    body: JobCreateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
):
    repo = get_repository()
    return job_service.create_job_card(
        repo,
        principal,
        karigar_name=body.karigar_name,
        karigar_user_id=body.karigar_user_id,
        inventory_item_id=body.inventory_item_id,
        design_name=body.design_name,
        purity_karat=body.purity_karat,
        issued_purity_fraction=body.issued_purity_fraction,
        quantity=body.quantity,
        issued_gold_g=body.issued_gold_g,
        expected_min_g=body.expected_min_g,
        expected_max_g=body.expected_max_g,
        wastage_allowance_g=body.wastage_allowance_g,
        labour_rate_inr=body.labour_rate_inr,
        gold_rate_per_gram_inr=body.gold_rate_per_gram_inr,
        tolerance_g=body.tolerance_g,
        due_date=body.due_date,
        request_confirmation=body.request_confirmation,
    )


@router.get("")
def list_jobs(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
):
    repo = get_repository()
    karigar_filter = principal.user_id if principal.role == "karigar" else None
    all_items = repo.list_job_cards(
        principal.store_id,
        status=status_filter,
        karigar_user_id=karigar_filter,
        search=search,
    )
    paged = all_items[offset : offset + limit]
    return {
        "items": paged,
        "total": len(all_items),
        "limit": limit,
        "offset": offset,
        "demo_data_included": any(item.get("is_demo") for item in paged),
    }


@router.get("/{job_id}")
def get_job(
    job_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    repo = get_repository()
    job = repo.get_job_card(principal.store_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found.")
    job_service._ensure_job_access(principal, job)
    return job


@router.post("/{job_id}/request-confirmation")
def request_confirmation(
    job_id: str,
    body: RequestConfirmationBody = RequestConfirmationBody(),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
):
    repo = get_repository()
    return job_service.request_job_confirmation(repo, principal, job_id, note=body.note)


@router.post("/{job_id}/confirmations")
def submit_confirmation(
    job_id: str,
    body: PartyConfirmationRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
):
    repo = get_repository()
    return job_service.submit_party_confirmation(
        repo,
        principal,
        job_id,
        pin=body.pin,
        handover_type=body.handover_type,
        handover_ref=body.handover_ref,
        note=body.note,
    )


@router.post("/{job_id}/handover-confirm")
def confirm_handover(
    job_id: str,
    body: PartyConfirmationRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
):
    repo = get_repository()
    return job_service.submit_party_confirmation(
        repo,
        principal,
        job_id,
        pin=body.pin,
        handover_type="ISSUE_HANDOVER",
        handover_ref="ISSUE",
        note=body.note,
    )


@router.post("/{job_id}/intermediate-handover")
def record_intermediate(
    job_id: str,
    body: IntermediateHandoverRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
):
    repo = get_repository()
    return job_service.record_intermediate_handover(
        repo,
        principal,
        job_id,
        stage_name=body.stage_name,
        alloy_weight_g=body.alloy_weight_g,
        purity_fraction=body.purity_fraction,
        note=body.note,
    )


@router.post("/{job_id}/return")
def record_return(
    job_id: str,
    body: JobReturnRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
):
    repo = get_repository()
    return job_service.record_job_return(
        repo,
        principal,
        job_id,
        returned_piece_g=body.returned_piece_g,
        returned_purity_fraction=body.returned_purity_fraction,
        recovered_scrap_g=body.recovered_scrap_g,
        recovered_scrap_purity_fraction=body.recovered_scrap_purity_fraction,
        documented_process_loss_g=body.documented_process_loss_g,
        measurement_source=body.measurement_source,
        note=body.note,
    )


@router.post("/{job_id}/reconcile")
def reconcile_job(
    job_id: str,
    body: JobReconcileRequest = JobReconcileRequest(),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
):
    repo = get_repository()
    return job_service.reconcile_job_card(
        repo,
        principal,
        job_id,
        gold_rate_per_gram_inr=body.gold_rate_per_gram_inr,
        tolerance_g=body.tolerance_g,
        note=body.note,
    )


@router.post("/{job_id}/settle")
def settle_job(
    job_id: str,
    body: JobSettleRequest = JobSettleRequest(),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "karigar")),
):
    repo = get_repository()
    return job_service.settle_or_dispute_job(
        repo,
        principal,
        job_id,
        resolution=body.resolution,
        note=body.note,
    )


@router.post("/{job_id}/dispute")
def dispute_job(
    job_id: str,
    body: JobDisputeRequest = JobDisputeRequest(),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "karigar")),
):
    repo = get_repository()
    return job_service.settle_or_dispute_job(
        repo,
        principal,
        job_id,
        resolution="DISPUTED",
        note=body.note,
    )
