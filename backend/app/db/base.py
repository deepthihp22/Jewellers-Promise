"""Repository abstraction for Jewellers Promise persistence."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BaseRepository(ABC):
    """Abstract repository implemented by SQLite (local) and Supabase/Postgres (cloud)."""

    @abstractmethod
    def initialize(self) -> None:
        """Create schema (if needed) and seed demo data when DEMO_MODE is enabled."""

    # --- Health & Store ---
    @abstractmethod
    def ping(self) -> bool:
        """Check database connectivity."""

    @abstractmethod
    def get_store(self, store_id: str) -> Optional[Dict[str, Any]]:
        """Fetch store metadata by ID."""

    # --- Gold Rates ---
    @abstractmethod
    def list_gold_rates(self, store_id: str) -> List[Dict[str, Any]]:
        """Return latest gold rate per purity for a store."""

    @abstractmethod
    def insert_gold_rate(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a new gold rate record."""

    # --- Idempotency ---
    @abstractmethod
    def get_idempotency_record(
        self, store_id: str, endpoint: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        """Retrieve stored idempotency response if key was already processed."""

    @abstractmethod
    def save_idempotency_record(
        self,
        store_id: str,
        endpoint: str,
        idempotency_key: str,
        request_sha256: str,
        response_status: int,
        response_body: Dict[str, Any],
    ) -> None:
        """Persist idempotency key and response."""

    # --- Exchange Transactions ---
    @abstractmethod
    def create_exchange_transaction(
        self,
        transaction: Dict[str, Any],
        item: Dict[str, Any],
        breakdown: Dict[str, Any],
        deductions: List[Dict[str, Any]],
        new_jewellery_item: Optional[Dict[str, Any]] = None,
        new_jewellery_breakdown: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Persist an exchange transaction with items, breakdowns, and deductions atomically."""

    @abstractmethod
    def list_exchange_transactions(self, store_id: str) -> List[Dict[str, Any]]:
        """List exchange transactions for a store."""

    @abstractmethod
    def get_exchange_transaction(
        self, store_id: str, transaction_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get a single transaction with items, breakdowns, and deductions."""

    # --- Inventory ---
    @abstractmethod
    def list_inventory(
        self,
        store_id: str,
        search: Optional[str] = None,
        status: Optional[str] = None,
        karat: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Search and filter inventory items for a store."""

    @abstractmethod
    def get_inventory_item(
        self, store_id: str, item_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get single inventory item with status history."""

    @abstractmethod
    def create_inventory_item(
        self, item: Dict[str, Any], initial_history: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Insert inventory item and initial status history row."""

    @abstractmethod
    def update_inventory_status(
        self,
        store_id: str,
        item_id: str,
        new_status: str,
        history_entry: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Update inventory lifecycle status and append status history."""

    # --- Dashboard ---
    @abstractmethod
    def get_dashboard_summary(self, store_id: str) -> Dict[str, Any]:
        """Compute live operational summary metrics from persisted DB records."""
