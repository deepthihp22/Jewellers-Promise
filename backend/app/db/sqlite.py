"""SQLite implementation of BaseRepository mirroring Supabase 001 + 002 + 003 schemas."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.core.config import get_settings
from app.db.base import BaseRepository

DEMO_STORE_ID = "11111111-1111-4111-8111-111111111111"
DEMO_OWNER_ID = "22222222-2222-4222-8222-222222222221"
DEMO_KARIGAR_ID = "22222222-2222-4222-8222-222222222222"


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL,
  phone TEXT,
  preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'kn', 'hi', 'ta')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stores (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  legal_name TEXT NOT NULL,
  gstin TEXT,
  bis_registration_no TEXT,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  address TEXT,
  phone TEXT,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS store_members (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('owner', 'manager', 'staff', 'karigar', 'customer', 'auditor')),
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, user_id)
);

CREATE TABLE IF NOT EXISTS customers (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  display_name TEXT NOT NULL,
  phone_masked TEXT,
  preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'kn', 'hi', 'ta')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory_items (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  metal_type TEXT NOT NULL DEFAULT 'GOLD' CHECK (metal_type IN ('GOLD', 'SILVER', 'PLATINUM')),
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  purity_fineness TEXT NOT NULL,
  gross_weight_g TEXT NOT NULL,
  stone_weight_g TEXT NOT NULL DEFAULT '0.0000',
  net_weight_g TEXT NOT NULL,
  huid TEXT,
  huid_status TEXT NOT NULL DEFAULT 'FORMAT_VALID' CHECK (
    huid_status IN ('NOT_PROVIDED', 'FORMAT_VALID', 'EXTERNAL_VERIFICATION_PENDING', 'EXTERNALLY_VERIFIED', 'VERIFICATION_UNAVAILABLE', 'VERIFICATION_FAILED')
  ),
  supplier TEXT,
  purchase_cost_inr TEXT,
  photo_url TEXT,
  location TEXT DEFAULT 'Main Vault',
  lifecycle_status TEXT NOT NULL DEFAULT 'IN_STOCK' CHECK (
    lifecycle_status IN ('IN_STOCK', 'AT_KARIGAR', 'UNDER_REPAIR', 'SOLD', 'MELTED')
  ),
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, sku)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_inventory_store_huid_unique
  ON inventory_items (store_id, huid)
  WHERE huid IS NOT NULL;

CREATE TABLE IF NOT EXISTS inventory_status_history (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  inventory_item_id TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status TEXT NOT NULL,
  note TEXT,
  changed_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_rates (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  rate_per_gram TEXT NOT NULL,
  currency TEXT NOT NULL DEFAULT 'INR',
  unit TEXT NOT NULL DEFAULT 'GRAM',
  provider TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('LIVE', 'CACHED', 'MANUAL', 'DEMO')),
  effective_at TEXT NOT NULL,
  expires_at TEXT,
  override_reason TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  customer_id TEXT REFERENCES customers(id),
  customer_display_name TEXT,
  transaction_code TEXT NOT NULL,
  transaction_type TEXT NOT NULL CHECK (transaction_type IN ('OLD_GOLD_BUY', 'NEW_JEWELLERY_SALE', 'EXCHANGE')),
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'LIVE_REVIEW', 'AUDITED', 'FINALIZED', 'CANCELLED')),
  currency TEXT NOT NULL DEFAULT 'INR',
  gross_payable_inr TEXT NOT NULL DEFAULT '0.00',
  gst_total_inr TEXT NOT NULL DEFAULT '0.00',
  exchange_credit_inr TEXT NOT NULL DEFAULT '0.00',
  net_settlement_inr TEXT NOT NULL DEFAULT '0.00',
  notes TEXT,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, transaction_code)
);

CREATE TABLE IF NOT EXISTS transaction_items (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  inventory_item_id TEXT REFERENCES inventory_items(id),
  item_role TEXT NOT NULL CHECK (item_role IN ('OLD_GOLD_IN', 'NEW_JEWELLERY_OUT')),
  description TEXT NOT NULL,
  gross_weight_g TEXT NOT NULL,
  stone_weight_g TEXT NOT NULL DEFAULT '0.0000',
  non_gold_weight_g TEXT NOT NULL DEFAULT '0.0000',
  net_weight_g TEXT NOT NULL,
  tested_purity_fraction TEXT,
  hallmark_karat TEXT,
  huid TEXT,
  gold_rate_per_gram TEXT NOT NULL,
  making_charge_type TEXT CHECK (making_charge_type IN ('PER_GRAM', 'PERCENTAGE', 'FLAT', 'NONE')),
  making_charge_value TEXT DEFAULT '0.00',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS valuation_breakdowns (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  breakdown_kind TEXT NOT NULL CHECK (breakdown_kind IN ('OLD_GOLD_VALUATION', 'NEW_JEWELLERY_BILLING')),
  gross_weight_g TEXT,
  removed_non_gold_g TEXT,
  net_gold_weight_g TEXT,
  tested_purity_fraction TEXT,
  fine_gold_content_g TEXT,
  applicable_rate_per_gram TEXT NOT NULL,
  indicative_gold_value_inr TEXT NOT NULL,
  making_charges_inr TEXT NOT NULL DEFAULT '0.00',
  other_charges_inr TEXT NOT NULL DEFAULT '0.00',
  deductions_total_inr TEXT NOT NULL DEFAULT '0.00',
  taxable_value_inr TEXT NOT NULL DEFAULT '0.00',
  cgst_inr TEXT NOT NULL DEFAULT '0.00',
  sgst_inr TEXT NOT NULL DEFAULT '0.00',
  igst_inr TEXT NOT NULL DEFAULT '0.00',
  exchange_credit_inr TEXT NOT NULL DEFAULT '0.00',
  final_amount_inr TEXT NOT NULL,
  calculation_metadata TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deductions (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  deduction_type TEXT NOT NULL CHECK (deduction_type IN ('MELTING', 'TANKA_SOLDER', 'IMPURITY', 'HANDLING', 'OTHER')),
  amount_inr TEXT NOT NULL,
  percentage_equivalent TEXT,
  disclosed_to_customer INTEGER NOT NULL DEFAULT 1,
  reason TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS karigar_job_cards (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_code TEXT NOT NULL,
  karigar_user_id TEXT,
  karigar_name TEXT NOT NULL,
  design_name TEXT NOT NULL,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
  issued_gold_g TEXT NOT NULL,
  expected_min_g TEXT NOT NULL,
  expected_max_g TEXT NOT NULL,
  wastage_allowance_g TEXT NOT NULL DEFAULT '0.0000',
  labour_rate_inr TEXT NOT NULL DEFAULT '0.00',
  returned_piece_g TEXT,
  recovered_scrap_g TEXT,
  documented_process_loss_g TEXT,
  signed_variance_g TEXT,
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
    status IN ('DRAFT', 'AWAITING_CONFIRMATION', 'ISSUED', 'IN_PROGRESS', 'RETURNED', 'RECONCILIATION', 'SETTLED', 'DISPUTED')
  ),
  due_date TEXT,
  handover_confirmed_at TEXT,
  return_confirmed_at TEXT,
  settlement_note TEXT,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, job_code)
);

CREATE TABLE IF NOT EXISTS job_card_events (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id TEXT NOT NULL REFERENCES karigar_job_cards(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  from_status TEXT,
  to_status TEXT NOT NULL,
  actor_id TEXT,
  actor_role TEXT,
  payload_json TEXT NOT NULL DEFAULT '{}',
  note TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_entries (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  sequence_no INTEGER NOT NULL,
  event_type TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  actor_id TEXT,
  actor_role TEXT,
  description TEXT NOT NULL,
  canonical_payload TEXT NOT NULL,
  payload_sha256 TEXT NOT NULL,
  previous_hash TEXT NOT NULL,
  record_hash TEXT NOT NULL,
  signature_b64 TEXT NOT NULL,
  signing_key_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (store_id, sequence_no)
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  idempotency_key TEXT NOT NULL,
  endpoint TEXT NOT NULL,
  request_sha256 TEXT NOT NULL,
  response_status INTEGER NOT NULL,
  response_body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (store_id, endpoint, idempotency_key)
);

CREATE TABLE IF NOT EXISTS job_confirmations (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id TEXT NOT NULL REFERENCES karigar_job_cards(id) ON DELETE CASCADE,
  party_role TEXT NOT NULL CHECK (party_role IN ('jeweller', 'karigar')),
  actor_id TEXT,
  pin_salt TEXT NOT NULL,
  pin_hash TEXT NOT NULL,
  terms_hash TEXT NOT NULL,
  failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  confirmed_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS material_events (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id TEXT NOT NULL REFERENCES karigar_job_cards(id) ON DELETE CASCADE,
  event_kind TEXT NOT NULL CHECK (event_kind IN ('ISSUE', 'RETURN', 'SCRAP', 'LOSS')),
  alloy_weight_g TEXT NOT NULL,
  purity_fraction TEXT NOT NULL,
  fine_gold_g TEXT NOT NULL,
  measurement_source TEXT NOT NULL DEFAULT 'MANUAL' CHECK (
    measurement_source IN ('MANUAL', 'CAMERA_READ', 'MEASURED', 'IMPORTED', 'SIMULATED')
  ),
  evidence_asset_id TEXT,
  actor_id TEXT,
  note TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tolerance_profiles (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  craft_type TEXT NOT NULL,
  shape_tolerance_mm TEXT NOT NULL DEFAULT '0.2500',
  volume_tolerance_pct TEXT NOT NULL DEFAULT '5.000',
  fine_gold_tolerance_g TEXT NOT NULL DEFAULT '0.0500',
  measurement_uncertainty_g TEXT NOT NULL DEFAULT '0.0500',
  is_default INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS design_assets (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  file_name TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  file_size_bytes INTEGER NOT NULL,
  sha256_hash TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  uploaded_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inspection_runs (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  tolerance_profile_id TEXT REFERENCES tolerance_profiles(id) ON DELETE SET NULL,
  algorithm_version TEXT NOT NULL,
  source_kind TEXT NOT NULL CHECK (source_kind IN ('SIMULATED', 'MEASURED')),
  input_hashes TEXT NOT NULL DEFAULT '{}',
  result_payload TEXT NOT NULL DEFAULT '{}',
  overall_status TEXT NOT NULL CHECK (overall_status IN ('PASS', 'WARNING', 'FAIL')),
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_assets (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  capture_type TEXT NOT NULL,
  measurement_source TEXT NOT NULL DEFAULT 'CAMERA_READ' CHECK (
    measurement_source IN ('MANUAL', 'CAMERA_READ', 'MEASURED', 'IMPORTED', 'SIMULATED')
  ),
  storage_path TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  sha256_hash TEXT NOT NULL,
  extracted_fields TEXT,
  confirmed INTEGER NOT NULL DEFAULT 0,
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_reports (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  explainer_id TEXT NOT NULL,
  entity_type TEXT,
  entity_id TEXT,
  input_hash TEXT NOT NULL,
  policy_version TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT 'DETERMINISTIC_EXPLAINER',
  output_json TEXT NOT NULL,
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_checkpoints (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  sequence_no INTEGER NOT NULL,
  record_hash TEXT NOT NULL,
  signature_b64 TEXT NOT NULL,
  signing_key_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


class SQLiteRepository(BaseRepository):
    """Thread-safe per-call SQLite repository for local development & tests."""

    def __init__(self, db_path: Optional[Path] = None):
        settings = get_settings()
        self.db_path = db_path or (settings.data_dir / "jewellers_promise.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            settings = get_settings()
            if settings.demo_mode:
                self._seed_demo_data(conn)

    def _seed_demo_data(self, conn: sqlite3.Connection) -> None:
        existing = conn.execute(
            "SELECT id FROM stores WHERE id = ?", (DEMO_STORE_ID,)
        ).fetchone()
        if existing:
            return

        now = datetime.now(timezone.utc).isoformat()
        expires = (datetime.now(timezone.utc) + timedelta(minutes=60)).isoformat()

        conn.execute(
            """INSERT INTO profiles (id, email, full_name, phone, preferred_language, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (DEMO_OWNER_ID, "meena@jewellerspromise.demo", "Meena Jewellers (Demo)", None, "en", now, now),
        )
        conn.execute(
            """INSERT INTO profiles (id, email, full_name, phone, preferred_language, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (DEMO_KARIGAR_ID, "murugan@jewellerspromise.demo", "Murugan S. (Demo)", None, "kn", now, now),
        )
        conn.execute(
            """INSERT INTO stores (id, name, legal_name, gstin, bis_registration_no, city, state, address, phone, is_demo, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (
                DEMO_STORE_ID,
                "Meena Heritage Jewellers (Demo)",
                "Meena Heritage Jewellers Pvt Ltd",
                "29ABCDE1234F1Z5",
                "BIS-DEMO-BLR-01",
                "Bengaluru",
                "Karnataka",
                "Jayanagar 4th Block, Bengaluru",
                None,
                now,
                now,
            ),
        )
        conn.execute(
            """INSERT INTO store_members (id, store_id, user_id, role, is_active, created_at, updated_at)
               VALUES (?, ?, ?, 'owner', 1, ?, ?)""",
            (str(uuid4()), DEMO_STORE_ID, DEMO_OWNER_ID, now, now),
        )
        conn.execute(
            """INSERT INTO store_members (id, store_id, user_id, role, is_active, created_at, updated_at)
               VALUES (?, ?, ?, 'karigar', 1, ?, ?)""",
            (str(uuid4()), DEMO_STORE_ID, DEMO_KARIGAR_ID, now, now),
        )

        # Seed demo gold rates
        demo_rates = [
            ("24K", "8650.00"),
            ("22K", "7931.00"),
            ("18K", "6494.00"),
            ("14K", "5065.00"),
        ]
        for karat, rate in demo_rates:
            conn.execute(
                """INSERT INTO gold_rates (id, store_id, purity_karat, rate_per_gram, currency, unit, provider, status, effective_at, expires_at, override_reason, created_by, created_at)
                   VALUES (?, ?, ?, ?, 'INR', 'GRAM', 'JewelersPromise-DemoFeed (SIMULATED)', 'DEMO', ?, ?, ?, ?, ?)""",
                (
                    str(uuid4()),
                    DEMO_STORE_ID,
                    karat,
                    rate,
                    now,
                    expires,
                    "Simulated demonstration benchmark rate — not a live market quote.",
                    DEMO_OWNER_ID,
                    now,
                ),
            )

        # Seed demo inventory
        demo_inv = [
            ("inv-demo-1", "SKU-22K-0045", "Temple Lakshmi Necklace", "Necklace", "22K", "0.9160", "34.2000", "1.7500", "32.4500", "8A9120", "FORMAT_VALID", "Main Vault · Tray A2", "IN_STOCK"),
            ("inv-demo-2", "SKU-22K-0071", "Antique Nakshi Bangles (Pair)", "Bangles", "22K", "0.9160", "18.2000", "0.0000", "18.2000", "8A9171", "FORMAT_VALID", "With Karigar · Ravi K.", "AT_KARIGAR"),
            ("inv-demo-3", "SKU-18K-0110", "Daily Wear Box Chain", "Chain", "18K", "0.7500", "12.8400", "0.0000", "12.8400", "8A9210", "FORMAT_VALID", "Showroom Counter 1", "IN_STOCK"),
            ("inv-demo-4", "SKU-22K-0144", "Lakshmi Coin Pendant", "Pendant", "22K", "0.9160", "8.6500", "0.0000", "8.6500", "8A9244", "FORMAT_VALID", "Sold · Invoice INV-1092", "SOLD"),
        ]
        for iid, sku, name, cat, karat, fin, gross, stone, net, huid, hstat, loc, lstat in demo_inv:
            conn.execute(
                """INSERT INTO inventory_items (id, store_id, sku, name, category, metal_type, purity_karat, purity_fineness, gross_weight_g, stone_weight_g, net_weight_g, huid, huid_status, supplier, purchase_cost_inr, location, lifecycle_status, is_demo, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'GOLD', ?, ?, ?, ?, ?, ?, ?, 'Demo Guild', NULL, ?, ?, 1, ?, ?)""",
                (iid, DEMO_STORE_ID, sku, name, cat, karat, fin, gross, stone, net, huid, hstat, loc, lstat, now, now),
            )
            conn.execute(
                """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                   VALUES (?, ?, ?, NULL, ?, 'Demo seed inventory', ?, ?)""",
                (str(uuid4()), DEMO_STORE_ID, iid, lstat, DEMO_OWNER_ID, now),
            )

        # Seed demo exchange transaction
        txn_id = "txn-demo-8841"
        conn.execute(
            """INSERT INTO transactions (id, store_id, customer_display_name, transaction_code, transaction_type, status, currency, gross_payable_inr, gst_total_inr, exchange_credit_inr, net_settlement_inr, notes, is_demo, created_by, created_at, updated_at)
               VALUES (?, ?, 'Anita R. (Demo)', 'TXN-DEMO-8841', 'OLD_GOLD_BUY', 'FINALIZED', 'INR', '71906.00', '0.00', '70467.88', '70467.88', 'Demo seed old-gold exchange', 1, ?, ?, ?)""",
            (txn_id, DEMO_STORE_ID, DEMO_OWNER_ID, now, now),
        )
        conn.execute(
            """INSERT INTO transaction_items (id, store_id, transaction_id, item_role, description, gross_weight_g, stone_weight_g, non_gold_weight_g, net_weight_g, tested_purity_fraction, hallmark_karat, gold_rate_per_gram, created_at)
               VALUES (?, ?, ?, 'OLD_GOLD_IN', 'Old 22K Rope Chain (Demo)', '10.4000', '0.4000', '0.0000', '10.0000', '0.9160', '22K', '7850.00', ?)""",
            (str(uuid4()), DEMO_STORE_ID, txn_id, now),
        )
        conn.execute(
            """INSERT INTO valuation_breakdowns (id, store_id, transaction_id, breakdown_kind, gross_weight_g, removed_non_gold_g, net_gold_weight_g, tested_purity_fraction, fine_gold_content_g, applicable_rate_per_gram, indicative_gold_value_inr, deductions_total_inr, final_amount_inr, calculation_metadata, created_at)
               VALUES (?, ?, ?, 'OLD_GOLD_VALUATION', '10.4000', '0.4000', '10.0000', '0.9160', '9.1600', '7850.00', '71906.00', '1438.12', '70467.88', ?, ?)""",
            (str(uuid4()), DEMO_STORE_ID, txn_id, json.dumps({"is_demo": True}), now),
        )
        conn.execute(
            """INSERT INTO deductions (id, store_id, transaction_id, label, deduction_type, amount_inr, percentage_equivalent, disclosed_to_customer, reason, created_at)
               VALUES (?, ?, ?, 'Melting & assay allowance', 'MELTING', '1438.12', '2.000', 1, 'Standard crucible melting allowance disclosed prior to melt', ?)""",
            (str(uuid4()), DEMO_STORE_ID, txn_id, now),
        )

    def ping(self) -> bool:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    def get_store(self, store_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM stores WHERE id = ?", (store_id,)).fetchone()
            return dict(row) if row else None

    def list_gold_rates(self, store_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT g1.* FROM gold_rates g1
                   INNER JOIN (
                     SELECT purity_karat, MAX(effective_at) AS max_eff
                     FROM gold_rates WHERE store_id = ?
                     GROUP BY purity_karat
                   ) g2 ON g1.purity_karat = g2.purity_karat AND g1.effective_at = g2.max_eff
                   WHERE g1.store_id = ?
                   ORDER BY CASE g1.purity_karat WHEN '24K' THEN 1 WHEN '22K' THEN 2 WHEN '18K' THEN 3 WHEN '14K' THEN 4 ELSE 5 END""",
                (store_id, store_id),
            ).fetchall()
            return [dict(r) for r in rows]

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
            conn.execute(
                """INSERT INTO gold_rates (id, store_id, purity_karat, rate_per_gram, currency, unit, provider, status, effective_at, expires_at, override_reason, created_by, created_at)
                   VALUES (:id, :store_id, :purity_karat, :rate_per_gram, :currency, :unit, :provider, :status, :effective_at, :expires_at, :override_reason, :created_by, :created_at)""",
                rec,
            )
        return rec

    def get_idempotency_record(
        self, store_id: str, endpoint: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT * FROM idempotency_keys
                   WHERE store_id = ? AND endpoint = ? AND idempotency_key = ?""",
                (store_id, endpoint, idempotency_key),
            ).fetchone()
            if not row:
                return None
            data = dict(row)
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
            conn.execute(
                """INSERT INTO idempotency_keys (id, store_id, idempotency_key, endpoint, request_sha256, response_status, response_body, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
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

    def create_exchange_transaction(
        self,
        transaction: Dict[str, Any],
        item: Dict[str, Any],
        breakdown: Dict[str, Any],
        deductions: List[Dict[str, Any]],
        new_jewellery_item: Optional[Dict[str, Any]] = None,
        new_jewellery_breakdown: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO transactions (id, store_id, customer_id, customer_display_name, transaction_code, transaction_type, status, currency, gross_payable_inr, gst_total_inr, exchange_credit_inr, net_settlement_inr, notes, is_demo, created_by, created_at, updated_at)
                   VALUES (:id, :store_id, :customer_id, :customer_display_name, :transaction_code, :transaction_type, :status, :currency, :gross_payable_inr, :gst_total_inr, :exchange_credit_inr, :net_settlement_inr, :notes, :is_demo, :created_by, :created_at, :updated_at)""",
                transaction,
            )
            for ti in [x for x in (item, new_jewellery_item) if x is not None]:
                conn.execute(
                    """INSERT INTO transaction_items (id, store_id, transaction_id, inventory_item_id, item_role, description, gross_weight_g, stone_weight_g, non_gold_weight_g, net_weight_g, tested_purity_fraction, hallmark_karat, huid, gold_rate_per_gram, making_charge_type, making_charge_value, created_at)
                       VALUES (:id, :store_id, :transaction_id, :inventory_item_id, :item_role, :description, :gross_weight_g, :stone_weight_g, :non_gold_weight_g, :net_weight_g, :tested_purity_fraction, :hallmark_karat, :huid, :gold_rate_per_gram, :making_charge_type, :making_charge_value, :created_at)""",
                    ti,
                )
            for bd in [x for x in (breakdown, new_jewellery_breakdown) if x is not None]:
                conn.execute(
                    """INSERT INTO valuation_breakdowns (id, store_id, transaction_id, breakdown_kind, gross_weight_g, removed_non_gold_g, net_gold_weight_g, tested_purity_fraction, fine_gold_content_g, applicable_rate_per_gram, indicative_gold_value_inr, making_charges_inr, other_charges_inr, deductions_total_inr, taxable_value_inr, cgst_inr, sgst_inr, igst_inr, exchange_credit_inr, final_amount_inr, calculation_metadata, created_at)
                       VALUES (:id, :store_id, :transaction_id, :breakdown_kind, :gross_weight_g, :removed_non_gold_g, :net_gold_weight_g, :tested_purity_fraction, :fine_gold_content_g, :applicable_rate_per_gram, :indicative_gold_value_inr, :making_charges_inr, :other_charges_inr, :deductions_total_inr, :taxable_value_inr, :cgst_inr, :sgst_inr, :igst_inr, :exchange_credit_inr, :final_amount_inr, :calculation_metadata, :created_at)""",
                    bd,
                )
            for ded in deductions:
                conn.execute(
                    """INSERT INTO deductions (id, store_id, transaction_id, label, deduction_type, amount_inr, percentage_equivalent, disclosed_to_customer, reason, created_at)
                       VALUES (:id, :store_id, :transaction_id, :label, :deduction_type, :amount_inr, :percentage_equivalent, :disclosed_to_customer, :reason, :created_at)""",
                    ded,
                )
        return self.get_exchange_transaction(transaction["store_id"], transaction["id"]) or transaction

    def list_exchange_transactions(self, store_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE store_id = ? ORDER BY created_at DESC",
                (store_id,),
            ).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                d["is_demo"] = bool(d.get("is_demo", 0))
                results.append(d)
            return results

    def get_exchange_transaction(
        self, store_id: str, transaction_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM transactions WHERE store_id = ? AND (id = ? OR transaction_code = ?)",
                (store_id, transaction_id, transaction_id),
            ).fetchone()
            if not row:
                return None
            tx = dict(row)
            tx["is_demo"] = bool(tx.get("is_demo", 0))
            tx["items"] = [
                dict(x)
                for x in conn.execute(
                    "SELECT * FROM transaction_items WHERE transaction_id = ?", (tx["id"],)
                ).fetchall()
            ]
            breakdowns = []
            for b in conn.execute(
                "SELECT * FROM valuation_breakdowns WHERE transaction_id = ?", (tx["id"],)
            ).fetchall():
                bd = dict(b)
                bd["calculation_metadata"] = json.loads(bd.get("calculation_metadata") or "{}")
                breakdowns.append(bd)
            tx["breakdowns"] = breakdowns
            tx["deductions"] = [
                dict(d)
                for d in conn.execute(
                    "SELECT * FROM deductions WHERE transaction_id = ?", (tx["id"],)
                ).fetchall()
            ]
            return tx

    def list_inventory(
        self,
        store_id: str,
        search: Optional[str] = None,
        status: Optional[str] = None,
        karat: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM inventory_items WHERE store_id = ?"
        params: List[Any] = [store_id]
        if status and status != "ALL":
            query += " AND lifecycle_status = ?"
            params.append(status)
        if karat and karat != "ALL":
            query += " AND purity_karat = ?"
            params.append(karat)
        if category and category != "ALL":
            query += " AND category = ?"
            params.append(category)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (sku LIKE ? OR name LIKE ? OR IFNULL(huid, '') LIKE ? OR category LIKE ?)"
            params.extend([like, like, like, like])
        query += " ORDER BY created_at DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            items: List[Dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["is_demo"] = bool(item.get("is_demo", 0))
                hist = conn.execute(
                    "SELECT * FROM inventory_status_history WHERE inventory_item_id = ? ORDER BY created_at ASC",
                    (item["id"],),
                ).fetchall()
                item["history"] = [dict(h) for h in hist]
                items.append(item)
            return items

    def get_inventory_item(
        self, store_id: str, item_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inventory_items WHERE store_id = ? AND (id = ? OR sku = ?)",
                (store_id, item_id, item_id),
            ).fetchone()
            if not row:
                return None
            item = dict(row)
            item["is_demo"] = bool(item.get("is_demo", 0))
            hist = conn.execute(
                "SELECT * FROM inventory_status_history WHERE inventory_item_id = ? ORDER BY created_at ASC",
                (item["id"],),
            ).fetchall()
            item["history"] = [dict(h) for h in hist]
            return item

    def create_inventory_item(
        self, item: Dict[str, Any], initial_history: Dict[str, Any]
    ) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO inventory_items (id, store_id, sku, name, category, metal_type, purity_karat, purity_fineness, gross_weight_g, stone_weight_g, net_weight_g, huid, huid_status, supplier, purchase_cost_inr, photo_url, location, lifecycle_status, is_demo, created_at, updated_at)
                   VALUES (:id, :store_id, :sku, :name, :category, :metal_type, :purity_karat, :purity_fineness, :gross_weight_g, :stone_weight_g, :net_weight_g, :huid, :huid_status, :supplier, :purchase_cost_inr, :photo_url, :location, :lifecycle_status, :is_demo, :created_at, :updated_at)""",
                item,
            )
            conn.execute(
                """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                   VALUES (:id, :store_id, :inventory_item_id, :from_status, :to_status, :note, :changed_by, :created_at)""",
                initial_history,
            )
        return self.get_inventory_item(item["store_id"], item["id"]) or item

    def update_inventory_status(
        self,
        store_id: str,
        item_id: str,
        new_status: str,
        history_entry: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE inventory_items SET lifecycle_status = ?, updated_at = ? WHERE store_id = ? AND id = ?",
                (new_status, now, store_id, item_id),
            )
            conn.execute(
                """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                   VALUES (:id, :store_id, :inventory_item_id, :from_status, :to_status, :note, :changed_by, :created_at)""",
                history_entry,
            )
        return self.get_inventory_item(store_id, item_id) or {}

    def get_dashboard_summary(self, store_id: str) -> Dict[str, Any]:
        with self._connect() as conn:
            txs = conn.execute(
                "SELECT net_settlement_inr, is_demo, transaction_code, transaction_type, created_at FROM transactions WHERE store_id = ? ORDER BY created_at DESC",
                (store_id,),
            ).fetchall()
            tx_items = conn.execute(
                "SELECT net_weight_g FROM transaction_items WHERE store_id = ? AND item_role = 'OLD_GOLD_IN'",
                (store_id,),
            ).fetchall()
            inv_rows = conn.execute(
                "SELECT lifecycle_status, net_weight_g, is_demo FROM inventory_items WHERE store_id = ?",
                (store_id,),
            ).fetchall()
            job_rows = conn.execute(
                "SELECT status, is_demo FROM karigar_job_cards WHERE store_id = ?",
                (store_id,),
            ).fetchall()

            total_gold_exchanged = sum((Decimal(r["net_weight_g"]) for r in tx_items), Decimal("0.0000"))
            total_exchange_val = sum((Decimal(r["net_settlement_inr"]) for r in txs), Decimal("0.00"))

            inv_counts: Dict[str, int] = {}
            inv_weight_g = Decimal("0.0000")
            for r in inv_rows:
                st = r["lifecycle_status"]
                inv_counts[st] = inv_counts.get(st, 0) + 1
                inv_weight_g += Decimal(r["net_weight_g"])

            active_jobs = sum(1 for j in job_rows if j["status"] not in ("SETTLED", "DISPUTED"))
            pending_reconciliations = sum(1 for j in job_rows if j["status"] in ("RECONCILIATION", "DISPUTED"))

            demo_present = any(
                bool(r["is_demo"]) for r in [*txs, *inv_rows, *job_rows]
            )

            recent_activity = [
                {
                    "type": r["transaction_type"],
                    "code": r["transaction_code"],
                    "amount_inr": r["net_settlement_inr"],
                    "is_demo": bool(r["is_demo"]),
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
