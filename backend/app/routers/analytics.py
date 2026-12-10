"""Deterministic Business Intelligence & Reconciliation Analytics router (/api/v1/analytics/*)."""

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query

from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.services import analytics as analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics & Reconciliation"])


def _paginate_findings(
    result: Dict[str, Any], limit: int, offset: int
) -> Dict[str, Any]:
    all_findings: List[Dict[str, Any]] = result.get("findings", [])
    paged = all_findings[offset : offset + limit]
    return {
        **result,
        "findings": paged,
        "total_findings": len(all_findings),
        "limit": limit,
        "offset": offset,
    }


@router.get("/overview")
def analytics_overview(
    since: Optional[str] = Query(default=None),
    until: Optional[str] = Query(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    return analytics_service.get_business_overview(repo, principal.store_id, since=since, until=until)


@router.get("/reconciliation")
def analytics_reconciliation(
    category: Optional[
        Literal[
            "GOLD_DISCREPANCY",
            "INVENTORY_ANOMALY",
            "KARIGAR_RECONCILIATION",
            "PAYMENT_RECONCILIATION",
            "LEDGER_CONSISTENCY",
        ]
    ] = Query(default=None),
    severity: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = Query(default=None),
    since: Optional[str] = Query(default=None),
    until: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    snapshot = analytics_service.load_store_snapshot(
        repo,
        principal.store_id,
        since=since,
        until=until,
    )
    combined = [
        *analytics_service.analyze_gold_discrepancies(repo, principal.store_id, snapshot=snapshot)["findings"],
        *analytics_service.analyze_inventory_anomalies(repo, principal.store_id, snapshot=snapshot)["findings"],
        *analytics_service.analyze_karigar_reconciliation(repo, principal.store_id, snapshot=snapshot)["findings"],
        *analytics_service.analyze_payment_reconciliation(repo, principal.store_id, snapshot=snapshot)["findings"],
        *analytics_service.analyze_ledger_consistency(repo, principal.store_id, snapshot=snapshot)["findings"],
    ]
    if category:
        combined = [f for f in combined if f["category"] == category]
    if severity:
        combined = [f for f in combined if f["severity"] == severity]
    paged = combined[offset : offset + limit]
    return {
        "store_id": principal.store_id,
        "items": paged,
        "total": len(combined),
        "limit": limit,
        "offset": offset,
    }


@router.get("/gold-discrepancies")
def gold_discrepancies(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    res = analytics_service.analyze_gold_discrepancies(repo, principal.store_id)
    return _paginate_findings(res, limit, offset)


@router.get("/inventory-anomalies")
def inventory_anomalies(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    res = analytics_service.analyze_inventory_anomalies(repo, principal.store_id)
    return _paginate_findings(res, limit, offset)


@router.get("/karigar-reconciliation")
def karigar_reconciliation(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    res = analytics_service.analyze_karigar_reconciliation(repo, principal.store_id)
    return _paginate_findings(res, limit, offset)


@router.get("/payment-reconciliation")
def payment_reconciliation(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    res = analytics_service.analyze_payment_reconciliation(repo, principal.store_id)
    return _paginate_findings(res, limit, offset)


@router.get("/ledger-consistency")
def ledger_consistency(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    res = analytics_service.analyze_ledger_consistency(repo, principal.store_id)
    return _paginate_findings(res, limit, offset)
