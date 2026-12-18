"""PostgreSQL / Supabase repository adapter implementing BaseRepository via psycopg 3."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import json
import queue
import threading
from typing import Any, Callable, Dict, Iterator, List, Optional
from uuid import UUID, uuid4

from app.core.config import get_settings
from app.db.base import BaseRepository

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - only hit if psycopg is uninstalled
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]


def _normalize_value(val: Any) -> Any:
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    return val


def _normalize_row(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    return {k: _normalize_value(v) for k, v in row.items()}


def _normalize_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{k: _normalize_value(v) for k, v in r.items()} for r in rows]


class PostgresConnectionPool:
    """Thread-safe bounded connection pool for psycopg 3 with rollback-before-return."""

    def __init__(
        self,
        factory: Callable[[], Any],
        *,
        max_size: int = 10,
        timeout_seconds: float = 5.0,
    ):
        self._factory = factory
        self._max_size = max(1, max_size)
        self._timeout = timeout_seconds
        self._idle: queue.LifoQueue[Any] = queue.LifoQueue(maxsize=self._max_size)
        self._lock = threading.Lock()
        self._total = 0
        self._closed = False

    def acquire(self) -> Any:
        if self._closed:
            raise RuntimeError("Connection pool is closed.")
        try:
            conn = self._idle.get_nowait()
            if getattr(conn, "closed", False):
                with self._lock:
                    self._total = max(0, self._total - 1)
                return self.acquire()
            return conn
        except queue.Empty:
            pass

        with self._lock:
            if self._total < self._max_size:
                self._total += 1
                create_new = True
            else:
                create_new = False

        if create_new:
            try:
                return self._factory()
            except Exception:
                with self._lock:
                    self._total = max(0, self._total - 1)
                raise

        try:
            conn = self._idle.get(timeout=self._timeout)
            if getattr(conn, "closed", False):
                with self._lock:
                    self._total = max(0, self._total - 1)
                return self.acquire()
            return conn
        except queue.Empty as exc:
            raise TimeoutError(
                f"Timed out after {self._timeout}s waiting for a PostgreSQL connection."
            ) from exc

    def release(self, conn: Any, *, broken: bool = False) -> None:
        if conn is None:
            return
        if broken or self._closed or getattr(conn, "closed", False):
            try:
                conn.close()
            except Exception:
                pass
            with self._lock:
                self._total = max(0, self._total - 1)
            return

        # Always roll back any open/aborted transaction before returning to pool
        try:
            conn.rollback()
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            with self._lock:
                self._total = max(0, self._total - 1)
            return

        try:
            self._idle.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass
            with self._lock:
                self._total = max(0, self._total - 1)

    def close(self) -> None:
        self._closed = True
        while True:
            try:
                conn = self._idle.get_nowait()
                try:
                    conn.close()
                except Exception:
                    pass
            except queue.Empty:
                break
        with self._lock:
            self._total = 0


class SupabaseRepository(BaseRepository):
    """Transactional PostgreSQL / Supabase repository adapter using parameterized SQL."""

    def __init__(
        self,
        dsn: Optional[str] = None,
        *,
        max_pool_size: Optional[int] = None,
        pool_timeout: Optional[float] = None,
    ):
        settings = get_settings()
        self.dsn = (dsn if dsn is not None else settings.database_url).strip()
        self.url = settings.supabase_url.rstrip("/")
        self.service_key = settings.supabase_service_role_key
        self._max_pool_size = max_pool_size or settings.pg_pool_max_size
        self._pool_timeout = pool_timeout or settings.pg_pool_timeout_seconds
        self._pool: Optional[PostgresConnectionPool] = None
        self._pool_lock = threading.Lock()

    def _require_configured(self) -> None:
        if not self.dsn:
            raise RuntimeError(
                "DATABASE_URL is not configured for PostgreSQL/Supabase persistence."
            )
        if psycopg is None:
            raise RuntimeError("psycopg driver is not installed.")

    def _get_pool(self) -> PostgresConnectionPool:
        self._require_configured()
        if self._pool is None:
            with self._pool_lock:
                if self._pool is None:
                    self._pool = PostgresConnectionPool(
                        lambda: psycopg.connect(
                            self.dsn,
                            connect_timeout=max(1, int(self._pool_timeout)),
                            row_factory=dict_row,
                        ),
                        max_size=self._max_pool_size,
                        timeout_seconds=self._pool_timeout,
                    )
        return self._pool

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        pool = self._get_pool()
        conn = pool.acquire()
        broken = False
        try:
            yield conn
        except Exception:
            broken = True
            raise
        finally:
            pool.release(conn, broken=broken)

    def _run_atomic(self, fn):
        with self._connect() as conn:
            with conn.transaction():
                return fn(conn)

    def initialize(self) -> None:
        """Verify PostgreSQL connectivity; schema is managed by supabase_migrations/001-006."""
        self._require_configured()
        with self._connect() as conn:
            conn.execute("SELECT 1").fetchone()

    def close(self) -> None:
        """Drain and close all pooled PostgreSQL connections."""
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    def ping(self) -> bool:
        if not self.dsn or psycopg is None:
            return False
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    # --- Store ---
    def get_store(self, store_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM stores WHERE id = %s", (store_id,)
            ).fetchone()
            return _normalize_row(row)

    # --- Gold Rates ---
    def list_gold_rates(self, store_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT DISTINCT ON (purity_karat) *
                   FROM gold_rates
                   WHERE store_id = %s
                   ORDER BY purity_karat, effective_at DESC""",
                (store_id,),
            ).fetchall()
            order = {"24K": 1, "22K": 2, "18K": 3, "14K": 4}
            norm = _normalize_rows(rows)
            norm.sort(key=lambda r: order.get(r["purity_karat"], 5))
            return norm

    def insert_gold_rate(self, record: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        rec = {
            "id": record.get("id") or str(uuid4()),
            "store_id": record["store_id"],
            "purity_karat": record["purity_karat"],
            "rate_per_gram": str(record["rate_per_gram"]),
            "currency": record.get("currency", "INR"),
            "unit": record.get("unit", "GRAM"),
            "provider": record["provider"],
            "status": record["status"],
            "effective_at": record.get("effective_at", now),
            "expires_at": record.get("expires_at"),
            "override_reason": record.get("override_reason"),
            "created_by": record.get("created_by"),
            "created_at": now,
        }
        with self._connect() as conn:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO gold_rates (
                         id, store_id, purity_karat, rate_per_gram, currency, unit,
                         provider, status, effective_at, expires_at, override_reason, created_by, created_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(purity_karat)s, %(rate_per_gram)s, %(currency)s, %(unit)s,
                         %(provider)s, %(status)s, %(effective_at)s, %(expires_at)s, %(override_reason)s, %(created_by)s, %(created_at)s
                       )""",
                    rec,
                )
        return rec

    # --- Idempotency ---
    def get_idempotency_record(
        self, store_id: str, endpoint: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT * FROM idempotency_keys
                   WHERE store_id = %s AND endpoint = %s AND idempotency_key = %s""",
                (store_id, endpoint, idempotency_key),
            ).fetchone()
            if not row:
                return None
            data = _normalize_row(row)
            assert data is not None
            if isinstance(data["response_body"], str):
                data["response_body"] = json.loads(data["response_body"])
            return data

    def save_idempotency_record(
        self,
        store_id: str,
        endpoint: str,
        idempotency_key: str,
        request_sha256: str,
        response_status: int,
        response_body: Dict[str, Any],
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO idempotency_keys (
                         id, store_id, idempotency_key, endpoint, request_sha256,
                         response_status, response_body, created_at
                       ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                    (
                        str(uuid4()),
                        store_id,
                        idempotency_key,
                        endpoint,
                        request_sha256,
                        response_status,
                        json.dumps(response_body, default=str),
                        now,
                    ),
                )

    # --- Shared In-Transaction Ledger Helpers ---
    @staticmethod
    def _upsert_signing_key_in_conn(conn, key_record: Dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO signing_keys_metadata (key_id, algorithm, public_key_b64, status, created_at, rotated_at)
               VALUES (%(key_id)s, %(algorithm)s, %(public_key_b64)s, %(status)s, %(created_at)s, %(rotated_at)s)
               ON CONFLICT (key_id) DO UPDATE SET
                 public_key_b64 = EXCLUDED.public_key_b64,
                 status = EXCLUDED.status,
                 rotated_at = EXCLUDED.rotated_at""",
            {
                "key_id": key_record["key_id"],
                "algorithm": key_record.get("algorithm", "Ed25519"),
                "public_key_b64": key_record["public_key_b64"],
                "status": key_record.get("status", "ACTIVE"),
                "created_at": key_record["created_at"],
                "rotated_at": key_record.get("rotated_at"),
            },
        )

    @staticmethod
    def _append_ledger_in_conn(conn, store_id: str, build_entry_fn: Any) -> Dict[str, Any]:
        # Advisory transaction lock per store prevents sequence_no race even on empty ledger
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (store_id,))
        last = conn.execute(
            """SELECT sequence_no, record_hash FROM ledger_entries
               WHERE store_id = %s ORDER BY sequence_no DESC LIMIT 1""",
            (store_id,),
        ).fetchone()
        next_seq = (int(last["sequence_no"]) + 1) if last else 1
        prev_hash = str(last["record_hash"]) if last else ("0" * 64)
        entry = build_entry_fn(next_seq, prev_hash)
        conn.execute(
            """INSERT INTO ledger_entries (
                 id, store_id, sequence_no, event_type, entity_type, entity_id,
                 actor_id, actor_role, description, canonical_payload, payload_sha256,
                 previous_hash, record_hash, signature_b64, signing_key_id, created_at
               ) VALUES (
                 %(id)s, %(store_id)s, %(sequence_no)s, %(event_type)s, %(entity_type)s, %(entity_id)s,
                 %(actor_id)s, %(actor_role)s, %(description)s, %(canonical_payload)s, %(payload_sha256)s,
                 %(previous_hash)s, %(record_hash)s, %(signature_b64)s, %(signing_key_id)s, %(created_at)s
               )""",
            entry,
        )
        return entry

    def _apply_ledger_bundle_in_conn(self, conn, store_id: str, ledger_bundle: Any) -> Dict[str, Any]:
        signing_keys, build_entry_fn = ledger_bundle
        for krec in signing_keys:
            self._upsert_signing_key_in_conn(conn, krec)
        return self._append_ledger_in_conn(conn, store_id, build_entry_fn)

    # --- Exchange Transactions ---
    def _insert_exchange_rows_in_conn(
        self,
        conn,
        *,
        transaction: Dict[str, Any],
        item: Dict[str, Any],
        breakdown: Dict[str, Any],
        deductions: List[Dict[str, Any]],
        new_jewellery_item: Optional[Dict[str, Any]] = None,
        new_jewellery_breakdown: Optional[Dict[str, Any]] = None,
    ) -> None:
        tx_param = {**transaction, "is_demo": bool(transaction.get("is_demo", False))}
        conn.execute(
            """INSERT INTO transactions (
                 id, store_id, customer_id, customer_display_name, transaction_code, transaction_type,
                 status, currency, gross_payable_inr, gst_total_inr, exchange_credit_inr,
                 net_settlement_inr, notes, is_demo, created_by, created_at, updated_at
               ) VALUES (
                 %(id)s, %(store_id)s, %(customer_id)s, %(customer_display_name)s, %(transaction_code)s, %(transaction_type)s,
                 %(status)s, %(currency)s, %(gross_payable_inr)s, %(gst_total_inr)s, %(exchange_credit_inr)s,
                 %(net_settlement_inr)s, %(notes)s, %(is_demo)s, %(created_by)s, %(created_at)s, %(updated_at)s
               )""",
            tx_param,
        )
        for ti in [x for x in (item, new_jewellery_item) if x is not None]:
            conn.execute(
                """INSERT INTO transaction_items (
                     id, store_id, transaction_id, inventory_item_id, item_role, description,
                     gross_weight_g, stone_weight_g, non_gold_weight_g, net_weight_g,
                     tested_purity_fraction, hallmark_karat, huid, gold_rate_per_gram,
                     making_charge_type, making_charge_value, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(transaction_id)s, %(inventory_item_id)s, %(item_role)s, %(description)s,
                     %(gross_weight_g)s, %(stone_weight_g)s, %(non_gold_weight_g)s, %(net_weight_g)s,
                     %(tested_purity_fraction)s, %(hallmark_karat)s, %(huid)s, %(gold_rate_per_gram)s,
                     %(making_charge_type)s, %(making_charge_value)s, %(created_at)s
                   )""",
                ti,
            )
        for bd in [x for x in (breakdown, new_jewellery_breakdown) if x is not None]:
            conn.execute(
                """INSERT INTO valuation_breakdowns (
                     id, store_id, transaction_id, breakdown_kind, gross_weight_g, removed_non_gold_g,
                     net_gold_weight_g, tested_purity_fraction, fine_gold_content_g, applicable_rate_per_gram,
                     indicative_gold_value_inr, making_charges_inr, other_charges_inr, deductions_total_inr,
                     taxable_value_inr, cgst_inr, sgst_inr, igst_inr, exchange_credit_inr,
                     final_amount_inr, calculation_metadata, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(transaction_id)s, %(breakdown_kind)s, %(gross_weight_g)s, %(removed_non_gold_g)s,
                     %(net_gold_weight_g)s, %(tested_purity_fraction)s, %(fine_gold_content_g)s, %(applicable_rate_per_gram)s,
                     %(indicative_gold_value_inr)s, %(making_charges_inr)s, %(other_charges_inr)s, %(deductions_total_inr)s,
                     %(taxable_value_inr)s, %(cgst_inr)s, %(sgst_inr)s, %(igst_inr)s, %(exchange_credit_inr)s,
                     %(final_amount_inr)s, %(calculation_metadata)s::jsonb, %(created_at)s
                   )""",
                bd,
            )
        for ded in deductions:
            ded_param = {
                **ded,
                "disclosed_to_customer": bool(ded.get("disclosed_to_customer", True)),
            }
            conn.execute(
                """INSERT INTO deductions (
                     id, store_id, transaction_id, label, deduction_type, amount_inr,
                     percentage_equivalent, disclosed_to_customer, reason, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(transaction_id)s, %(label)s, %(deduction_type)s, %(amount_inr)s,
                     %(percentage_equivalent)s, %(disclosed_to_customer)s, %(reason)s, %(created_at)s
                   )""",
                ded_param,
            )

    def create_exchange_transaction(
        self,
        transaction: Dict[str, Any],
        item: Dict[str, Any],
        breakdown: Dict[str, Any],
        deductions: List[Dict[str, Any]],
        new_jewellery_item: Optional[Dict[str, Any]] = None,
        new_jewellery_breakdown: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._run_atomic(
            lambda conn: self._insert_exchange_rows_in_conn(
                conn,
                transaction=transaction,
                item=item,
                breakdown=breakdown,
                deductions=deductions,
                new_jewellery_item=new_jewellery_item,
                new_jewellery_breakdown=new_jewellery_breakdown,
            )
        )
        return self.get_exchange_transaction(transaction["store_id"], transaction["id"]) or transaction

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
        def _op(conn) -> Optional[Dict[str, Any]]:
            self._insert_exchange_rows_in_conn(
                conn,
                transaction=transaction,
                item=item,
                breakdown=breakdown,
                deductions=deductions,
                new_jewellery_item=new_jewellery_item,
                new_jewellery_breakdown=new_jewellery_breakdown,
            )
            if signing_keys:
                for krec in signing_keys:
                    self._upsert_signing_key_in_conn(conn, krec)
            if certificate:
                conn.execute(
                    """INSERT INTO certificates (
                         id, certificate_code, store_id, transaction_id, version,
                         canonical_payload, payload_sha256, signature_b64, signing_key_id, issued_at
                       ) VALUES (
                         %(id)s, %(certificate_code)s, %(store_id)s, %(transaction_id)s, %(version)s,
                         %(canonical_payload)s::jsonb, %(payload_sha256)s, %(signature_b64)s, %(signing_key_id)s, %(issued_at)s
                       )""",
                    certificate,
                )
            if session:
                conn.execute(
                    """INSERT INTO transaction_sessions (
                         id, store_id, transaction_id, token_hash, status, expires_at,
                         revoked_at, last_accessed_at, created_by, created_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(transaction_id)s, %(token_hash)s, %(status)s, %(expires_at)s,
                         %(revoked_at)s, %(last_accessed_at)s, %(created_by)s, %(created_at)s
                       )""",
                    session,
                )
            ledger_entry = None
            if ledger_builder:
                ledger_entry = self._append_ledger_in_conn(conn, transaction["store_id"], ledger_builder)
            if idempotency_record:
                conn.execute(
                    """INSERT INTO idempotency_keys (
                         id, store_id, idempotency_key, endpoint, request_sha256,
                         response_status, response_body, created_at
                       ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                    (
                        str(uuid4()),
                        idempotency_record["store_id"],
                        idempotency_record["idempotency_key"],
                        idempotency_record["endpoint"],
                        idempotency_record["request_sha256"],
                        idempotency_record["response_status"],
                        json.dumps(idempotency_record["response_body"], default=str),
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
            return ledger_entry

        ledger_entry = self._run_atomic(_op)
        saved_tx = self.get_exchange_transaction(transaction["store_id"], transaction["id"]) or transaction
        return {"transaction": saved_tx, "ledger_entry": ledger_entry}

    def list_exchange_transactions(self, store_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE store_id = %s ORDER BY created_at DESC",
                (store_id,),
            ).fetchall()
            return _normalize_rows(rows)

    def get_exchange_transaction(
        self, store_id: str, transaction_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM transactions WHERE store_id = %s AND (id::text = %s OR transaction_code = %s)",
                (store_id, transaction_id, transaction_id),
            ).fetchone()
            if not row:
                return None
            tx = _normalize_row(row)
            assert tx is not None
            tx["items"] = _normalize_rows(
                conn.execute(
                    "SELECT * FROM transaction_items WHERE transaction_id = %s", (tx["id"],)
                ).fetchall()
            )
            tx["breakdowns"] = _normalize_rows(
                conn.execute(
                    "SELECT * FROM valuation_breakdowns WHERE transaction_id = %s", (tx["id"],)
                ).fetchall()
            )
            tx["deductions"] = _normalize_rows(
                conn.execute(
                    "SELECT * FROM deductions WHERE transaction_id = %s", (tx["id"],)
                ).fetchall()
            )
            return tx

    # --- Inventory ---
    def list_inventory(
        self,
        store_id: str,
        search: Optional[str] = None,
        status: Optional[str] = None,
        karat: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM inventory_items WHERE store_id = %s"
        params: List[Any] = [store_id]
        if status and status != "ALL":
            query += " AND lifecycle_status = %s"
            params.append(status)
        if karat and karat != "ALL":
            query += " AND purity_karat = %s"
            params.append(karat)
        if category and category != "ALL":
            query += " AND category = %s"
            params.append(category)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (sku ILIKE %s OR name ILIKE %s OR COALESCE(huid, '') ILIKE %s OR category ILIKE %s)"
            params.extend([like, like, like, like])
        query += " ORDER BY created_at DESC"

        with self._connect() as conn:
            rows = _normalize_rows(conn.execute(query, params).fetchall())
            for item in rows:
                item["history"] = _normalize_rows(
                    conn.execute(
                        "SELECT * FROM inventory_status_history WHERE inventory_item_id = %s ORDER BY created_at ASC",
                        (item["id"],),
                    ).fetchall()
                )
            return rows

    def get_inventory_item(
        self, store_id: str, item_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inventory_items WHERE store_id = %s AND (id::text = %s OR sku = %s)",
                (store_id, item_id, item_id),
            ).fetchone()
            if not row:
                return None
            item = _normalize_row(row)
            assert item is not None
            item["history"] = _normalize_rows(
                conn.execute(
                    "SELECT * FROM inventory_status_history WHERE inventory_item_id = %s ORDER BY created_at ASC",
                    (item["id"],),
                ).fetchall()
            )
            return item

    def create_inventory_item(
        self,
        item: Dict[str, Any],
        initial_history: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        item_param = {**item, "is_demo": bool(item.get("is_demo", False))}

        def _op(conn) -> None:
            conn.execute(
                """INSERT INTO inventory_items (
                     id, store_id, sku, name, category, metal_type, purity_karat, purity_fineness,
                     gross_weight_g, stone_weight_g, net_weight_g, huid, huid_status, supplier,
                     purchase_cost_inr, photo_url, location, lifecycle_status, is_demo, created_at, updated_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(sku)s, %(name)s, %(category)s, %(metal_type)s, %(purity_karat)s, %(purity_fineness)s,
                     %(gross_weight_g)s, %(stone_weight_g)s, %(net_weight_g)s, %(huid)s, %(huid_status)s, %(supplier)s,
                     %(purchase_cost_inr)s, %(photo_url)s, %(location)s, %(lifecycle_status)s, %(is_demo)s, %(created_at)s, %(updated_at)s
                   )""",
                item_param,
            )
            conn.execute(
                """INSERT INTO inventory_status_history (
                     id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(inventory_item_id)s, %(from_status)s, %(to_status)s, %(note)s, %(changed_by)s, %(created_at)s
                   )""",
                initial_history,
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, item["store_id"], ledger_bundle)

        self._run_atomic(_op)
        return self.get_inventory_item(item["store_id"], item["id"]) or item

    def update_inventory_status(
        self,
        store_id: str,
        item_id: str,
        new_status: str,
        history_entry: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()

        def _op(conn) -> None:
            conn.execute(
                "UPDATE inventory_items SET lifecycle_status = %s, updated_at = %s WHERE store_id = %s AND id = %s",
                (new_status, now, store_id, item_id),
            )
            conn.execute(
                """INSERT INTO inventory_status_history (
                     id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(inventory_item_id)s, %(from_status)s, %(to_status)s, %(note)s, %(changed_by)s, %(created_at)s
                   )""",
                history_entry,
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_inventory_item(store_id, item_id) or {}

    # --- Dashboard ---
    def get_dashboard_summary(self, store_id: str) -> Dict[str, Any]:
        with self._connect() as conn:
            txs = _normalize_rows(
                conn.execute(
                    "SELECT net_settlement_inr, is_demo, transaction_code, transaction_type, created_at FROM transactions WHERE store_id = %s ORDER BY created_at DESC",
                    (store_id,),
                ).fetchall()
            )
            tx_items = conn.execute(
                "SELECT net_weight_g FROM transaction_items WHERE store_id = %s AND item_role = 'OLD_GOLD_IN'",
                (store_id,),
            ).fetchall()
            inv_rows = conn.execute(
                "SELECT lifecycle_status, net_weight_g, is_demo FROM inventory_items WHERE store_id = %s",
                (store_id,),
            ).fetchall()
            job_rows = conn.execute(
                "SELECT status, is_demo FROM karigar_job_cards WHERE store_id = %s",
                (store_id,),
            ).fetchall()

            total_gold_exchanged = sum((Decimal(str(r["net_weight_g"])) for r in tx_items), Decimal("0.0000"))
            total_exchange_val = sum((Decimal(str(r["net_settlement_inr"])) for r in txs), Decimal("0.00"))
            inv_counts: Dict[str, int] = {}
            inv_weight_g = Decimal("0.0000")
            for r in inv_rows:
                st = r["lifecycle_status"]
                inv_counts[st] = inv_counts.get(st, 0) + 1
                inv_weight_g += Decimal(str(r["net_weight_g"]))

            active_jobs = sum(1 for j in job_rows if j["status"] not in ("SETTLED", "DISPUTED"))
            pending_reconciliations = sum(1 for j in job_rows if j["status"] in ("RECONCILIATION", "DISPUTED"))
            demo_present = any(bool(r.get("is_demo")) for r in [*txs, *inv_rows, *job_rows])

            recent_activity = [
                {
                    "type": r["transaction_type"],
                    "code": r["transaction_code"],
                    "amount_inr": r["net_settlement_inr"],
                    "is_demo": bool(r.get("is_demo")),
                    "created_at": r["created_at"],
                }
                for r in txs[:5]
            ]
            return {
                "total_gold_exchanged_g": str(total_gold_exchanged.quantize(Decimal("0.0001"))),
                "total_exchange_value_inr": str(total_exchange_val.quantize(Decimal("0.01"))),
                "transaction_count": len(txs),
                "active_job_cards": active_jobs,
                "pending_reconciliations": pending_reconciliations,
                "inventory_counts": inv_counts,
                "inventory_net_weight_g": str(inv_weight_g.quantize(Decimal("0.0001"))),
                "recent_activity": recent_activity,
                "monthly_trend": [],
                "demo_data_present": demo_present,
            }

    # --- User PINs ---
    def get_user_pin(self, store_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM user_pins WHERE store_id = %s AND user_id = %s",
                (store_id, user_id),
            ).fetchone()
            return _normalize_row(row)

    def upsert_user_pin(
        self,
        store_id: str,
        user_id: str,
        pin_salt: str,
        pin_hash: str,
        email: Optional[str] = None,
        full_name: Optional[str] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            with conn.transaction():
                if get_settings().demo_mode:
                    conn.execute(
                        """INSERT INTO profiles (id, email, full_name, phone, preferred_language, created_at, updated_at)
                           VALUES (%s, %s, %s, NULL, 'en', %s, %s)
                           ON CONFLICT (id) DO NOTHING""",
                        (user_id, email or f"{user_id}@demo.local", full_name or "Demo User", now, now),
                    )
                conn.execute(
                    """INSERT INTO user_pins (
                         id, store_id, user_id, pin_salt, pin_hash, failed_attempts, locked_until, created_at, updated_at
                       ) VALUES (%s, %s, %s, %s, %s, 0, NULL, %s, %s)
                       ON CONFLICT (store_id, user_id) DO UPDATE SET
                         pin_salt = EXCLUDED.pin_salt,
                         pin_hash = EXCLUDED.pin_hash,
                         failed_attempts = 0,
                         locked_until = NULL,
                         updated_at = EXCLUDED.updated_at""",
                    (str(uuid4()), store_id, user_id, pin_salt, pin_hash, now, now),
                )

    def record_pin_attempt(
        self, store_id: str, user_id: str, failed_attempts: int, locked_until: Optional[str]
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            with conn.transaction():
                conn.execute(
                    """UPDATE user_pins
                       SET failed_attempts = %s, locked_until = %s, updated_at = %s
                       WHERE store_id = %s AND user_id = %s""",
                    (failed_attempts, locked_until, now, store_id, user_id),
                )

    # --- Karigar Job Cards ---
    def _hydrate_job_card(self, conn, row: Dict[str, Any]) -> Dict[str, Any]:
        job = _normalize_row(row)
        assert job is not None
        rec_raw = job.get("reconciliation_json")
        if isinstance(rec_raw, str):
            try:
                job["reconciliation"] = json.loads(rec_raw)
            except Exception:
                job["reconciliation"] = None
        else:
            job["reconciliation"] = rec_raw

        events = _normalize_rows(
            conn.execute(
                "SELECT * FROM job_card_events WHERE job_card_id = %s ORDER BY created_at ASC",
                (job["id"],),
            ).fetchall()
        )
        for ev in events:
            pj = ev.get("payload_json")
            ev["payload"] = json.loads(pj) if isinstance(pj, str) else (pj or {})
        job["events"] = events

        # Never select or expose pin_salt or pin_hash
        job["confirmations"] = _normalize_rows(
            conn.execute(
                """SELECT id, store_id, job_card_id, party_role, actor_id, handover_type, handover_ref,
                          terms_hash, failed_attempts, locked_until, confirmed_at, created_at
                   FROM job_confirmations
                   WHERE job_card_id = %s
                   ORDER BY created_at ASC""",
                (job["id"],),
            ).fetchall()
        )
        job["material_events"] = _normalize_rows(
            conn.execute(
                "SELECT * FROM material_events WHERE job_card_id = %s ORDER BY created_at ASC",
                (job["id"],),
            ).fetchall()
        )
        return job

    def list_job_cards(
        self,
        store_id: str,
        status: Optional[str] = None,
        karigar_user_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM karigar_job_cards WHERE store_id = %s"
        params: List[Any] = [store_id]
        if status and status != "ALL":
            query += " AND status = %s"
            params.append(status)
        if karigar_user_id:
            query += " AND karigar_user_id = %s"
            params.append(karigar_user_id)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (job_code ILIKE %s OR karigar_name ILIKE %s OR design_name ILIKE %s)"
            params.extend([like, like, like])
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._hydrate_job_card(conn, r) for r in rows]

    def get_job_card(self, store_id: str, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM karigar_job_cards WHERE store_id = %s AND (id::text = %s OR job_code = %s)",
                (store_id, job_id, job_id),
            ).fetchone()
            if not row:
                return None
            return self._hydrate_job_card(conn, row)

    @staticmethod
    def _insert_job_event(conn, event: Dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO job_card_events (
                 id, store_id, job_card_id, event_type, from_status, to_status,
                 actor_id, actor_role, payload_json, note, created_at
               ) VALUES (
                 %(id)s, %(store_id)s, %(job_card_id)s, %(event_type)s, %(from_status)s, %(to_status)s,
                 %(actor_id)s, %(actor_role)s, %(payload_json)s::jsonb, %(note)s, %(created_at)s
               )""",
            event,
        )

    @staticmethod
    def _insert_material_event(conn, me: Dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO material_events (
                 id, store_id, job_card_id, event_kind, alloy_weight_g, purity_fraction,
                 fine_gold_g, measurement_source, evidence_asset_id, actor_id, note, created_at
               ) VALUES (
                 %(id)s, %(store_id)s, %(job_card_id)s, %(event_kind)s, %(alloy_weight_g)s, %(purity_fraction)s,
                 %(fine_gold_g)s, %(measurement_source)s, %(evidence_asset_id)s, %(actor_id)s, %(note)s, %(created_at)s
               )""",
            me,
        )

    def create_job_card_atomic(
        self,
        job: Dict[str, Any],
        event: Dict[str, Any],
        reserve_inventory: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        job_param = {**job, "is_demo": bool(job.get("is_demo", False))}

        def _op(conn) -> str:
            if reserve_inventory:
                inv_id = reserve_inventory["inventory_item_id"]
                now = reserve_inventory["changed_at"]
                row = conn.execute(
                    "UPDATE inventory_items SET lifecycle_status = 'AT_KARIGAR', updated_at = %s WHERE store_id = %s AND id = %s AND lifecycle_status = 'IN_STOCK' RETURNING id",
                    (now, job["store_id"], inv_id),
                ).fetchone()
                if not row:
                    raise ValueError("Selected inventory item is not IN_STOCK or does not belong to this store.")
                conn.execute(
                    """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                       VALUES (%s, %s, %s, 'IN_STOCK', 'AT_KARIGAR', %s, %s, %s)""",
                    (
                        str(uuid4()),
                        job["store_id"],
                        inv_id,
                        reserve_inventory.get("note") or f"Reserved for {job['job_code']}",
                        reserve_inventory.get("changed_by"),
                        now,
                    ),
                )

            conn.execute(
                """INSERT INTO karigar_job_cards (
                     id, store_id, job_code, karigar_user_id, karigar_name, inventory_item_id, design_name,
                     purity_karat, issued_purity_fraction, quantity, issued_gold_g, issued_fine_gold_g,
                     expected_min_g, expected_max_g, wastage_allowance_g, labour_rate_inr,
                     gold_rate_per_gram_inr, tolerance_g, status, due_date, is_demo, created_at, updated_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(job_code)s, %(karigar_user_id)s, %(karigar_name)s, %(inventory_item_id)s, %(design_name)s,
                     %(purity_karat)s, %(issued_purity_fraction)s, %(quantity)s, %(issued_gold_g)s, %(issued_fine_gold_g)s,
                     %(expected_min_g)s, %(expected_max_g)s, %(wastage_allowance_g)s, %(labour_rate_inr)s,
                     %(gold_rate_per_gram_inr)s, %(tolerance_g)s, %(status)s, %(due_date)s, %(is_demo)s, %(created_at)s, %(updated_at)s
                   )""",
                job_param,
            )
            self._insert_job_event(conn, event)
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, job["store_id"], ledger_bundle)
            return job["id"]

        job_id = self._run_atomic(_op)
        return self.get_job_card(job["store_id"], job_id) or job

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
        def _op(conn) -> None:
            conn.execute(
                """INSERT INTO job_confirmations (
                     id, store_id, job_card_id, party_role, actor_id, handover_type, handover_ref,
                     pin_salt, pin_hash, terms_hash, failed_attempts, locked_until, confirmed_at, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(job_card_id)s, %(party_role)s, %(actor_id)s, %(handover_type)s, %(handover_ref)s,
                     %(pin_salt)s, %(pin_hash)s, %(terms_hash)s, %(failed_attempts)s, %(locked_until)s, %(confirmed_at)s, %(created_at)s
                   )""",
                confirmation,
            )
            now = confirmation["confirmed_at"] or confirmation["created_at"]
            if new_status is not None:
                conn.execute(
                    """UPDATE karigar_job_cards
                       SET status = %s, handover_confirmed_at = COALESCE(%s, handover_confirmed_at), updated_at = %s
                       WHERE store_id = %s AND id = %s""",
                    (new_status, handover_confirmed_at, now, store_id, job_id),
                )
            else:
                conn.execute(
                    "UPDATE karigar_job_cards SET updated_at = %s WHERE store_id = %s AND id = %s",
                    (now, store_id, job_id),
                )
            self._insert_job_event(conn, event)
            if material_event:
                self._insert_material_event(conn, material_event)
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_job_card(store_id, job_id) or {}

    def record_intermediate_handover_atomic(
        self,
        store_id: str,
        job_id: str,
        new_status: str,
        event: Dict[str, Any],
        material_event: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                "UPDATE karigar_job_cards SET status = %s, updated_at = %s WHERE store_id = %s AND id = %s",
                (new_status, event["created_at"], store_id, job_id),
            )
            self._insert_job_event(conn, event)
            if material_event:
                self._insert_material_event(conn, material_event)

        self._run_atomic(_op)
        return self.get_job_card(store_id, job_id) or {}

    def record_job_return_atomic(
        self,
        store_id: str,
        job_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        material_events: List[Dict[str, Any]],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                """UPDATE karigar_job_cards
                   SET returned_piece_g = %(returned_piece_g)s,
                       returned_purity_fraction = %(returned_purity_fraction)s,
                       recovered_scrap_g = %(recovered_scrap_g)s,
                       recovered_scrap_purity_fraction = %(recovered_scrap_purity_fraction)s,
                       documented_process_loss_g = %(documented_process_loss_g)s,
                       status = %(status)s,
                       return_confirmed_at = %(return_confirmed_at)s,
                       updated_at = %(updated_at)s
                   WHERE store_id = %(store_id)s AND id = %(job_id)s""",
                {**updates, "store_id": store_id, "job_id": job_id},
            )
            self._insert_job_event(conn, event)
            for me in material_events:
                self._insert_material_event(conn, me)
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_job_card(store_id, job_id) or {}

    def save_job_reconciliation_atomic(
        self,
        store_id: str,
        job_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        audit_report: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        upd_param = {
            **updates,
            "investigation_flag": bool(updates.get("investigation_flag", False)),
            "store_id": store_id,
            "job_id": job_id,
        }

        def _op(conn) -> None:
            conn.execute(
                """UPDATE karigar_job_cards
                   SET signed_variance_g = %(signed_variance_g)s,
                       reconciliation_json = %(reconciliation_json)s::jsonb,
                       reconciliation_status = %(reconciliation_status)s,
                       investigation_flag = %(investigation_flag)s,
                       gold_rate_per_gram_inr = %(gold_rate_per_gram_inr)s,
                       tolerance_g = %(tolerance_g)s,
                       status = %(status)s,
                       updated_at = %(updated_at)s
                   WHERE store_id = %(store_id)s AND id = %(job_id)s""",
                upd_param,
            )
            self._insert_job_event(conn, event)
            if audit_report:
                conn.execute(
                    """INSERT INTO audit_reports (
                         id, store_id, explainer_id, entity_type, entity_id, input_hash,
                         policy_version, provider, output_json, created_by, created_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(explainer_id)s, %(entity_type)s, %(entity_id)s, %(input_hash)s,
                         %(policy_version)s, %(provider)s, %(output_json)s::jsonb, %(created_by)s, %(created_at)s
                       )""",
                    audit_report,
                )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_job_card(store_id, job_id) or {}

    def settle_or_dispute_job_atomic(
        self,
        store_id: str,
        job_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        return_inventory: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                """UPDATE karigar_job_cards
                   SET status = %(status)s,
                       settlement_note = %(settlement_note)s,
                       settled_at = %(settled_at)s,
                       settled_by = %(settled_by)s,
                       updated_at = %(updated_at)s
                   WHERE store_id = %(store_id)s AND id = %(job_id)s""",
                {**updates, "store_id": store_id, "job_id": job_id},
            )
            self._insert_job_event(conn, event)
            if return_inventory:
                inv_id = return_inventory["inventory_item_id"]
                now = return_inventory["changed_at"]
                row = conn.execute(
                    "UPDATE inventory_items SET lifecycle_status = 'IN_STOCK', updated_at = %s WHERE store_id = %s AND id = %s AND lifecycle_status = 'AT_KARIGAR' RETURNING id",
                    (now, store_id, inv_id),
                ).fetchone()
                if not row:
                    raise ValueError("Reserved inventory item is no longer AT_KARIGAR.")
                conn.execute(
                    """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                       VALUES (%s, %s, %s, 'AT_KARIGAR', 'IN_STOCK', %s, %s, %s)""",
                    (
                        str(uuid4()),
                        store_id,
                        inv_id,
                        return_inventory.get("note") or "Returned from settled Karigar job",
                        return_inventory.get("changed_by"),
                        now,
                    ),
                )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_job_card(store_id, job_id) or {}

    # --- Ledger, Certificates & QR Sessions ---
    def upsert_signing_key_metadata(self, key_record: Dict[str, Any]) -> None:
        with self._connect() as conn:
            with conn.transaction():
                self._upsert_signing_key_in_conn(conn, key_record)

    def append_ledger_entry_atomic(self, store_id: str, build_entry_fn: Any) -> Dict[str, Any]:
        return self._run_atomic(lambda conn: self._append_ledger_in_conn(conn, store_id, build_entry_fn))

    def list_ledger_entries(
        self, store_id: str, limit: int = 100, offset: int = 0
    ) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM ledger_entries
                   WHERE store_id = %s
                   ORDER BY sequence_no ASC
                   LIMIT %s OFFSET %s""",
                (store_id, limit, offset),
            ).fetchall()
            return _normalize_rows(rows)

    def count_ledger_entries(self, store_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM ledger_entries WHERE store_id = %s",
                (store_id,),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def create_ledger_checkpoint(self, checkpoint: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO ledger_checkpoints (id, store_id, sequence_no, record_hash, signature_b64, signing_key_id, created_at)
                       VALUES (%(id)s, %(store_id)s, %(sequence_no)s, %(record_hash)s, %(signature_b64)s, %(signing_key_id)s, %(created_at)s)""",
                    checkpoint,
                )
        return checkpoint

    def list_ledger_checkpoints(self, store_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ledger_checkpoints WHERE store_id = %s ORDER BY sequence_no DESC, created_at DESC",
                (store_id,),
            ).fetchall()
            return _normalize_rows(rows)

    def save_certificate_and_session(
        self, certificate: Dict[str, Any], session: Dict[str, Any]
    ) -> None:
        def _op(conn) -> None:
            conn.execute(
                """INSERT INTO certificates (id, certificate_code, store_id, transaction_id, version, canonical_payload, payload_sha256, signature_b64, signing_key_id, issued_at)
                   VALUES (%(id)s, %(certificate_code)s, %(store_id)s, %(transaction_id)s, %(version)s, %(canonical_payload)s::jsonb, %(payload_sha256)s, %(signature_b64)s, %(signing_key_id)s, %(issued_at)s)""",
                certificate,
            )
            conn.execute(
                """INSERT INTO transaction_sessions (id, store_id, transaction_id, token_hash, status, expires_at, revoked_at, last_accessed_at, created_by, created_at)
                   VALUES (%(id)s, %(store_id)s, %(transaction_id)s, %(token_hash)s, %(status)s, %(expires_at)s, %(revoked_at)s, %(last_accessed_at)s, %(created_by)s, %(created_at)s)""",
                session,
            )

        self._run_atomic(_op)

    def get_verification_by_token_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT
                     ts.id AS session_id,
                     ts.store_id AS store_id,
                     ts.transaction_id AS transaction_id,
                     ts.token_hash AS token_hash,
                     ts.status AS session_status,
                     ts.expires_at AS expires_at,
                     ts.revoked_at AS revoked_at,
                     ts.last_accessed_at AS last_accessed_at,
                     c.id AS certificate_id,
                     c.certificate_code AS certificate_code,
                     c.version AS certificate_version,
                     c.canonical_payload::text AS canonical_payload,
                     c.payload_sha256 AS payload_sha256,
                     c.signature_b64 AS signature_b64,
                     c.signing_key_id AS signing_key_id,
                     c.issued_at AS issued_at,
                     s.name AS store_name,
                     s.city AS store_city,
                     t.transaction_code AS transaction_code,
                     t.transaction_type AS transaction_type,
                     t.status AS transaction_status,
                     t.net_settlement_inr AS net_settlement_inr,
                     t.is_demo AS is_demo
                   FROM transaction_sessions ts
                   JOIN certificates c ON c.transaction_id = ts.transaction_id AND c.store_id = ts.store_id
                   JOIN stores s ON s.id = ts.store_id
                   JOIN transactions t ON t.id = ts.transaction_id
                   WHERE ts.token_hash = %s
                   ORDER BY c.issued_at DESC
                   LIMIT 1""",
                (token_hash,),
            ).fetchone()
            return _normalize_row(row)

    def revoke_transaction_session(
        self, store_id: str, session_id_or_token_hash: str
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            with conn.transaction():
                row = conn.execute(
                    """UPDATE transaction_sessions
                       SET status = 'REVOKED', revoked_at = %s
                       WHERE store_id = %s AND (id::text = %s OR token_hash = %s)
                       RETURNING *""",
                    (now, store_id, session_id_or_token_hash, session_id_or_token_hash),
                ).fetchone()
                return _normalize_row(row)

    def touch_transaction_session(self, session_id: str, accessed_at: str) -> None:
        with self._connect() as conn:
            with conn.transaction():
                conn.execute(
                    "UPDATE transaction_sessions SET last_accessed_at = %s WHERE id = %s",
                    (accessed_at, session_id),
                )

    # --- Customers, Orders, Invoices & Payments ---
    def create_customer(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO customers (id, store_id, display_name, phone_masked, preferred_language, created_at, updated_at)
                       VALUES (%(id)s, %(store_id)s, %(display_name)s, %(phone_masked)s, %(preferred_language)s, %(created_at)s, %(updated_at)s)""",
                    customer,
                )
        return self.get_customer(customer["store_id"], customer["id"]) or customer

    def list_customers(self, store_id: str, search: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM customers WHERE store_id = %s"
        params: List[Any] = [store_id]
        if search:
            like = f"%{search.strip()}%"
            query += " AND (display_name ILIKE %s OR COALESCE(phone_masked, '') ILIKE %s)"
            params.extend([like, like])
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            return _normalize_rows(conn.execute(query, params).fetchall())

    def get_customer(self, store_id: str, customer_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM customers WHERE store_id = %s AND id::text = %s",
                (store_id, customer_id),
            ).fetchone()
            if not row:
                return None
            cust = _normalize_row(row)
            assert cust is not None
            cust["transactions"] = _normalize_rows(
                conn.execute(
                    "SELECT id, transaction_code, transaction_type, status, net_settlement_inr, created_at FROM transactions WHERE store_id = %s AND customer_id = %s ORDER BY created_at DESC",
                    (store_id, customer_id),
                ).fetchall()
            )
            cust["orders"] = _normalize_rows(
                conn.execute(
                    "SELECT id, order_code, title, status, purity_karat, estimated_weight_g, due_date, created_at FROM orders WHERE store_id = %s AND customer_id = %s ORDER BY created_at DESC",
                    (store_id, customer_id),
                ).fetchall()
            )
            cust["invoices"] = _normalize_rows(
                conn.execute(
                    "SELECT id, invoice_number, status, net_payable_inr, paid_amount_inr, outstanding_balance_inr, created_at FROM invoices WHERE store_id = %s AND customer_id = %s ORDER BY created_at DESC",
                    (store_id, customer_id),
                ).fetchall()
            )
            return cust

    def update_customer(
        self, store_id: str, customer_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            with conn.transaction():
                row = conn.execute(
                    """UPDATE customers
                       SET display_name = COALESCE(%(display_name)s, display_name),
                           phone_masked = COALESCE(%(phone_masked)s, phone_masked),
                           preferred_language = COALESCE(%(preferred_language)s, preferred_language),
                           updated_at = %(updated_at)s
                       WHERE store_id = %(store_id)s AND id::text = %(customer_id)s
                       RETURNING id""",
                    {
                        "display_name": updates.get("display_name"),
                        "phone_masked": updates.get("phone_masked"),
                        "preferred_language": updates.get("preferred_language"),
                        "updated_at": now,
                        "store_id": store_id,
                        "customer_id": customer_id,
                    },
                ).fetchone()
                if not row:
                    return None
        return self.get_customer(store_id, customer_id)

    def _hydrate_order(self, conn, row: Dict[str, Any]) -> Dict[str, Any]:
        order = _normalize_row(row)
        assert order is not None
        order["events"] = _normalize_rows(
            conn.execute(
                "SELECT * FROM order_events WHERE order_id = %s ORDER BY created_at ASC",
                (order["id"],),
            ).fetchall()
        )
        return order

    def create_order_atomic(
        self,
        order: Dict[str, Any],
        event: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                """INSERT INTO orders (
                     id, store_id, order_code, customer_id, karigar_job_card_id, inventory_item_id,
                     title, metal_type, purity_karat, estimated_weight_g, wastage_allowance_g,
                     quoted_rate_per_gram_inr, due_date, status, notes, created_by, created_at, updated_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(order_code)s, %(customer_id)s, %(karigar_job_card_id)s, %(inventory_item_id)s,
                     %(title)s, %(metal_type)s, %(purity_karat)s, %(estimated_weight_g)s, %(wastage_allowance_g)s,
                     %(quoted_rate_per_gram_inr)s, %(due_date)s, %(status)s, %(notes)s, %(created_by)s, %(created_at)s, %(updated_at)s
                   )""",
                order,
            )
            conn.execute(
                """INSERT INTO order_events (id, store_id, order_id, event_type, from_status, to_status, actor_id, actor_role, note, created_at)
                   VALUES (%(id)s, %(store_id)s, %(order_id)s, %(event_type)s, %(from_status)s, %(to_status)s, %(actor_id)s, %(actor_role)s, %(note)s, %(created_at)s)""",
                event,
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, order["store_id"], ledger_bundle)

        self._run_atomic(_op)
        return self.get_order(order["store_id"], order["id"]) or order

    def list_orders(
        self,
        store_id: str,
        status: Optional[str] = None,
        customer_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM orders WHERE store_id = %s"
        params: List[Any] = [store_id]
        if status and status != "ALL":
            query += " AND status = %s"
            params.append(status)
        if customer_id:
            query += " AND customer_id = %s"
            params.append(customer_id)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (order_code ILIKE %s OR title ILIKE %s)"
            params.extend([like, like])
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            return [self._hydrate_order(conn, r) for r in conn.execute(query, params).fetchall()]

    def get_order(self, store_id: str, order_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE store_id = %s AND (id::text = %s OR order_code = %s)",
                (store_id, order_id, order_id),
            ).fetchone()
            return self._hydrate_order(conn, row) if row else None

    def update_order_atomic(
        self,
        store_id: str,
        order_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                """UPDATE orders
                   SET status = COALESCE(%(status)s, status),
                       karigar_job_card_id = COALESCE(%(karigar_job_card_id)s, karigar_job_card_id),
                       inventory_item_id = COALESCE(%(inventory_item_id)s, inventory_item_id),
                       due_date = COALESCE(%(due_date)s, due_date),
                       notes = COALESCE(%(notes)s, notes),
                       updated_at = %(updated_at)s
                   WHERE store_id = %(store_id)s AND id = %(order_id)s""",
                {
                    "status": updates.get("status"),
                    "karigar_job_card_id": updates.get("karigar_job_card_id"),
                    "inventory_item_id": updates.get("inventory_item_id"),
                    "due_date": updates.get("due_date"),
                    "notes": updates.get("notes"),
                    "updated_at": updates["updated_at"],
                    "store_id": store_id,
                    "order_id": order_id,
                },
            )
            conn.execute(
                """INSERT INTO order_events (id, store_id, order_id, event_type, from_status, to_status, actor_id, actor_role, note, created_at)
                   VALUES (%(id)s, %(store_id)s, %(order_id)s, %(event_type)s, %(from_status)s, %(to_status)s, %(actor_id)s, %(actor_role)s, %(note)s, %(created_at)s)""",
                event,
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_order(store_id, order_id) or {}

    def _hydrate_invoice(self, conn, row: Dict[str, Any]) -> Dict[str, Any]:
        inv = _normalize_row(row)
        assert inv is not None
        inv["items"] = _normalize_rows(
            conn.execute(
                "SELECT * FROM invoice_items WHERE invoice_id = %s ORDER BY created_at ASC",
                (inv["id"],),
            ).fetchall()
        )
        inv["payments"] = _normalize_rows(
            conn.execute(
                "SELECT * FROM payments WHERE invoice_id = %s ORDER BY created_at ASC",
                (inv["id"],),
            ).fetchall()
        )
        return inv

    def create_invoice_atomic(
        self,
        invoice: Dict[str, Any],
        items: List[Dict[str, Any]],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                """INSERT INTO invoices (
                     id, store_id, invoice_number, customer_id, order_id, supply_scope, billing_mode,
                     subtotal_inr, discount_inr, taxable_value_inr, cgst_inr, sgst_inr, igst_inr,
                     gst_total_inr, gst_policy_version, gross_total_inr, exchange_credit_inr,
                     net_payable_inr, paid_amount_inr, refunded_amount_inr, outstanding_balance_inr,
                     status, notes, created_by, created_at, updated_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(invoice_number)s, %(customer_id)s, %(order_id)s, %(supply_scope)s, %(billing_mode)s,
                     %(subtotal_inr)s, %(discount_inr)s, %(taxable_value_inr)s, %(cgst_inr)s, %(sgst_inr)s, %(igst_inr)s,
                     %(gst_total_inr)s, %(gst_policy_version)s, %(gross_total_inr)s, %(exchange_credit_inr)s,
                     %(net_payable_inr)s, %(paid_amount_inr)s, %(refunded_amount_inr)s, %(outstanding_balance_inr)s,
                     %(status)s, %(notes)s, %(created_by)s, %(created_at)s, %(updated_at)s
                   )""",
                invoice,
            )
            for it in items:
                conn.execute(
                    """INSERT INTO invoice_items (
                         id, store_id, invoice_id, inventory_item_id, description, purity_karat,
                         gold_weight_g, wastage_g, applicable_rate_per_gram_inr, rate_status,
                         making_charge_type, making_charge_value, making_charges_inr, other_charges_inr,
                         stone_value_inr, line_taxable_inr, line_gst_inr, line_total_inr,
                         calculation_metadata, created_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(invoice_id)s, %(inventory_item_id)s, %(description)s, %(purity_karat)s,
                         %(gold_weight_g)s, %(wastage_g)s, %(applicable_rate_per_gram_inr)s, %(rate_status)s,
                         %(making_charge_type)s, %(making_charge_value)s, %(making_charges_inr)s, %(other_charges_inr)s,
                         %(stone_value_inr)s, %(line_taxable_inr)s, %(line_gst_inr)s, %(line_total_inr)s,
                         %(calculation_metadata)s::jsonb, %(created_at)s
                       )""",
                    it,
                )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, invoice["store_id"], ledger_bundle)

        self._run_atomic(_op)
        return self.get_invoice(invoice["store_id"], invoice["id"]) or invoice

    def list_invoices(
        self,
        store_id: str,
        customer_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM invoices WHERE store_id = %s"
        params: List[Any] = [store_id]
        if customer_id:
            query += " AND customer_id = %s"
            params.append(customer_id)
        if status and status != "ALL":
            query += " AND status = %s"
            params.append(status)
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            return [self._hydrate_invoice(conn, r) for r in conn.execute(query, params).fetchall()]

    def get_invoice(self, store_id: str, invoice_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM invoices WHERE store_id = %s AND (id::text = %s OR invoice_number = %s)",
                (store_id, invoice_id, invoice_id),
            ).fetchone()
            return self._hydrate_invoice(conn, row) if row else None

    def get_payment_by_idempotency(
        self, store_id: str, invoice_id: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM payments WHERE store_id = %s AND invoice_id = %s AND idempotency_key = %s",
                (store_id, invoice_id, idempotency_key),
            ).fetchone()
            return _normalize_row(row)

    def record_payment_or_refund_atomic(
        self,
        store_id: str,
        invoice_id: str,
        payment: Dict[str, Any],
        invoice_updates: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
        idempotency_record: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        def _op(conn) -> None:
            conn.execute(
                """INSERT INTO payments (
                     id, store_id, invoice_id, payment_code, entry_kind, payment_method,
                     amount_inr, reference_note, idempotency_key, authorized_by, created_by, created_at
                   ) VALUES (
                     %(id)s, %(store_id)s, %(invoice_id)s, %(payment_code)s, %(entry_kind)s, %(payment_method)s,
                     %(amount_inr)s, %(reference_note)s, %(idempotency_key)s, %(authorized_by)s, %(created_by)s, %(created_at)s
                   )""",
                payment,
            )
            conn.execute(
                """UPDATE invoices
                   SET paid_amount_inr = %(paid_amount_inr)s,
                       refunded_amount_inr = %(refunded_amount_inr)s,
                       outstanding_balance_inr = %(outstanding_balance_inr)s,
                       status = %(status)s,
                       updated_at = %(updated_at)s
                   WHERE store_id = %(store_id)s AND id = %(invoice_id)s""",
                {**invoice_updates, "store_id": store_id, "invoice_id": invoice_id},
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)
            if idempotency_record:
                conn.execute(
                    """INSERT INTO idempotency_keys (
                         id, store_id, idempotency_key, endpoint, request_sha256,
                         response_status, response_body, created_at
                       ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                    (
                        str(uuid4()),
                        idempotency_record["store_id"],
                        idempotency_record["idempotency_key"],
                        idempotency_record["endpoint"],
                        idempotency_record["request_sha256"],
                        idempotency_record["response_status"],
                        json.dumps(idempotency_record["response_body"], default=str),
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )

        self._run_atomic(_op)
        return self.get_invoice(store_id, invoice_id) or {}

    # --- Shopkeeper Accounts & Auth ---
    def create_shop_account_atomic(
        self,
        store: Dict[str, Any],
        profile: Dict[str, Any],
        member: Dict[str, Any],
        account: Dict[str, Any],
    ) -> Dict[str, Any]:
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO stores (id, name, legal_name, gstin, bis_registration_no, city, state, address, phone, is_demo, created_at, updated_at)
                       VALUES (%(id)s, %(name)s, %(legal_name)s, %(gstin)s, %(bis_registration_no)s, %(city)s, %(state)s, %(address)s, %(phone)s, %(is_demo)s, %(created_at)s, %(updated_at)s)""",
                    {**store, "is_demo": bool(store.get("is_demo", False))},
                )
                cur.execute(
                    """INSERT INTO profiles (id, email, full_name, phone, preferred_language, created_at, updated_at)
                       VALUES (%(id)s, %(email)s, %(full_name)s, %(phone)s, %(preferred_language)s, %(created_at)s, %(updated_at)s)""",
                    profile,
                )
                cur.execute(
                    """INSERT INTO store_members (id, store_id, user_id, role, is_active, created_at, updated_at)
                       VALUES (%(id)s, %(store_id)s, %(user_id)s, %(role)s, %(is_active)s, %(created_at)s, %(updated_at)s)""",
                    {**member, "is_active": bool(member.get("is_active", True))},
                )
                cur.execute(
                    """INSERT INTO shop_accounts (id, store_id, user_id, shop_code, mobile_number, password_salt, password_hash, role, reset_token_hash, reset_expires_at, is_active, created_at, updated_at)
                       VALUES (%(id)s, %(store_id)s, %(user_id)s, %(shop_code)s, %(mobile_number)s, %(password_salt)s, %(password_hash)s, %(role)s, %(reset_token_hash)s, %(reset_expires_at)s, %(is_active)s, %(created_at)s, %(updated_at)s)""",
                    account,
                )
        return self.get_shop_account_by_identifier(account["shop_code"]) or account

    def get_shop_account_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        ident = identifier.strip()
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT sa.*, s.name AS store_name, s.city AS store_city, p.full_name, p.email
                       FROM shop_accounts sa
                       JOIN stores s ON s.id = sa.store_id
                       JOIN profiles p ON p.id = sa.user_id
                       WHERE (UPPER(sa.shop_code) = UPPER(%s) OR sa.mobile_number = %s) AND sa.is_active = 1""",
                    (ident, ident),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def set_shop_reset_token(
        self, account_id: str, reset_token_hash: str, expires_at: str
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE shop_accounts SET reset_token_hash = %s, reset_expires_at = %s, updated_at = %s WHERE id = %s",
                    (reset_token_hash, expires_at, now, account_id),
                )

    def reset_shop_password(
        self, reset_token_hash: str, password_salt: str, password_hash: str, now_iso: str
    ) -> Optional[Dict[str, Any]]:
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM shop_accounts WHERE reset_token_hash = %s AND is_active = 1",
                    (reset_token_hash,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                rec = dict(row)
                if not rec.get("reset_expires_at") or rec["reset_expires_at"] < now_iso:
                    return None
                cur.execute(
                    """UPDATE shop_accounts
                       SET password_salt = %s, password_hash = %s, reset_token_hash = NULL, reset_expires_at = NULL, updated_at = %s
                       WHERE id = %s""",
                    (password_salt, password_hash, now_iso, rec["id"]),
                )
                shop_code = rec["shop_code"]
        return self.get_shop_account_by_identifier(shop_code)

    # --- 3D Digital Twin CAD Models & Inspections ---
    def create_cad_model(self, model: Dict[str, Any]) -> Dict[str, Any]:
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO cad_models (
                         id, store_id, job_id, role_kind, original_filename, original_format,
                         original_path, glb_path, file_size_bytes, status, error_message,
                         metadata_json, uploaded_by, created_at, updated_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(job_id)s, %(role_kind)s, %(original_filename)s, %(original_format)s,
                         %(original_path)s, %(glb_path)s, %(file_size_bytes)s, %(status)s, %(error_message)s,
                         %(metadata_json)s, %(uploaded_by)s, %(created_at)s, %(updated_at)s
                       )""",
                    model,
                )
        return self.get_cad_model(model["store_id"], model["id"]) or model

    def update_cad_model(
        self, store_id: str, model_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        allowed = {"glb_path", "status", "error_message", "metadata_json", "job_id", "updated_at"}
        cols = [k for k in updates.keys() if k in allowed]
        if not cols:
            return self.get_cad_model(store_id, model_id)
        set_clause = ", ".join(f"{c} = %({c})s" for c in cols)
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE cad_models SET {set_clause} WHERE store_id = %(store_id)s AND id = %(id)s",
                    {**{c: updates[c] for c in cols}, "store_id": store_id, "id": model_id},
                )
        return self.get_cad_model(store_id, model_id)

    def list_cad_models(
        self, store_id: str, job_id: Optional[str] = None, role_kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM cad_models WHERE store_id = %s"
        params: List[Any] = [store_id]
        if job_id:
            sql += " AND job_id = %s"
            params.append(job_id)
        if role_kind:
            sql += " AND role_kind = %s"
            params.append(role_kind)
        sql += " ORDER BY created_at DESC"
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["metadata"] = json.loads(d["metadata_json"]) if d.get("metadata_json") else None
                    out.append(d)
                return out

    def get_cad_model(self, store_id: str, model_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM cad_models WHERE store_id = %s AND id = %s",
                    (store_id, model_id),
                )
                row = cur.fetchone()
                if not row:
                    return None
                d = dict(row)
                d["metadata"] = json.loads(d["metadata_json"]) if d.get("metadata_json") else None
                return d

    def create_digital_twin_inspection(self, inspection: Dict[str, Any]) -> Dict[str, Any]:
        payload = {"setup_config_json": None, **inspection}
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO digital_twin_inspections (
                         id, store_id, job_id, cad_model_id, as_made_model_id, tolerance_mm,
                         deviation_json, shape_lock_json, volume_lock_json, metal_lock_json,
                         overall_status, heatmap_glb_path, setup_config_json, report_hash, created_by, created_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(job_id)s, %(cad_model_id)s, %(as_made_model_id)s, %(tolerance_mm)s,
                         %(deviation_json)s, %(shape_lock_json)s, %(volume_lock_json)s, %(metal_lock_json)s,
                         %(overall_status)s, %(heatmap_glb_path)s, %(setup_config_json)s, %(report_hash)s, %(created_by)s, %(created_at)s
                       )""",
                    payload,
                )
        return self.get_digital_twin_inspection(inspection["store_id"], inspection["id"]) or inspection

    def list_digital_twin_inspections(
        self, store_id: str, job_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM digital_twin_inspections WHERE store_id = %s"
        params: List[Any] = [store_id]
        if job_id:
            sql += " AND job_id = %s"
            params.append(job_id)
        sql += " ORDER BY created_at DESC"
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["deviation"] = json.loads(d["deviation_json"]) if d.get("deviation_json") else None
                    d["shape_lock"] = json.loads(d["shape_lock_json"])
                    d["volume_lock"] = json.loads(d["volume_lock_json"])
                    d["metal_lock"] = json.loads(d["metal_lock_json"])
                    d["setup_config"] = json.loads(d["setup_config_json"]) if d.get("setup_config_json") else None
                    out.append(d)
                return out

    def get_digital_twin_inspection(
        self, store_id: str, inspection_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM digital_twin_inspections WHERE store_id = %s AND id = %s",
                    (store_id, inspection_id),
                )
                row = cur.fetchone()
                if not row:
                    return None
                d = dict(row)
                d["deviation"] = json.loads(d["deviation_json"]) if d.get("deviation_json") else None
                d["shape_lock"] = json.loads(d["shape_lock_json"])
                d["volume_lock"] = json.loads(d["volume_lock_json"])
                d["metal_lock"] = json.loads(d["metal_lock_json"])
                d["setup_config"] = json.loads(d["setup_config_json"]) if d.get("setup_config_json") else None
                return d

    def create_digital_twin_document(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO digital_twin_documents (
                         id, store_id, job_id, document_kind, original_filename, mime_type,
                         file_size_bytes, storage_bucket, storage_path, local_path, sha256,
                         verification_status, verification_notes, uploaded_by, created_at
                       ) VALUES (
                         %(id)s, %(store_id)s, %(job_id)s, %(document_kind)s, %(original_filename)s, %(mime_type)s,
                         %(file_size_bytes)s, %(storage_bucket)s, %(storage_path)s, %(local_path)s, %(sha256)s,
                         %(verification_status)s, %(verification_notes)s, %(uploaded_by)s, %(created_at)s
                       )""",
                    doc,
                )
        return self.get_digital_twin_document(doc["store_id"], doc["id"]) or doc

    def list_digital_twin_documents(
        self, store_id: str, job_id: Optional[str] = None, document_kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM digital_twin_documents WHERE store_id = %s"
        params: List[Any] = [store_id]
        if job_id:
            sql += " AND job_id = %s"
            params.append(job_id)
        if document_kind:
            sql += " AND document_kind = %s"
            params.append(document_kind)
        sql += " ORDER BY created_at DESC"
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return [dict(r) for r in cur.fetchall()]

    def get_digital_twin_document(
        self, store_id: str, doc_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM digital_twin_documents WHERE store_id = %s AND id = %s",
                    (store_id, doc_id),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def delete_digital_twin_document(
        self, store_id: str, doc_id: str
    ) -> bool:
        with self._tx() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM digital_twin_documents WHERE store_id = %s AND id = %s",
                    (store_id, doc_id),
                )
                return cur.rowcount > 0
