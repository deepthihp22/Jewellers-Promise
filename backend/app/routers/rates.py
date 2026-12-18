"""Gold Rates router (/api/v1/rates/*)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import AuthPrincipal, get_current_principal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.engines.gold_rates import (
    GoldRateRecord,
    annotate_staleness,
)
from app.services.ledger_stub import get_ledger_service

router = APIRouter(prefix="/rates", tags=["Gold Rates"])


class ManualGoldRateRequest(BaseModel):
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"]
    rate_per_gram: Decimal = Field(..., gt=Decimal("0"))
    override_reason: str = Field(..., min_length=3, max_length=300)


class ManualGoldRateBatchRequest(BaseModel):
    rate_24k: Decimal = Field(..., gt=Decimal("0"))
    rate_22k: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    rate_18k: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    effective_date: Optional[str] = Field(default=None, max_length=40)
    override_reason: str = Field(default="Manual store rate configuration", min_length=3, max_length=300)


@router.get("")
async def list_rates(
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: BaseRepository = Depends(get_repository),
):
    """Return manually configured store gold rates persisted in the database.

    External live gold-price APIs are disabled; no prices are fabricated when unconfigured.
    """
    settings = get_settings()
    stored = repo.list_gold_rates(principal.store_id)
    records: list[GoldRateRecord] = []

    if stored:
        for row in stored:
            rec = GoldRateRecord(**row)
            records.append(annotate_staleness(rec, settings.gold_rate_stale_minutes))
        return {"items": [r.model_dump() for r in records], "is_demo": False}

    return {"items": [], "is_demo": False}


@router.post("/manual/batch", status_code=status.HTTP_201_CREATED)
def set_manual_rate_batch(
    body: ManualGoldRateBatchRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager")),
    repo: BaseRepository = Depends(get_repository),
):
    """Save 24K, 22K, and 18K manual store gold rates using exact Decimal arithmetic.

    If 22K or 18K are omitted, they are derived as 24K * 22 / 24 and 24K * 18 / 24.
    Individually provided purity rates are persisted exactly as entered.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if body.effective_date:
        try:
            eff_dt = datetime.fromisoformat(f"{body.effective_date[:10]}T00:00:00+00:00")
            effective_iso = eff_dt.isoformat()
        except ValueError:
            effective_iso = now.isoformat()
    else:
        effective_iso = now.isoformat()

    q = Decimal("0.01")
    r24 = body.rate_24k.quantize(q, rounding=ROUND_HALF_UP)
    r22 = (
        body.rate_22k.quantize(q, rounding=ROUND_HALF_UP)
        if body.rate_22k is not None
        else (r24 * Decimal("22") / Decimal("24")).quantize(q, rounding=ROUND_HALF_UP)
    )
    r18 = (
        body.rate_18k.quantize(q, rounding=ROUND_HALF_UP)
        if body.rate_18k is not None
        else (r24 * Decimal("18") / Decimal("24")).quantize(q, rounding=ROUND_HALF_UP)
    )

    saved = []
    for karat, val in (("24K", r24), ("22K", r22), ("18K", r18)):
        rec = GoldRateRecord(
            store_id=principal.store_id,
            purity_karat=karat,
            rate_per_gram=val,
            provider=f"Manual Store Rate ({principal.full_name})",
            status="MANUAL",
            effective_at=effective_iso,
            expires_at=(now + timedelta(hours=24)).isoformat(),
            override_reason=body.override_reason,
            created_by=principal.user_id,
        )
        repo.insert_gold_rate(rec.model_dump())
        get_ledger_service().append_event(
            store_id=principal.store_id,
            event_type="GOLD_RATE_MANUAL_OVERRIDE",
            entity_type="gold_rate",
            entity_id=rec.id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"Manual store gold rate saved: {karat} = INR {val}/g",
            payload={
                "purity_karat": karat,
                "rate_per_gram": str(val),
                "effective_date": effective_iso[:10],
                "reason": body.override_reason,
            },
        )
        saved.append(annotate_staleness(rec, settings.gold_rate_stale_minutes).model_dump())
    return {"items": saved, "is_demo": False}


@router.post("/manual", status_code=status.HTTP_201_CREATED)
def set_manual_rate(
    body: ManualGoldRateRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager")),
    repo: BaseRepository = Depends(get_repository),
):
    settings = get_settings()
    now = datetime.now(timezone.utc)
    val = body.rate_per_gram.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rec = GoldRateRecord(
        store_id=principal.store_id,
        purity_karat=body.purity_karat,
        rate_per_gram=val,
        provider=f"Manual Store Override ({principal.full_name})",
        status="MANUAL",
        effective_at=now.isoformat(),
        expires_at=(now + timedelta(hours=12)).isoformat(),
        override_reason=body.override_reason,
        created_by=principal.user_id,
    )
    repo.insert_gold_rate(rec.model_dump())
    get_ledger_service().append_event(
        store_id=principal.store_id,
        event_type="GOLD_RATE_MANUAL_OVERRIDE",
        entity_type="gold_rate",
        entity_id=rec.id,
        actor_id=principal.user_id,
        actor_role=principal.role,
        description=f"Manual gold rate override: {body.purity_karat} = INR {val}/g",
        payload={"purity_karat": body.purity_karat, "rate_per_gram": str(val), "reason": body.override_reason},
    )
    return annotate_staleness(rec, settings.gold_rate_stale_minutes).model_dump()
