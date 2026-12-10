"""Gold Rates router (/api/v1/rates/*)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import AuthPrincipal, get_current_principal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.engines.gold_rates import (
    DemoGoldRateProvider,
    ExternalHttpGoldRateProvider,
    GoldRateRecord,
    annotate_staleness,
    derive_9k_allowed,
)
from app.services.ledger_stub import get_ledger_service

router = APIRouter(prefix="/rates", tags=["Gold Rates"])


class ManualGoldRateRequest(BaseModel):
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"]
    rate_per_gram: Decimal = Field(..., gt=Decimal("0"))
    override_reason: str = Field(..., min_length=3, max_length=300)


@router.get("")
async def list_rates(
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: BaseRepository = Depends(get_repository),
):
    settings = get_settings()
    stored = repo.list_gold_rates(principal.store_id)
    records: list[GoldRateRecord] = []

    if settings.gold_rate_api_configured:
        try:
            provider = ExternalHttpGoldRateProvider(
                settings.gold_rate_api_url, settings.gold_rate_api_key
            )
            live = await provider.fetch_rates(principal.store_id, allow_9k=derive_9k_allowed())
            for r in live:
                repo.insert_gold_rate(r.model_dump())
                records.append(annotate_staleness(r, settings.gold_rate_stale_minutes))
            return {"items": [r.model_dump() for r in records], "is_demo": False}
        except Exception:
            # Fall back to cached DB rates marked CACHED if external feed fails
            for row in stored:
                rec = GoldRateRecord(**row)
                if rec.status == "LIVE":
                    rec.status = "CACHED"
                records.append(annotate_staleness(rec, settings.gold_rate_stale_minutes))
            if records:
                return {"items": [r.model_dump() for r in records], "is_demo": False}

    if stored:
        for row in stored:
            rec = GoldRateRecord(**row)
            records.append(annotate_staleness(rec, settings.gold_rate_stale_minutes))
        is_demo = all(r.status == "DEMO" for r in records)
        return {"items": [r.model_dump() for r in records], "is_demo": is_demo}

    if settings.demo_mode:
        demo_provider = DemoGoldRateProvider()
        demo_rates = await demo_provider.fetch_rates(principal.store_id)
        for r in demo_rates:
            records.append(annotate_staleness(r, settings.gold_rate_stale_minutes))
        return {"items": [r.model_dump() for r in records], "is_demo": True}

    return {"items": [], "is_demo": False}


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
