"""Dashboard & Analytics router (/api/v1/dashboard/*)."""

from fastapi import APIRouter, Depends

from app.core.security import AuthPrincipal, get_current_principal
from app.db import get_repository
from app.db.base import BaseRepository

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: BaseRepository = Depends(get_repository),
):
    return repo.get_dashboard_summary(principal.store_id)
