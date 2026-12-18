"""SQLite implementation of BaseRepository mirroring Supabase 001 + 002 + 003 schemas."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.core.config import get_settings
from app.core.security import hash_pin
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
  inventory_item_id TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
  design_name TEXT NOT NULL,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  issued_purity_fraction TEXT NOT NULL DEFAULT '0.9160',
  quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
  issued_gold_g TEXT NOT NULL,
  issued_fine_gold_g TEXT,
  expected_min_g TEXT NOT NULL,
  expected_max_g TEXT NOT NULL,
  wastage_allowance_g TEXT NOT NULL DEFAULT '0.0000',
  labour_rate_inr TEXT NOT NULL DEFAULT '0.00',
  gold_rate_per_gram_inr TEXT,
  tolerance_g TEXT NOT NULL DEFAULT '0.0500',
  returned_piece_g TEXT,
  returned_purity_fraction TEXT,
  recovered_scrap_g TEXT,
  recovered_scrap_purity_fraction TEXT,
  documented_process_loss_g TEXT,
  signed_variance_g TEXT,
  reconciliation_json TEXT,
  reconciliation_status TEXT,
  investigation_flag INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
    status IN ('DRAFT', 'AWAITING_CONFIRMATION', 'ISSUED', 'IN_PROGRESS', 'RETURNED', 'RECONCILIATION', 'SETTLED', 'DISPUTED')
  ),
  due_date TEXT,
  handover_confirmed_at TEXT,
  return_confirmed_at TEXT,
  settled_at TEXT,
  settled_by TEXT,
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
  handover_type TEXT NOT NULL DEFAULT 'ISSUE_HANDOVER' CHECK (
    handover_type IN ('ISSUE_HANDOVER', 'INTERMEDIATE_HANDOVER', 'RETURN_HANDOVER')
  ),
  handover_ref TEXT NOT NULL DEFAULT 'ISSUE',
  pin_salt TEXT NOT NULL,
  pin_hash TEXT NOT NULL,
  terms_hash TEXT NOT NULL,
  failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  confirmed_at TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (job_card_id, handover_ref, party_role)
);

CREATE TABLE IF NOT EXISTS user_pins (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  pin_salt TEXT NOT NULL,
  pin_hash TEXT NOT NULL,
  failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, user_id)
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

CREATE TABLE IF NOT EXISTS transaction_sessions (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'EXPIRED', 'REVOKED')),
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  last_accessed_at TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signing_keys_metadata (
  key_id TEXT PRIMARY KEY,
  algorithm TEXT NOT NULL DEFAULT 'Ed25519',
  public_key_b64 TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'ROTATED', 'REVOKED')),
  created_at TEXT NOT NULL,
  rotated_at TEXT
);

CREATE TABLE IF NOT EXISTS certificates (
  id TEXT PRIMARY KEY,
  certificate_code TEXT NOT NULL UNIQUE,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  version INTEGER NOT NULL DEFAULT 1,
  canonical_payload TEXT NOT NULL,
  payload_sha256 TEXT NOT NULL,
  signature_b64 TEXT NOT NULL,
  signing_key_id TEXT NOT NULL REFERENCES signing_keys_metadata(key_id),
  issued_at TEXT NOT NULL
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

CREATE INDEX IF NOT EXISTS idx_karigar_jobs_status ON karigar_job_cards(store_id, status);
CREATE INDEX IF NOT EXISTS idx_job_events_card ON job_card_events(job_card_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_material_events_job ON material_events(job_card_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_job_confirmations_job ON job_confirmations(job_card_id, handover_ref, party_role);

CREATE TRIGGER IF NOT EXISTS trg_job_card_events_no_update
  BEFORE UPDATE ON job_card_events
  BEGIN SELECT RAISE(ABORT, 'job_card_events is append-only: UPDATE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_job_card_events_no_delete
  BEFORE DELETE ON job_card_events
  BEGIN SELECT RAISE(ABORT, 'job_card_events is append-only: DELETE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_material_events_no_update
  BEFORE UPDATE ON material_events
  BEGIN SELECT RAISE(ABORT, 'material_events is append-only: UPDATE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_material_events_no_delete
  BEFORE DELETE ON material_events
  BEGIN SELECT RAISE(ABORT, 'material_events is append-only: DELETE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_update
  BEFORE UPDATE ON ledger_entries
  BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only: UPDATE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_delete
  BEFORE DELETE ON ledger_entries
  BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only: DELETE prohibited'); END;

CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  order_code TEXT NOT NULL,
  customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  karigar_job_card_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  inventory_item_id TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  metal_type TEXT NOT NULL DEFAULT 'GOLD' CHECK (metal_type IN ('GOLD', 'SILVER', 'PLATINUM')),
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  estimated_weight_g TEXT NOT NULL,
  wastage_allowance_g TEXT NOT NULL DEFAULT '0.0000',
  quoted_rate_per_gram_inr TEXT NOT NULL,
  due_date TEXT,
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
    status IN ('DRAFT', 'CONFIRMED', 'IN_PRODUCTION', 'READY', 'COMPLETED', 'CANCELLED')
  ),
  notes TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, order_code)
);

CREATE TABLE IF NOT EXISTS order_events (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  from_status TEXT,
  to_status TEXT NOT NULL,
  actor_id TEXT,
  actor_role TEXT,
  note TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  invoice_number TEXT NOT NULL,
  customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  order_id TEXT REFERENCES orders(id) ON DELETE SET NULL,
  supply_scope TEXT NOT NULL DEFAULT 'INTRA_STATE' CHECK (supply_scope IN ('INTRA_STATE', 'INTER_STATE')),
  billing_mode TEXT NOT NULL DEFAULT 'STANDARD_NEW_JEWELLERY' CHECK (
    billing_mode IN ('STANDARD_NEW_JEWELLERY', 'SECOND_HAND_MARGIN_RULE_32_5')
  ),
  subtotal_inr TEXT NOT NULL,
  discount_inr TEXT NOT NULL DEFAULT '0.00',
  taxable_value_inr TEXT NOT NULL,
  cgst_inr TEXT NOT NULL DEFAULT '0.00',
  sgst_inr TEXT NOT NULL DEFAULT '0.00',
  igst_inr TEXT NOT NULL DEFAULT '0.00',
  gst_total_inr TEXT NOT NULL DEFAULT '0.00',
  gst_policy_version TEXT NOT NULL,
  gross_total_inr TEXT NOT NULL,
  exchange_credit_inr TEXT NOT NULL DEFAULT '0.00',
  net_payable_inr TEXT NOT NULL,
  paid_amount_inr TEXT NOT NULL DEFAULT '0.00',
  refunded_amount_inr TEXT NOT NULL DEFAULT '0.00',
  outstanding_balance_inr TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ISSUED' CHECK (
    status IN ('ISSUED', 'PARTIALLY_PAID', 'PAID', 'REFUNDED', 'CANCELLED')
  ),
  notes TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (store_id, invoice_number)
);

CREATE TABLE IF NOT EXISTS invoice_items (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  inventory_item_id TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
  description TEXT NOT NULL,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  gold_weight_g TEXT NOT NULL,
  wastage_g TEXT NOT NULL DEFAULT '0.0000',
  applicable_rate_per_gram_inr TEXT NOT NULL,
  rate_status TEXT NOT NULL DEFAULT 'DEMO',
  making_charge_type TEXT NOT NULL CHECK (making_charge_type IN ('PER_GRAM', 'PERCENTAGE', 'FLAT', 'NONE')),
  making_charge_value TEXT NOT NULL DEFAULT '0.00',
  making_charges_inr TEXT NOT NULL DEFAULT '0.00',
  other_charges_inr TEXT NOT NULL DEFAULT '0.00',
  stone_value_inr TEXT NOT NULL DEFAULT '0.00',
  line_taxable_inr TEXT NOT NULL DEFAULT '0.00',
  line_gst_inr TEXT NOT NULL DEFAULT '0.00',
  line_total_inr TEXT NOT NULL DEFAULT '0.00',
  calculation_metadata TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
  payment_code TEXT NOT NULL,
  entry_kind TEXT NOT NULL CHECK (entry_kind IN ('PAYMENT', 'REFUND')),
  payment_method TEXT NOT NULL CHECK (
    payment_method IN ('CASH', 'UPI_RECORDED', 'CARD_RECORDED', 'BANK_TRANSFER', 'CHEQUE', 'EXCHANGE_CREDIT')
  ),
  amount_inr TEXT NOT NULL,
  reference_note TEXT,
  idempotency_key TEXT,
  authorized_by TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (store_id, payment_code)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_invoice_idempotency
  ON payments (store_id, invoice_id, idempotency_key)
  WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_orders_store_customer ON orders(store_id, customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_invoices_store_customer ON invoices(store_id, customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id, created_at ASC);

CREATE TRIGGER IF NOT EXISTS trg_order_events_no_update
  BEFORE UPDATE ON order_events
  BEGIN SELECT RAISE(ABORT, 'order_events is append-only: UPDATE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_order_events_no_delete
  BEFORE DELETE ON order_events
  BEGIN SELECT RAISE(ABORT, 'order_events is append-only: DELETE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_payments_no_update
  BEFORE UPDATE ON payments
  BEGIN SELECT RAISE(ABORT, 'payments is append-only: UPDATE prohibited'); END;

CREATE TRIGGER IF NOT EXISTS trg_payments_no_delete
  BEFORE DELETE ON payments
  BEGIN SELECT RAISE(ABORT, 'payments is append-only: DELETE prohibited'); END;

CREATE TABLE IF NOT EXISTS shop_accounts (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  shop_code TEXT NOT NULL UNIQUE,
  mobile_number TEXT NOT NULL UNIQUE,
  password_salt TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'owner' CHECK (role IN ('owner', 'manager', 'staff', 'karigar', 'customer', 'auditor')),
  reset_token_hash TEXT,
  reset_expires_at TEXT,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_shop_accounts_store_id ON shop_accounts (store_id);

CREATE TABLE IF NOT EXISTS cad_models (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  role_kind TEXT NOT NULL CHECK (role_kind IN ('CAD_MASTER', 'AS_MADE')),
  original_filename TEXT NOT NULL,
  original_format TEXT NOT NULL,
  original_path TEXT NOT NULL,
  glb_path TEXT,
  file_size_bytes INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED', 'PROCESSING', 'READY', 'FAILED')),
  error_message TEXT,
  metadata_json TEXT,
  uploaded_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cad_models_store_job ON cad_models (store_id, job_id, created_at DESC);

CREATE TABLE IF NOT EXISTS digital_twin_inspections (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  cad_model_id TEXT NOT NULL REFERENCES cad_models(id) ON DELETE CASCADE,
  as_made_model_id TEXT REFERENCES cad_models(id) ON DELETE SET NULL,
  tolerance_mm TEXT NOT NULL,
  deviation_json TEXT,
  shape_lock_json TEXT NOT NULL,
  volume_lock_json TEXT NOT NULL,
  metal_lock_json TEXT NOT NULL,
  overall_status TEXT NOT NULL CHECK (overall_status IN ('PASS', 'WARNING', 'FAIL', 'AWAITING_DATA', 'AWAITING_REFERENCE_MODEL', 'INVALID_MESH')),
  heatmap_glb_path TEXT,
  setup_config_json TEXT,
  report_hash TEXT NOT NULL,
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dt_inspections_store_job ON digital_twin_inspections (store_id, job_id, created_at DESC);

CREATE TABLE IF NOT EXISTS digital_twin_documents (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  document_kind TEXT NOT NULL CHECK (document_kind IN ('MATERIAL_CERTIFICATE', 'ASSAY_REPORT')),
  original_filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  file_size_bytes INTEGER NOT NULL DEFAULT 0,
  storage_bucket TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  local_path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  verification_status TEXT NOT NULL DEFAULT 'UPLOADED' CHECK (verification_status IN ('UPLOADED', 'VERIFIED', 'REJECTED')),
  verification_notes TEXT,
  uploaded_by TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dt_documents_store_job ON digital_twin_documents (store_id, job_id, document_kind, created_at DESC);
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
            self._ensure_phase2_columns(conn)
            self._ensure_digital_twin_schema(conn)
            settings = get_settings()
            if settings.demo_mode:
                self._seed_demo_data(conn)
                self._seed_demo_pins(conn)

    def _ensure_digital_twin_schema(self, conn: sqlite3.Connection) -> None:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='digital_twin_inspections'"
        ).fetchone()
        if row and row["sql"] and "INVALID_MESH" not in row["sql"]:
            conn.executescript(
                """
                PRAGMA foreign_keys = OFF;
                ALTER TABLE digital_twin_inspections RENAME TO _digital_twin_inspections_old;
                CREATE TABLE digital_twin_inspections (
                  id TEXT PRIMARY KEY,
                  store_id TEXT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                  job_id TEXT REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
                  cad_model_id TEXT NOT NULL REFERENCES cad_models(id) ON DELETE CASCADE,
                  as_made_model_id TEXT REFERENCES cad_models(id) ON DELETE SET NULL,
                  tolerance_mm TEXT NOT NULL,
                  deviation_json TEXT,
                  shape_lock_json TEXT NOT NULL,
                  volume_lock_json TEXT NOT NULL,
                  metal_lock_json TEXT NOT NULL,
                  overall_status TEXT NOT NULL CHECK (overall_status IN ('PASS', 'WARNING', 'FAIL', 'AWAITING_DATA', 'AWAITING_REFERENCE_MODEL', 'INVALID_MESH')),
                  heatmap_glb_path TEXT,
                  report_hash TEXT NOT NULL,
                  created_by TEXT,
                  created_at TEXT NOT NULL
                );
                INSERT INTO digital_twin_inspections SELECT * FROM _digital_twin_inspections_old;
                DROP TABLE _digital_twin_inspections_old;
                CREATE INDEX IF NOT EXISTS idx_dt_inspections_store_job ON digital_twin_inspections (store_id, job_id, created_at DESC);
                PRAGMA foreign_keys = ON;
                """
            )
        existing_dt_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(digital_twin_inspections)").fetchall()
        }
        if "setup_config_json" not in existing_dt_cols:
            conn.execute("ALTER TABLE digital_twin_inspections ADD COLUMN setup_config_json TEXT")

    def _ensure_phase2_columns(self, conn: sqlite3.Connection) -> None:
        """Safely add Phase 2 columns to pre-existing SQLite databases."""
        existing_job_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(karigar_job_cards)").fetchall()
        }
        job_alterations = {
            "inventory_item_id": "TEXT REFERENCES inventory_items(id) ON DELETE SET NULL",
            "issued_purity_fraction": "TEXT NOT NULL DEFAULT '0.9160'",
            "issued_fine_gold_g": "TEXT",
            "returned_purity_fraction": "TEXT",
            "recovered_scrap_purity_fraction": "TEXT",
            "gold_rate_per_gram_inr": "TEXT",
            "tolerance_g": "TEXT NOT NULL DEFAULT '0.0500'",
            "reconciliation_json": "TEXT",
            "reconciliation_status": "TEXT",
            "investigation_flag": "INTEGER NOT NULL DEFAULT 0",
            "settled_at": "TEXT",
            "settled_by": "TEXT",
        }
        for col, col_def in job_alterations.items():
            if col not in existing_job_cols:
                conn.execute(f"ALTER TABLE karigar_job_cards ADD COLUMN {col} {col_def}")

        existing_conf_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(job_confirmations)").fetchall()
        }
        if "handover_type" not in existing_conf_cols:
            conn.execute(
                "ALTER TABLE job_confirmations ADD COLUMN handover_type TEXT NOT NULL DEFAULT 'ISSUE_HANDOVER'"
            )
        if "handover_ref" not in existing_conf_cols:
            conn.execute(
                "ALTER TABLE job_confirmations ADD COLUMN handover_ref TEXT NOT NULL DEFAULT 'ISSUE'"
            )

    def _seed_demo_pins(self, conn: sqlite3.Connection) -> None:
        now = datetime.now(timezone.utc).isoformat()
        for uid, demo_pin in ((DEMO_OWNER_ID, "1234"), (DEMO_KARIGAR_ID, "5678")):
            row = conn.execute(
                "SELECT id FROM user_pins WHERE store_id = ? AND user_id = ?",
                (DEMO_STORE_ID, uid),
            ).fetchone()
            if not row:
                salt, pin_hash = hash_pin(demo_pin)
                conn.execute(
                    """INSERT INTO user_pins (id, store_id, user_id, pin_salt, pin_hash, failed_attempts, locked_until, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, 0, NULL, ?, ?)""",
                    (str(uuid4()), DEMO_STORE_ID, uid, salt, pin_hash, now, now),
                )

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
        def _op(conn: sqlite3.Connection) -> None:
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

        self._run_atomic(_op)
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
        def _op(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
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
            if signing_keys:
                for krec in signing_keys:
                    self._upsert_signing_key_in_conn(conn, krec)
            if certificate:
                conn.execute(
                    """INSERT INTO certificates (id, certificate_code, store_id, transaction_id, version, canonical_payload, payload_sha256, signature_b64, signing_key_id, issued_at)
                       VALUES (:id, :certificate_code, :store_id, :transaction_id, :version, :canonical_payload, :payload_sha256, :signature_b64, :signing_key_id, :issued_at)""",
                    certificate,
                )
            if session:
                conn.execute(
                    """INSERT INTO transaction_sessions (id, store_id, transaction_id, token_hash, status, expires_at, revoked_at, last_accessed_at, created_by, created_at)
                       VALUES (:id, :store_id, :transaction_id, :token_hash, :status, :expires_at, :revoked_at, :last_accessed_at, :created_by, :created_at)""",
                    session,
                )
            ledger_entry = None
            if ledger_builder:
                ledger_entry = self._append_ledger_in_conn(conn, transaction["store_id"], ledger_builder)
            if idempotency_record:
                conn.execute(
                    """INSERT INTO idempotency_keys (id, store_id, idempotency_key, endpoint, request_sha256, response_status, response_body, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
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
        self,
        item: Dict[str, Any],
        initial_history: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> None:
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

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                "UPDATE inventory_items SET lifecycle_status = ?, updated_at = ? WHERE store_id = ? AND id = ?",
                (new_status, now, store_id, item_id),
            )
            conn.execute(
                """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                   VALUES (:id, :store_id, :inventory_item_id, :from_status, :to_status, :note, :changed_by, :created_at)""",
                history_entry,
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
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

    # --- Atomic Transaction Helper ---
    def _run_atomic(self, fn):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            result = fn(conn)
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _upsert_signing_key_in_conn(conn: sqlite3.Connection, key_record: Dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO signing_keys_metadata (key_id, algorithm, public_key_b64, status, created_at, rotated_at)
               VALUES (:key_id, :algorithm, :public_key_b64, :status, :created_at, :rotated_at)
               ON CONFLICT(key_id) DO UPDATE SET
                 public_key_b64 = excluded.public_key_b64,
                 status = excluded.status,
                 rotated_at = excluded.rotated_at""",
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
    def _append_ledger_in_conn(
        conn: sqlite3.Connection, store_id: str, build_entry_fn: Any
    ) -> Dict[str, Any]:
        last = conn.execute(
            """SELECT sequence_no, record_hash FROM ledger_entries
               WHERE store_id = ? ORDER BY sequence_no DESC LIMIT 1""",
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
                 :id, :store_id, :sequence_no, :event_type, :entity_type, :entity_id,
                 :actor_id, :actor_role, :description, :canonical_payload, :payload_sha256,
                 :previous_hash, :record_hash, :signature_b64, :signing_key_id, :created_at
               )""",
            entry,
        )
        return entry

    def _apply_ledger_bundle_in_conn(
        self, conn: sqlite3.Connection, store_id: str, ledger_bundle: Any
    ) -> Dict[str, Any]:
        signing_keys, build_entry_fn = ledger_bundle
        for krec in signing_keys:
            self._upsert_signing_key_in_conn(conn, krec)
        return self._append_ledger_in_conn(conn, store_id, build_entry_fn)

    # --- User PINs ---
    def get_user_pin(self, store_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM user_pins WHERE store_id = ? AND user_id = ?",
                (store_id, user_id),
            ).fetchone()
            return dict(row) if row else None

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
            if get_settings().demo_mode:
                conn.execute(
                    """INSERT OR IGNORE INTO profiles (id, email, full_name, phone, preferred_language, created_at, updated_at)
                       VALUES (?, ?, ?, NULL, 'en', ?, ?)""",
                    (user_id, email or f"{user_id}@demo.local", full_name or "Demo User", now, now),
                )
            existing = conn.execute(
                "SELECT id FROM user_pins WHERE store_id = ? AND user_id = ?",
                (store_id, user_id),
            ).fetchone()
            if existing:
                conn.execute(
                    """UPDATE user_pins
                       SET pin_salt = ?, pin_hash = ?, failed_attempts = 0, locked_until = NULL, updated_at = ?
                       WHERE store_id = ? AND user_id = ?""",
                    (pin_salt, pin_hash, now, store_id, user_id),
                )
            else:
                conn.execute(
                    """INSERT INTO user_pins (id, store_id, user_id, pin_salt, pin_hash, failed_attempts, locked_until, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, 0, NULL, ?, ?)""",
                    (str(uuid4()), store_id, user_id, pin_salt, pin_hash, now, now),
                )

    def record_pin_attempt(
        self,
        store_id: str,
        user_id: str,
        failed_attempts: int,
        locked_until: Optional[str],
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """UPDATE user_pins
                   SET failed_attempts = ?, locked_until = ?, updated_at = ?
                   WHERE store_id = ? AND user_id = ?""",
                (failed_attempts, locked_until, now, store_id, user_id),
            )

    # --- Karigar Job Cards (Phase 2) ---
    def _hydrate_job_card(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        job = dict(row)
        job["is_demo"] = bool(job.get("is_demo", 0))
        job["investigation_flag"] = bool(job.get("investigation_flag", 0))
        if job.get("reconciliation_json"):
            try:
                job["reconciliation"] = json.loads(job["reconciliation_json"])
            except Exception:
                job["reconciliation"] = None
        else:
            job["reconciliation"] = None

        events = []
        for ev in conn.execute(
            "SELECT * FROM job_card_events WHERE job_card_id = ? ORDER BY created_at ASC",
            (job["id"],),
        ).fetchall():
            ed = dict(ev)
            try:
                ed["payload"] = json.loads(ed.get("payload_json") or "{}")
            except Exception:
                ed["payload"] = {}
            events.append(ed)
        job["events"] = events

        # Never select or expose pin_salt or pin_hash
        confirmations = [
            dict(c)
            for c in conn.execute(
                """SELECT id, store_id, job_card_id, party_role, actor_id, handover_type, handover_ref,
                          terms_hash, failed_attempts, locked_until, confirmed_at, created_at
                   FROM job_confirmations
                   WHERE job_card_id = ?
                   ORDER BY created_at ASC""",
                (job["id"],),
            ).fetchall()
        ]
        job["confirmations"] = confirmations

        material_events = [
            dict(m)
            for m in conn.execute(
                "SELECT * FROM material_events WHERE job_card_id = ? ORDER BY created_at ASC",
                (job["id"],),
            ).fetchall()
        ]
        job["material_events"] = material_events
        return job

    def list_job_cards(
        self,
        store_id: str,
        status: Optional[str] = None,
        karigar_user_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM karigar_job_cards WHERE store_id = ?"
        params: List[Any] = [store_id]
        if status and status != "ALL":
            query += " AND status = ?"
            params.append(status)
        if karigar_user_id:
            query += " AND karigar_user_id = ?"
            params.append(karigar_user_id)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (job_code LIKE ? OR karigar_name LIKE ? OR design_name LIKE ?)"
            params.extend([like, like, like])
        query += " ORDER BY created_at DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._hydrate_job_card(conn, r) for r in rows]

    def get_job_card(self, store_id: str, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM karigar_job_cards WHERE store_id = ? AND (id = ? OR job_code = ?)",
                (store_id, job_id, job_id),
            ).fetchone()
            if not row:
                return None
            return self._hydrate_job_card(conn, row)

    @staticmethod
    def _insert_job_event(conn: sqlite3.Connection, event: Dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO job_card_events (id, store_id, job_card_id, event_type, from_status, to_status, actor_id, actor_role, payload_json, note, created_at)
               VALUES (:id, :store_id, :job_card_id, :event_type, :from_status, :to_status, :actor_id, :actor_role, :payload_json, :note, :created_at)""",
            event,
        )

    @staticmethod
    def _insert_material_event(conn: sqlite3.Connection, me: Dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO material_events (id, store_id, job_card_id, event_kind, alloy_weight_g, purity_fraction, fine_gold_g, measurement_source, evidence_asset_id, actor_id, note, created_at)
               VALUES (:id, :store_id, :job_card_id, :event_kind, :alloy_weight_g, :purity_fraction, :fine_gold_g, :measurement_source, :evidence_asset_id, :actor_id, :note, :created_at)""",
            me,
        )

    def create_job_card_atomic(
        self,
        job: Dict[str, Any],
        event: Dict[str, Any],
        reserve_inventory: Optional[Dict[str, Any]] = None,
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> str:
            if reserve_inventory:
                inv_id = reserve_inventory["inventory_item_id"]
                now = reserve_inventory["changed_at"]
                cur = conn.execute(
                    "UPDATE inventory_items SET lifecycle_status = 'AT_KARIGAR', updated_at = ? WHERE store_id = ? AND id = ? AND lifecycle_status = 'IN_STOCK'",
                    (now, job["store_id"], inv_id),
                )
                if cur.rowcount != 1:
                    raise ValueError("Selected inventory item is not IN_STOCK or does not belong to this store.")
                conn.execute(
                    """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                       VALUES (?, ?, ?, 'IN_STOCK', 'AT_KARIGAR', ?, ?, ?)""",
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
                     :id, :store_id, :job_code, :karigar_user_id, :karigar_name, :inventory_item_id, :design_name,
                     :purity_karat, :issued_purity_fraction, :quantity, :issued_gold_g, :issued_fine_gold_g,
                     :expected_min_g, :expected_max_g, :wastage_allowance_g, :labour_rate_inr,
                     :gold_rate_per_gram_inr, :tolerance_g, :status, :due_date, :is_demo, :created_at, :updated_at
                   )""",
                job,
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
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """INSERT INTO job_confirmations (
                     id, store_id, job_card_id, party_role, actor_id, handover_type, handover_ref,
                     pin_salt, pin_hash, terms_hash, failed_attempts, locked_until, confirmed_at, created_at
                   ) VALUES (
                     :id, :store_id, :job_card_id, :party_role, :actor_id, :handover_type, :handover_ref,
                     :pin_salt, :pin_hash, :terms_hash, :failed_attempts, :locked_until, :confirmed_at, :created_at
                   )""",
                confirmation,
            )
            now = confirmation["confirmed_at"] or confirmation["created_at"]
            if new_status is not None:
                conn.execute(
                    """UPDATE karigar_job_cards
                       SET status = ?, handover_confirmed_at = COALESCE(?, handover_confirmed_at), updated_at = ?
                       WHERE store_id = ? AND id = ?""",
                    (new_status, handover_confirmed_at, now, store_id, job_id),
                )
            else:
                conn.execute(
                    "UPDATE karigar_job_cards SET updated_at = ? WHERE store_id = ? AND id = ?",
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
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                "UPDATE karigar_job_cards SET status = ?, updated_at = ? WHERE store_id = ? AND id = ?",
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
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """UPDATE karigar_job_cards
                   SET returned_piece_g = :returned_piece_g,
                       returned_purity_fraction = :returned_purity_fraction,
                       recovered_scrap_g = :recovered_scrap_g,
                       recovered_scrap_purity_fraction = :recovered_scrap_purity_fraction,
                       documented_process_loss_g = :documented_process_loss_g,
                       status = :status,
                       return_confirmed_at = :return_confirmed_at,
                       updated_at = :updated_at
                   WHERE store_id = :store_id AND id = :job_id""",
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
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """UPDATE karigar_job_cards
                   SET signed_variance_g = :signed_variance_g,
                       reconciliation_json = :reconciliation_json,
                       reconciliation_status = :reconciliation_status,
                       investigation_flag = :investigation_flag,
                       gold_rate_per_gram_inr = :gold_rate_per_gram_inr,
                       tolerance_g = :tolerance_g,
                       status = :status,
                       updated_at = :updated_at
                   WHERE store_id = :store_id AND id = :job_id""",
                {**updates, "store_id": store_id, "job_id": job_id},
            )
            self._insert_job_event(conn, event)
            if audit_report:
                conn.execute(
                    """INSERT INTO audit_reports (id, store_id, explainer_id, entity_type, entity_id, input_hash, policy_version, provider, output_json, created_by, created_at)
                       VALUES (:id, :store_id, :explainer_id, :entity_type, :entity_id, :input_hash, :policy_version, :provider, :output_json, :created_by, :created_at)""",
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
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """UPDATE karigar_job_cards
                   SET status = :status,
                       settlement_note = :settlement_note,
                       settled_at = :settled_at,
                       settled_by = :settled_by,
                       updated_at = :updated_at
                   WHERE store_id = :store_id AND id = :job_id""",
                {**updates, "store_id": store_id, "job_id": job_id},
            )
            self._insert_job_event(conn, event)
            if return_inventory:
                inv_id = return_inventory["inventory_item_id"]
                now = return_inventory["changed_at"]
                cur = conn.execute(
                    "UPDATE inventory_items SET lifecycle_status = 'IN_STOCK', updated_at = ? WHERE store_id = ? AND id = ? AND lifecycle_status = 'AT_KARIGAR'",
                    (now, store_id, inv_id),
                )
                if cur.rowcount != 1:
                    raise ValueError("Reserved inventory item is no longer AT_KARIGAR.")
                conn.execute(
                    """INSERT INTO inventory_status_history (id, store_id, inventory_item_id, from_status, to_status, note, changed_by, created_at)
                       VALUES (?, ?, ?, 'AT_KARIGAR', 'IN_STOCK', ?, ?, ?)""",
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

    # --- Ledger, Certificates & QR Sessions (Phase 3) ---
    def upsert_signing_key_metadata(self, key_record: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO signing_keys_metadata (key_id, algorithm, public_key_b64, status, created_at, rotated_at)
                   VALUES (:key_id, :algorithm, :public_key_b64, :status, :created_at, :rotated_at)
                   ON CONFLICT(key_id) DO UPDATE SET
                     public_key_b64 = excluded.public_key_b64,
                     status = excluded.status,
                     rotated_at = excluded.rotated_at""",
                {
                    "key_id": key_record["key_id"],
                    "algorithm": key_record.get("algorithm", "Ed25519"),
                    "public_key_b64": key_record["public_key_b64"],
                    "status": key_record.get("status", "ACTIVE"),
                    "created_at": key_record["created_at"],
                    "rotated_at": key_record.get("rotated_at"),
                },
            )

    def append_ledger_entry_atomic(self, store_id: str, build_entry_fn: Any) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> Dict[str, Any]:
            last = conn.execute(
                """SELECT sequence_no, record_hash FROM ledger_entries
                   WHERE store_id = ? ORDER BY sequence_no DESC LIMIT 1""",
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
                     :id, :store_id, :sequence_no, :event_type, :entity_type, :entity_id,
                     :actor_id, :actor_role, :description, :canonical_payload, :payload_sha256,
                     :previous_hash, :record_hash, :signature_b64, :signing_key_id, :created_at
                   )""",
                entry,
            )
            return entry

        return self._run_atomic(_op)

    def list_ledger_entries(
        self, store_id: str, limit: int = 100, offset: int = 0
    ) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM ledger_entries
                   WHERE store_id = ?
                   ORDER BY sequence_no ASC
                   LIMIT ? OFFSET ?""",
                (store_id, limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    def count_ledger_entries(self, store_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM ledger_entries WHERE store_id = ?",
                (store_id,),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def create_ledger_checkpoint(self, checkpoint: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO ledger_checkpoints (id, store_id, sequence_no, record_hash, signature_b64, signing_key_id, created_at)
                   VALUES (:id, :store_id, :sequence_no, :record_hash, :signature_b64, :signing_key_id, :created_at)""",
                checkpoint,
            )
        return checkpoint

    def list_ledger_checkpoints(self, store_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ledger_checkpoints WHERE store_id = ? ORDER BY sequence_no DESC, created_at DESC",
                (store_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_certificate_and_session(
        self, certificate: Dict[str, Any], session: Dict[str, Any]
    ) -> None:
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """INSERT INTO certificates (id, certificate_code, store_id, transaction_id, version, canonical_payload, payload_sha256, signature_b64, signing_key_id, issued_at)
                   VALUES (:id, :certificate_code, :store_id, :transaction_id, :version, :canonical_payload, :payload_sha256, :signature_b64, :signing_key_id, :issued_at)""",
                certificate,
            )
            conn.execute(
                """INSERT INTO transaction_sessions (id, store_id, transaction_id, token_hash, status, expires_at, revoked_at, last_accessed_at, created_by, created_at)
                   VALUES (:id, :store_id, :transaction_id, :token_hash, :status, :expires_at, :revoked_at, :last_accessed_at, :created_by, :created_at)""",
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
                     c.canonical_payload AS canonical_payload,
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
                   WHERE ts.token_hash = ?
                   ORDER BY c.issued_at DESC
                   LIMIT 1""",
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            data["is_demo"] = bool(data.get("is_demo", 0))
            return data

    def revoke_transaction_session(
        self, store_id: str, session_id_or_token_hash: str
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE transaction_sessions
                   SET status = 'REVOKED', revoked_at = ?
                   WHERE store_id = ? AND (id = ? OR token_hash = ?)""",
                (now, store_id, session_id_or_token_hash, session_id_or_token_hash),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM transaction_sessions WHERE store_id = ? AND (id = ? OR token_hash = ?)",
                (store_id, session_id_or_token_hash, session_id_or_token_hash),
            ).fetchone()
            return dict(row) if row else None

    def touch_transaction_session(self, session_id: str, accessed_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE transaction_sessions SET last_accessed_at = ? WHERE id = ?",
                (accessed_at, session_id),
            )

    # --- Customers, Orders, Invoices & Payments (Phase 5) ---
    def create_customer(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO customers (id, store_id, display_name, phone_masked, preferred_language, created_at, updated_at)
                   VALUES (:id, :store_id, :display_name, :phone_masked, :preferred_language, :created_at, :updated_at)""",
                customer,
            )
        return self.get_customer(customer["store_id"], customer["id"]) or customer

    def list_customers(self, store_id: str, search: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM customers WHERE store_id = ?"
        params: List[Any] = [store_id]
        if search:
            like = f"%{search.strip()}%"
            query += " AND (display_name LIKE ? OR IFNULL(phone_masked, '') LIKE ?)"
            params.extend([like, like])
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_customer(self, store_id: str, customer_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM customers WHERE store_id = ? AND id = ?",
                (store_id, customer_id),
            ).fetchone()
            if not row:
                return None
            cust = dict(row)
            cust["transactions"] = [
                dict(t)
                for t in conn.execute(
                    "SELECT id, transaction_code, transaction_type, status, net_settlement_inr, created_at FROM transactions WHERE store_id = ? AND customer_id = ? ORDER BY created_at DESC",
                    (store_id, customer_id),
                ).fetchall()
            ]
            cust["orders"] = [
                dict(o)
                for o in conn.execute(
                    "SELECT id, order_code, title, status, purity_karat, estimated_weight_g, due_date, created_at FROM orders WHERE store_id = ? AND customer_id = ? ORDER BY created_at DESC",
                    (store_id, customer_id),
                ).fetchall()
            ]
            cust["invoices"] = [
                dict(inv)
                for inv in conn.execute(
                    "SELECT id, invoice_number, status, net_payable_inr, paid_amount_inr, outstanding_balance_inr, created_at FROM invoices WHERE store_id = ? AND customer_id = ? ORDER BY created_at DESC",
                    (store_id, customer_id),
                ).fetchall()
            ]
            return cust

    def update_customer(
        self, store_id: str, customer_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE customers
                   SET display_name = COALESCE(:display_name, display_name),
                       phone_masked = COALESCE(:phone_masked, phone_masked),
                       preferred_language = COALESCE(:preferred_language, preferred_language),
                       updated_at = :updated_at
                   WHERE store_id = :store_id AND id = :customer_id""",
                {
                    "display_name": updates.get("display_name"),
                    "phone_masked": updates.get("phone_masked"),
                    "preferred_language": updates.get("preferred_language"),
                    "updated_at": now,
                    "store_id": store_id,
                    "customer_id": customer_id,
                },
            )
            if cur.rowcount == 0:
                return None
        return self.get_customer(store_id, customer_id)

    def _hydrate_order(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        order = dict(row)
        order["events"] = [
            dict(e)
            for e in conn.execute(
                "SELECT * FROM order_events WHERE order_id = ? ORDER BY created_at ASC",
                (order["id"],),
            ).fetchall()
        ]
        return order

    def create_order_atomic(
        self,
        order: Dict[str, Any],
        event: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """INSERT INTO orders (
                     id, store_id, order_code, customer_id, karigar_job_card_id, inventory_item_id,
                     title, metal_type, purity_karat, estimated_weight_g, wastage_allowance_g,
                     quoted_rate_per_gram_inr, due_date, status, notes, created_by, created_at, updated_at
                   ) VALUES (
                     :id, :store_id, :order_code, :customer_id, :karigar_job_card_id, :inventory_item_id,
                     :title, :metal_type, :purity_karat, :estimated_weight_g, :wastage_allowance_g,
                     :quoted_rate_per_gram_inr, :due_date, :status, :notes, :created_by, :created_at, :updated_at
                   )""",
                order,
            )
            conn.execute(
                """INSERT INTO order_events (id, store_id, order_id, event_type, from_status, to_status, actor_id, actor_role, note, created_at)
                   VALUES (:id, :store_id, :order_id, :event_type, :from_status, :to_status, :actor_id, :actor_role, :note, :created_at)""",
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
        query = "SELECT * FROM orders WHERE store_id = ?"
        params: List[Any] = [store_id]
        if status and status != "ALL":
            query += " AND status = ?"
            params.append(status)
        if customer_id:
            query += " AND customer_id = ?"
            params.append(customer_id)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (order_code LIKE ? OR title LIKE ?)"
            params.extend([like, like])
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._hydrate_order(conn, r) for r in rows]

    def get_order(self, store_id: str, order_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE store_id = ? AND (id = ? OR order_code = ?)",
                (store_id, order_id, order_id),
            ).fetchone()
            if not row:
                return None
            return self._hydrate_order(conn, row)

    def update_order_atomic(
        self,
        store_id: str,
        order_id: str,
        updates: Dict[str, Any],
        event: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """UPDATE orders
                   SET status = COALESCE(:status, status),
                       karigar_job_card_id = COALESCE(:karigar_job_card_id, karigar_job_card_id),
                       inventory_item_id = COALESCE(:inventory_item_id, inventory_item_id),
                       due_date = COALESCE(:due_date, due_date),
                       notes = COALESCE(:notes, notes),
                       updated_at = :updated_at
                   WHERE store_id = :store_id AND id = :order_id""",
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
                   VALUES (:id, :store_id, :order_id, :event_type, :from_status, :to_status, :actor_id, :actor_role, :note, :created_at)""",
                event,
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)

        self._run_atomic(_op)
        return self.get_order(store_id, order_id) or {}

    def _hydrate_invoice(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        inv = dict(row)
        items = []
        for it in conn.execute(
            "SELECT * FROM invoice_items WHERE invoice_id = ? ORDER BY created_at ASC",
            (inv["id"],),
        ).fetchall():
            d = dict(it)
            try:
                d["calculation_metadata"] = json.loads(d.get("calculation_metadata") or "{}")
            except Exception:
                d["calculation_metadata"] = {}
            items.append(d)
        inv["items"] = items
        inv["payments"] = [
            dict(p)
            for p in conn.execute(
                "SELECT * FROM payments WHERE invoice_id = ? ORDER BY created_at ASC",
                (inv["id"],),
            ).fetchall()
        ]
        return inv

    def create_invoice_atomic(
        self,
        invoice: Dict[str, Any],
        items: List[Dict[str, Any]],
        ledger_bundle: Optional[Any] = None,
    ) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """INSERT INTO invoices (
                     id, store_id, invoice_number, customer_id, order_id, supply_scope, billing_mode,
                     subtotal_inr, discount_inr, taxable_value_inr, cgst_inr, sgst_inr, igst_inr,
                     gst_total_inr, gst_policy_version, gross_total_inr, exchange_credit_inr,
                     net_payable_inr, paid_amount_inr, refunded_amount_inr, outstanding_balance_inr,
                     status, notes, created_by, created_at, updated_at
                   ) VALUES (
                     :id, :store_id, :invoice_number, :customer_id, :order_id, :supply_scope, :billing_mode,
                     :subtotal_inr, :discount_inr, :taxable_value_inr, :cgst_inr, :sgst_inr, :igst_inr,
                     :gst_total_inr, :gst_policy_version, :gross_total_inr, :exchange_credit_inr,
                     :net_payable_inr, :paid_amount_inr, :refunded_amount_inr, :outstanding_balance_inr,
                     :status, :notes, :created_by, :created_at, :updated_at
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
                         :id, :store_id, :invoice_id, :inventory_item_id, :description, :purity_karat,
                         :gold_weight_g, :wastage_g, :applicable_rate_per_gram_inr, :rate_status,
                         :making_charge_type, :making_charge_value, :making_charges_inr, :other_charges_inr,
                         :stone_value_inr, :line_taxable_inr, :line_gst_inr, :line_total_inr,
                         :calculation_metadata, :created_at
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
        query = "SELECT * FROM invoices WHERE store_id = ?"
        params: List[Any] = [store_id]
        if customer_id:
            query += " AND customer_id = ?"
            params.append(customer_id)
        if status and status != "ALL":
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._hydrate_invoice(conn, r) for r in rows]

    def get_invoice(self, store_id: str, invoice_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM invoices WHERE store_id = ? AND (id = ? OR invoice_number = ?)",
                (store_id, invoice_id, invoice_id),
            ).fetchone()
            if not row:
                return None
            return self._hydrate_invoice(conn, row)

    def get_payment_by_idempotency(
        self, store_id: str, invoice_id: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM payments WHERE store_id = ? AND invoice_id = ? AND idempotency_key = ?",
                (store_id, invoice_id, idempotency_key),
            ).fetchone()
            return dict(row) if row else None

    def record_payment_or_refund_atomic(
        self,
        store_id: str,
        invoice_id: str,
        payment: Dict[str, Any],
        invoice_updates: Dict[str, Any],
        ledger_bundle: Optional[Any] = None,
        idempotency_record: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """INSERT INTO payments (
                     id, store_id, invoice_id, payment_code, entry_kind, payment_method,
                     amount_inr, reference_note, idempotency_key, authorized_by, created_by, created_at
                   ) VALUES (
                     :id, :store_id, :invoice_id, :payment_code, :entry_kind, :payment_method,
                     :amount_inr, :reference_note, :idempotency_key, :authorized_by, :created_by, :created_at
                   )""",
                payment,
            )
            conn.execute(
                """UPDATE invoices
                   SET paid_amount_inr = :paid_amount_inr,
                       refunded_amount_inr = :refunded_amount_inr,
                       outstanding_balance_inr = :outstanding_balance_inr,
                       status = :status,
                       updated_at = :updated_at
                   WHERE store_id = :store_id AND id = :invoice_id""",
                {**invoice_updates, "store_id": store_id, "invoice_id": invoice_id},
            )
            if ledger_bundle:
                self._apply_ledger_bundle_in_conn(conn, store_id, ledger_bundle)
            if idempotency_record:
                conn.execute(
                    """INSERT INTO idempotency_keys (
                         id, store_id, idempotency_key, endpoint, request_sha256,
                         response_status, response_body, created_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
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
        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """INSERT INTO stores (id, name, legal_name, gstin, bis_registration_no, city, state, address, phone, is_demo, created_at, updated_at)
                   VALUES (:id, :name, :legal_name, :gstin, :bis_registration_no, :city, :state, :address, :phone, :is_demo, :created_at, :updated_at)""",
                store,
            )
            conn.execute(
                """INSERT INTO profiles (id, email, full_name, phone, preferred_language, created_at, updated_at)
                   VALUES (:id, :email, :full_name, :phone, :preferred_language, :created_at, :updated_at)""",
                profile,
            )
            conn.execute(
                """INSERT INTO store_members (id, store_id, user_id, role, is_active, created_at, updated_at)
                   VALUES (:id, :store_id, :user_id, :role, :is_active, :created_at, :updated_at)""",
                member,
            )
            conn.execute(
                """INSERT INTO shop_accounts (id, store_id, user_id, shop_code, mobile_number, password_salt, password_hash, role, reset_token_hash, reset_expires_at, is_active, created_at, updated_at)
                   VALUES (:id, :store_id, :user_id, :shop_code, :mobile_number, :password_salt, :password_hash, :role, :reset_token_hash, :reset_expires_at, :is_active, :created_at, :updated_at)""",
                account,
            )

        self._run_atomic(_op)
        return self.get_shop_account_by_identifier(account["shop_code"]) or account

    def get_shop_account_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        ident = identifier.strip()
        with self._connect() as conn:
            row = conn.execute(
                """SELECT sa.*, s.name AS store_name, s.city AS store_city, p.full_name, p.email
                   FROM shop_accounts sa
                   JOIN stores s ON s.id = sa.store_id
                   JOIN profiles p ON p.id = sa.user_id
                   WHERE (UPPER(sa.shop_code) = UPPER(?) OR sa.mobile_number = ?) AND sa.is_active = 1""",
                (ident, ident),
            ).fetchone()
            return dict(row) if row else None

    def set_shop_reset_token(
        self, account_id: str, reset_token_hash: str, expires_at: str
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE shop_accounts SET reset_token_hash = ?, reset_expires_at = ?, updated_at = ? WHERE id = ?",
                (reset_token_hash, expires_at, now, account_id),
            )
            conn.commit()

    def reset_shop_password(
        self, reset_token_hash: str, password_salt: str, password_hash: str, now_iso: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM shop_accounts WHERE reset_token_hash = ? AND is_active = 1",
                (reset_token_hash,),
            ).fetchone()
            if not row:
                return None
            rec = dict(row)
            if not rec.get("reset_expires_at") or rec["reset_expires_at"] < now_iso:
                return None
            conn.execute(
                """UPDATE shop_accounts
                   SET password_salt = ?, password_hash = ?, reset_token_hash = NULL, reset_expires_at = NULL, updated_at = ?
                   WHERE id = ?""",
                (password_salt, password_hash, now_iso, rec["id"]),
            )
            conn.commit()
            return self.get_shop_account_by_identifier(rec["shop_code"])

    # --- 3D Digital Twin CAD Models & Inspections ---
    @staticmethod
    def _hydrate_cad_model(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        raw_meta = d.get("metadata_json")
        d["metadata"] = json.loads(raw_meta) if raw_meta else None
        return d

    def create_cad_model(self, model: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cad_models (
                     id, store_id, job_id, role_kind, original_filename, original_format,
                     original_path, glb_path, file_size_bytes, status, error_message,
                     metadata_json, uploaded_by, created_at, updated_at
                   ) VALUES (
                     :id, :store_id, :job_id, :role_kind, :original_filename, :original_format,
                     :original_path, :glb_path, :file_size_bytes, :status, :error_message,
                     :metadata_json, :uploaded_by, :created_at, :updated_at
                   )""",
                model,
            )
            conn.commit()
        return self.get_cad_model(model["store_id"], model["id"]) or model

    def update_cad_model(
        self, store_id: str, model_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        allowed = {"glb_path", "status", "error_message", "metadata_json", "job_id", "updated_at"}
        cols = [k for k in updates.keys() if k in allowed]
        if not cols:
            return self.get_cad_model(store_id, model_id)
        set_clause = ", ".join(f"{c} = :{c}" for c in cols)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cad_models SET {set_clause} WHERE store_id = :store_id AND id = :id",
                {**{c: updates[c] for c in cols}, "store_id": store_id, "id": model_id},
            )
            conn.commit()
        return self.get_cad_model(store_id, model_id)

    def list_cad_models(
        self, store_id: str, job_id: Optional[str] = None, role_kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM cad_models WHERE store_id = ?"
        params: List[Any] = [store_id]
        if job_id:
            sql += " AND job_id = ?"
            params.append(job_id)
        if role_kind:
            sql += " AND role_kind = ?"
            params.append(role_kind)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._hydrate_cad_model(r) for r in rows]

    def get_cad_model(self, store_id: str, model_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cad_models WHERE store_id = ? AND id = ?",
                (store_id, model_id),
            ).fetchone()
            return self._hydrate_cad_model(row) if row else None

    @staticmethod
    def _hydrate_inspection(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["deviation"] = json.loads(d["deviation_json"]) if d.get("deviation_json") else None
        d["shape_lock"] = json.loads(d["shape_lock_json"])
        d["volume_lock"] = json.loads(d["volume_lock_json"])
        d["metal_lock"] = json.loads(d["metal_lock_json"])
        d["setup_config"] = json.loads(d["setup_config_json"]) if d.get("setup_config_json") else None
        return d

    def create_digital_twin_inspection(self, inspection: Dict[str, Any]) -> Dict[str, Any]:
        payload = {"setup_config_json": None, **inspection}
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO digital_twin_inspections (
                     id, store_id, job_id, cad_model_id, as_made_model_id, tolerance_mm,
                     deviation_json, shape_lock_json, volume_lock_json, metal_lock_json,
                     overall_status, heatmap_glb_path, setup_config_json, report_hash, created_by, created_at
                   ) VALUES (
                     :id, :store_id, :job_id, :cad_model_id, :as_made_model_id, :tolerance_mm,
                     :deviation_json, :shape_lock_json, :volume_lock_json, :metal_lock_json,
                     :overall_status, :heatmap_glb_path, :setup_config_json, :report_hash, :created_by, :created_at
                   )""",
                payload,
            )
            conn.commit()
        return self.get_digital_twin_inspection(inspection["store_id"], inspection["id"]) or inspection

    def list_digital_twin_inspections(
        self, store_id: str, job_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM digital_twin_inspections WHERE store_id = ?"
        params: List[Any] = [store_id]
        if job_id:
            sql += " AND job_id = ?"
            params.append(job_id)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._hydrate_inspection(r) for r in rows]

    def get_digital_twin_inspection(
        self, store_id: str, inspection_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM digital_twin_inspections WHERE store_id = ? AND id = ?",
                (store_id, inspection_id),
            ).fetchone()
            return self._hydrate_inspection(row) if row else None

    def create_digital_twin_document(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO digital_twin_documents (
                     id, store_id, job_id, document_kind, original_filename, mime_type,
                     file_size_bytes, storage_bucket, storage_path, local_path, sha256,
                     verification_status, verification_notes, uploaded_by, created_at
                   ) VALUES (
                     :id, :store_id, :job_id, :document_kind, :original_filename, :mime_type,
                     :file_size_bytes, :storage_bucket, :storage_path, :local_path, :sha256,
                     :verification_status, :verification_notes, :uploaded_by, :created_at
                   )""",
                doc,
            )
            conn.commit()
        return self.get_digital_twin_document(doc["store_id"], doc["id"]) or doc

    def list_digital_twin_documents(
        self, store_id: str, job_id: Optional[str] = None, document_kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM digital_twin_documents WHERE store_id = ?"
        params: List[Any] = [store_id]
        if job_id:
            sql += " AND job_id = ?"
            params.append(job_id)
        if document_kind:
            sql += " AND document_kind = ?"
            params.append(document_kind)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_digital_twin_document(
        self, store_id: str, doc_id: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM digital_twin_documents WHERE store_id = ? AND id = ?",
                (store_id, doc_id),
            ).fetchone()
            return dict(row) if row else None

    def delete_digital_twin_document(
        self, store_id: str, doc_id: str
    ) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM digital_twin_documents WHERE store_id = ? AND id = ?",
                (store_id, doc_id),
            )
            conn.commit()
            return cur.rowcount > 0
