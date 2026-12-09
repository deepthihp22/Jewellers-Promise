"""Supabase / PostgreSQL adapter path implementing BaseRepository.

Full query parity with SQLiteRepository will be completed in Phase 9;
for Phase 1, this adapter validates Supabase configuration and provides the
repository boundary so callers remain backend-agnostic.
"""

from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.db.base import BaseRepository


class SupabaseRepository(BaseRepository):
    """PostgREST / Supabase repository adapter."""

    def __init__(self):
        settings = get_settings()
        self.url = settings.supabase_url.rstrip("/")
        self.service_key = settings.supabase_service_role_key

    def _require_configured(self) -> None:
        if not self.url or not self.service_key:
            raise RuntimeError("Supabase is not configured (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY missing).")

    def initialize(self) -> None:
        self._require_configured()

    def ping(self) -> bool:
        return bool(self.url and self.service_key)

    def get_store(self, store_id: str) -> Optional[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.get_store parity scheduled for Phase 9.")

    def list_gold_rates(self, store_id: str) -> List[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.list_gold_rates parity scheduled for Phase 9.")

    def insert_gold_rate(self, record: Dict[str, Any]) -> Dict[str, Any]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.insert_gold_rate parity scheduled for Phase 9.")

    def get_idempotency_record(
        self, store_id: str, endpoint: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.get_idempotency_record parity scheduled for Phase 9.")

    def save_idempotency_record(
        self,
        store_id: str,
        endpoint: str,
        idempotency_key: str,
        request_sha256: str,
        response_status: int,
        response_body: Dict[str, Any],
    ) -> None:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.save_idempotency_record parity scheduled for Phase 9.")

    def create_exchange_transaction(
        self,
        transaction: Dict[str, Any],
        item: Dict[str, Any],
        breakdown: Dict[str, Any],
        deductions: List[Dict[str, Any]],
        new_jewellery_item: Optional[Dict[str, Any]] = None,
        new_jewellery_breakdown: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.create_exchange_transaction parity scheduled for Phase 9.")

    def list_exchange_transactions(self, store_id: str) -> List[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.list_exchange_transactions parity scheduled for Phase 9.")

    def get_exchange_transaction(
        self, store_id: str, transaction_id: str
    ) -> Optional[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.get_exchange_transaction parity scheduled for Phase 9.")

    def list_inventory(
        self,
        store_id: str,
        search: Optional[str] = None,
        status: Optional[str] = None,
        karat: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.list_inventory parity scheduled for Phase 9.")

    def get_inventory_item(
        self, store_id: str, item_id: str
    ) -> Optional[Dict[str, Any]]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.get_inventory_item parity scheduled for Phase 9.")

    def create_inventory_item(
        self, item: Dict[str, Any], initial_history: Dict[str, Any]
    ) -> Dict[str, Any]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.create_inventory_item parity scheduled for Phase 9.")

    def update_inventory_status(
        self,
        store_id: str,
        item_id: str,
        new_status: str,
        history_entry: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.update_inventory_status parity scheduled for Phase 9.")

    def get_dashboard_summary(self, store_id: str) -> Dict[str, Any]:
        self._require_configured()
        raise NotImplementedError("SupabaseRepository.get_dashboard_summary parity scheduled for Phase 9.")
