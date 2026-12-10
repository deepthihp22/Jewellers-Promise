"""Database repository factory."""

from typing import Optional

from app.core.config import get_settings
from app.db.base import BaseRepository
from app.db.sqlite import SQLiteRepository
from app.db.supabase import SupabaseRepository

_repo_instance: Optional[BaseRepository] = None


def get_repository() -> BaseRepository:
    global _repo_instance
    if _repo_instance is None:
        settings = get_settings()
        if settings.postgres_configured or settings.supabase_configured:
            _repo_instance = SupabaseRepository(dsn=settings.database_url or None)
        else:
            _repo_instance = SQLiteRepository()
            _repo_instance.initialize()
    return _repo_instance


def reset_repository(repo: Optional[BaseRepository] = None) -> None:
    """Test helper to swap or reset the active repository singleton."""
    global _repo_instance
    _repo_instance = repo
