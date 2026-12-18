"""Repository abstraction for Jewellers Promise persistence."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BaseRepository(ABC):
    """Abstract repository implemented by SQLite (local) and Supabase/Postgres (cloud)."""

    @abstractmethod
    def initialize(self) -> None:
        """Create schema (if needed) and seed demo data when DEMO_MODE is enabled."""

    def close(self) -> None:
        """Release any held database connections or pools on application shutdown."""
        return None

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
    def create_exchange_bundle_atomic(
        self,
        *,
        transaction: Dict[str, Any],
        item: Dict[str, Any],
        breakdown: Dict[str, Any],
        deductions: List[Dict[str, Any]],
        new_jewellery_item: Optional[Dict[str, Any]] = None,
        new_jewellery_breakdown: Optional[Dict[str, Any]] = None,
        signing_keys: Optional[List[Dict[str, Any]]] = None,
        certificate: Optional[Dict[str, Any]] = None,
        session: Optional[Dict[str, Any]] = None,
        ledger_builder: Optional[Any] = None,
        idempotency_record: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Atomically persist exchange transaction, certificate, QR session, ledger entry, and idempotency key."""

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
        self,
        item: Dict[str, Any],
        initial_history: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Insert inventory item, initial status history row, and optional ledger entry atomically."""

    @abstractmethod
    def update_inventory_status(
        self,
        store_id: str,
        item_id: str,
        new_status: str,
        history_entry: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Update inventory lifecycle status, append status history, and optional ledger entry atomically."""

    # --- Dashboard ---
    @abstractmethod
    def get_dashboard_summary(self, store_id: str) -> Dict[str, Any]:
        """Compute live operational summary metrics from persisted DB records."""

    # --- User PINs (Dual-Party Confirmation) ---
    @abstractmethod
    def get_user_pin(self, store_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch hashed PIN record for a store user."""

    @abstractmethod
    def upsert_user_pin(
        self, store_id: str, user_id: str, pin_salt: str, pin_hash: str
    ) -> None:
        """Create or rotate a user's hashed PIN."""

    @abstractmethod
    def record_pin_attempt(
        self,
        store_id: str,
        user_id: str,
        failed_attempts: int,
        locked_until: Optional[str],
    ) -> None:
        """Update failed PIN attempt counter and lockout timestamp."""

    # --- Karigar Job Cards (Phase 2) ---
    @abstractmethod
    def list_job_cards(
        self,
        store_id: str,
        status: Optional[str] = None,
        karigar_user_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List store-scoped karigar job cards."""

    @abstractmethod
    def get_job_card(self, store_id: str, job_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single job card with events, material events, and confirmations."""

    @abstractmethod
    def create_job_card_atomic(
        self,
        job: Dict[str, Any],
        event: Dict[str, Any],
        reserve_inventory: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically create a job card, initial event, optional inventory reservation, and ledger entry."""

    @abstractmethod
    def record_job_confirmation_atomic(
        self,
        store_id: str,
        job_id: str,
        confirmation: Dict[str, Any],
        event: Dict[str, Any],
        new_status: Optional[str] = None,
        handover_confirmed_at: Optional[str] = None,
        material_event: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically record a party confirmation, event, optional status transition, material issue, and ledger entry."""

    @abstractmethod
    def record_intermediate_handover_atomic(
        self,
        store_id: str,
        job_id: str,
        new_status: str,
        event: Dict[str, Any],
        material_event: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Atomically record an intermediate handover event and optional material event."""

    @abstractmethod
    def record_job_return_atomic(
        self,
        store_id: str,
        job_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        material_events: List[Dict[str, Any]],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically record returned piece, scrap, loss, state update, material events, and ledger entry."""

    @abstractmethod
    def save_job_reconciliation_atomic(
        self,
        store_id: str,
        job_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        audit_report: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically persist reconciliation results, investigation audit report, event, and ledger entry."""

    @abstractmethod
    def settle_or_dispute_job_atomic(
        self,
        store_id: str,
        job_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        return_inventory: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically settle or dispute a job card, optionally return inventory, and record ledger entry."""

    # --- Ledger, Certificates & QR Sessions (Phase 3) ---
    @abstractmethod
    def upsert_signing_key_metadata(self, key_record: Dict[str, Any]) -> None:
        """Persist public signing key metadata."""

    @abstractmethod
    def append_ledger_entry_atomic(self, store_id: str, build_entry_fn: Any) -> Dict[str, Any]:
        """Atomically compute sequence_no + previous_hash and append a ledger entry."""

    @abstractmethod
    def list_ledger_entries(
        self, store_id: str, limit: int = 100, offset: int = 0
    ) -> List[Dict[str, Any]]:
        """List store-scoped ledger entries ordered by sequence_no."""

    @abstractmethod
    def count_ledger_entries(self, store_id: str) -> int:
        """Count total ledger entries for a store."""

    @abstractmethod
    def create_ledger_checkpoint(self, checkpoint: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a signed ledger chain-head checkpoint."""

    @abstractmethod
    def list_ledger_checkpoints(self, store_id: str) -> List[Dict[str, Any]]:
        """List signed ledger checkpoints for a store."""

    @abstractmethod
    def save_certificate_and_session(
        self, certificate: Dict[str, Any], session: Dict[str, Any]
    ) -> None:
        """Atomically persist a signed certificate and its hashed QR session."""

    @abstractmethod
    def get_verification_by_token_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        """Look up QR session + certificate + non-PII transaction summary by hashed token."""

    @abstractmethod
    def revoke_transaction_session(
        self, store_id: str, session_id_or_token_hash: str
    ) -> Optional[Dict[str, Any]]:
        """Revoke a QR verification session scoped to store_id."""

    @abstractmethod
    def touch_transaction_session(self, session_id: str, accessed_at: str) -> None:
        """Update last_accessed_at on a verified QR session."""

    # --- Customers, Orders, Invoices & Payments (Phase 5) ---
    @abstractmethod
    def create_customer(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        """Create a store-scoped customer profile."""

    @abstractmethod
    def list_customers(self, store_id: str, search: Optional[str] = None) -> List[Dict[str, Any]]:
        """List/search store-scoped customers."""

    @abstractmethod
    def get_customer(self, store_id: str, customer_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a customer with linked exchange transactions, orders, and invoices."""

    @abstractmethod
    def update_customer(
        self, store_id: str, customer_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Update customer display_name, phone_masked, or preferred_language."""

    @abstractmethod
    def create_order_atomic(
        self,
        order: Dict[str, Any],
        event: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically create an order, initial event, and ledger entry."""

    @abstractmethod
    def list_orders(
        self,
        store_id: str,
        status: Optional[str] = None,
        customer_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List store-scoped orders."""

    @abstractmethod
    def get_order(self, store_id: str, order_id: str) -> Optional[Dict[str, Any]]:
        """Fetch an order with its event history."""

    @abstractmethod
    def update_order_atomic(
        self,
        store_id: str,
        order_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically update an order, append order_events, and record ledger entry."""

    @abstractmethod
    def create_invoice_atomic(
        self,
        invoice: Dict[str, Any],
        items: List[Dict[str, Any]],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Atomically persist an invoice, its line items, and ledger entry."""

    @abstractmethod
    def list_invoices(
        self,
        store_id: str,
        customer_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List store-scoped invoices."""

    @abstractmethod
    def get_invoice(self, store_id: str, invoice_id: str) -> Optional[Dict[str, Any]]:
        """Fetch an invoice with its line items and payment/refund history."""

    @abstractmethod
    def record_payment_or_refund_atomic(
        self,
        store_id: str,
        invoice_id: str,
        payment: Dict[str, Any],
        invoice_updates: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
        idempotency_record: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Atomically record a payment or refund, update invoice balances/status, and append ledger entry."""

    @abstractmethod
    def get_payment_by_idempotency(
        self, store_id: str, invoice_id: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        """Look up an existing payment/refund by idempotency key."""

    # --- Shopkeeper Accounts & Auth ---
    @abstractmethod
    def create_shop_account_atomic(
        self,
        store: Dict[str, Any],
        profile: Dict[str, Any],
        member: Dict[str, Any],
        account: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Atomically register a new shop, owner profile, membership, and password-hashed shop account."""

    @abstractmethod
    def get_shop_account_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        """Lookup active shop account by shop_code or mobile_number."""

    @abstractmethod
    def set_shop_reset_token(
        self, account_id: str, reset_token_hash: str, expires_at: str
    ) -> None:
        """Store a hashed password reset token with expiry."""

    @abstractmethod
    def reset_shop_password(
        self, reset_token_hash: str, password_salt: str, password_hash: str, now_iso: str
    ) -> Optional[Dict[str, Any]]:
        """Verify non-expired reset token and update password hash atomically."""

    # --- 3D Digital Twin CAD Models & Inspections ---
    @abstractmethod
    def create_cad_model(self, model: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a newly uploaded CAD or As-Made 3D model record."""

    @abstractmethod
    def update_cad_model(
        self, store_id: str, model_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Update CAD model conversion status, GLB path, and extracted geometry metadata."""

    @abstractmethod
    def list_cad_models(
        self, store_id: str, job_id: Optional[str] = None, role_kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List store-scoped CAD / As-Made models."""

    @abstractmethod
    def get_cad_model(self, store_id: str, model_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single store-scoped CAD model record."""

    @abstractmethod
    def create_digital_twin_inspection(self, inspection: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a real CAD-to-As-Made inspection & Three-Lock result."""

    @abstractmethod
    def list_digital_twin_inspections(
        self, store_id: str, job_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List store-scoped Digital Twin inspections."""

    @abstractmethod
    def get_digital_twin_inspection(
        self, store_id: str, inspection_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a single store-scoped Digital Twin inspection."""

    @abstractmethod
    def create_digital_twin_document(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a store-scoped Material Certificate or Assay Report document record."""

    @abstractmethod
    def list_digital_twin_documents(
        self, store_id: str, job_id: Optional[str] = None, document_kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List store-scoped Digital Twin inspection evidence documents."""

    @abstractmethod
    def get_digital_twin_document(
        self, store_id: str, doc_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a single store-scoped Digital Twin evidence document."""

    @abstractmethod
    def delete_digital_twin_document(
        self, store_id: str, doc_id: str
    ) -> bool:
        """Delete a single store-scoped Digital Twin evidence document."""
