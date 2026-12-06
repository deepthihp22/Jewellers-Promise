"""Gold Rate Engine with provider abstraction, status tracking, stale warnings, and audit logging."""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings


SUPPORTED_PURITIES = ("24K", "22K", "18K", "14K")
PURITY_FACTORS: Dict[str, Decimal] = {
    "24K": Decimal("0.9990"),
    "22K": Decimal("0.9160"),
    "18K": Decimal("0.7500"),
    "14K": Decimal("0.5850"),
    "9K": Decimal("0.3750"),
}
RATE_STATUSES = ("LIVE", "CACHED", "MANUAL", "DEMO")


class GoldRateRecord(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    store_id: str
    purity_karat: str
    rate_per_gram: Decimal
    currency: str = "INR"
    unit: str = "GRAM"
    provider: str
    status: str  # LIVE | CACHED | MANUAL | DEMO
    effective_at: str
    expires_at: Optional[str] = None
    override_reason: Optional[str] = None
    created_by: Optional[str] = None
    is_stale: bool = False
    stale_warning: Optional[str] = None

    @field_validator("purity_karat")
    @classmethod
    def validate_purity(cls, v: str) -> str:
        val = v.upper().strip()
        if val not in ("24K", "22K", "18K", "14K", "9K"):
            raise ValueError(f"Unsupported purity '{v}'.")
        return val

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        val = v.upper().strip()
        if val not in RATE_STATUSES:
            raise ValueError(f"Invalid rate status '{v}'.")
        return val


class GoldRateProvider(ABC):
    """Abstraction so external live gold rate APIs can be plugged in cleanly."""

    @abstractmethod
    async def fetch_rates(self, store_id: str, allow_9k: bool = False) -> List[GoldRateRecord]:
        """Fetch rates from underlying source without mislabelling status."""


class ExternalHttpGoldRateProvider(GoldRateProvider):
    """External HTTP gold rate provider; never invents live rates on failure."""

    def __init__(self, api_url: str, api_key: str = ""):
        self.api_url = api_url
        self.api_key = api_key

    async def fetch_rates(self, store_id: str, allow_9k: bool = False) -> List[GoldRateRecord]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(self.api_url, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        now = datetime.now(timezone.utc)
        purities = list(SUPPORTED_PURITIES) + (["9K"] if allow_9k and "9K" in data else [])
        records: List[GoldRateRecord] = []
        for purity in purities:
            if purity in data:
                val = Decimal(str(data[purity])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                records.append(
                    GoldRateRecord(
                        store_id=store_id,
                        purity_karat=purity,
                        rate_per_gram=val,
                        provider=data.get("provider", "ExternalGoldFeed"),
                        status="LIVE",
                        effective_at=now.isoformat(),
                        expires_at=(now + timedelta(minutes=60)).isoformat(),
                    )
                )
        return records


class DemoGoldRateProvider(GoldRateProvider):
    """Clearly labelled SIMULATED/DEMO rate provider for offline/hackathon demonstration."""

    # Reference illustrative baseline (INR per gram, clearly marked DEMO)
    BASE_24K_INR = Decimal("8650.00")

    async def fetch_rates(self, store_id: str, allow_9k: bool = False) -> List[GoldRateRecord]:
        now = datetime.now(timezone.utc)
        purities = list(SUPPORTED_PURITIES)
        if allow_9k:
            purities.append("9K")
        records: List[GoldRateRecord] = []
        for purity in purities:
            factor = PURITY_FACTORS[purity] / PURITY_FACTORS["24K"]
            val = (self.BASE_24K_INR * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            records.append(
                GoldRateRecord(
                    store_id=store_id,
                    purity_karat=purity,
                    rate_per_gram=val,
                    provider="JewelersPromise-DemoFeed (SIMULATED)",
                    status="DEMO",
                    effective_at=now.isoformat(),
                    expires_at=(now + timedelta(minutes=60)).isoformat(),
                    override_reason="Simulated demonstration benchmark rate — not a live market quote.",
                )
            )
        return records


def annotate_staleness(record: GoldRateRecord, stale_minutes: int = 60) -> GoldRateRecord:
    """Attach explicit stale-rate warning if rate age exceeds threshold or is past expires_at."""
    now = datetime.now(timezone.utc)
    try:
        effective = datetime.fromisoformat(record.effective_at.replace("Z", "+00:00"))
        age_minutes = (now - effective).total_seconds() / 60.0
    except Exception:
        age_minutes = stale_minutes + 1

    is_stale = age_minutes > stale_minutes
    if record.expires_at:
        try:
            exp = datetime.fromisoformat(record.expires_at.replace("Z", "+00:00"))
            if now > exp:
                is_stale = True
        except Exception:
            pass

    warning = None
    if is_stale:
        warning = (
            f"Stale {record.status} rate ({int(age_minutes)} min old). "
            "Refresh from live provider or record a manual rate before finalizing."
        )
    elif record.status == "DEMO":
        warning = "DEMO rate active — simulated value for demonstration only, not a live bullion quote."
    elif record.status == "CACHED":
        warning = "CACHED rate — live provider unavailable; displaying last cached quote."

    record.is_stale = is_stale
    record.stale_warning = warning
    return record


def derive_9k_allowed() -> bool:
    """9K is only enabled if an external verified provider/rule explicitly supports it."""
    settings = get_settings()
    return settings.gold_rate_api_configured
