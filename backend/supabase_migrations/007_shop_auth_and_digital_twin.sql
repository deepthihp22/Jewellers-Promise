-- Migration 007: Shopkeeper Password Auth & 3D Digital Twin CAD/Inspection Persistence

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
  overall_status TEXT NOT NULL CHECK (overall_status IN ('PASS', 'WARNING', 'FAIL', 'AWAITING_DATA')),
  heatmap_glb_path TEXT,
  report_hash TEXT NOT NULL,
  created_by TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dt_inspections_store_job ON digital_twin_inspections (store_id, job_id, created_at DESC);
