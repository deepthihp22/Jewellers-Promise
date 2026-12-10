"""Dashboard & Analytics router (/api/v1/dashboard/*)."""

from fastapi import APIRouter, Depends

from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    return repo.get_dashboard_summary(principal.store_id)
