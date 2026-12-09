-- ============================================================================
-- JEWELERS PROMISE — Migration 003: Extended Domain Tables & RLS
-- ============================================================================

-- 25. job_confirmations (Both-party PIN acknowledgement)
CREATE TABLE IF NOT EXISTS job_confirmations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id UUID NOT NULL REFERENCES karigar_job_cards(id) ON DELETE CASCADE,
  party_role TEXT NOT NULL CHECK (party_role IN ('jeweller', 'karigar')),
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  pin_salt TEXT NOT NULL,
  pin_hash TEXT NOT NULL,
  terms_hash TEXT NOT NULL,
  failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until TIMESTAMPTZ,
  confirmed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 26. material_events (Fine-gold issue / return / scrap / loss)
CREATE TABLE IF NOT EXISTS material_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id UUID NOT NULL REFERENCES karigar_job_cards(id) ON DELETE CASCADE,
  event_kind TEXT NOT NULL CHECK (event_kind IN ('ISSUE', 'RETURN', 'SCRAP', 'LOSS')),
  alloy_weight_g NUMERIC(12, 4) NOT NULL CHECK (alloy_weight_g >= 0),
  purity_fraction NUMERIC(6, 4) NOT NULL CHECK (purity_fraction > 0 AND purity_fraction <= 1),
  fine_gold_g NUMERIC(12, 4) NOT NULL CHECK (fine_gold_g >= 0),
  measurement_source TEXT NOT NULL DEFAULT 'MANUAL' CHECK (
    measurement_source IN ('MANUAL', 'CAMERA_READ', 'MEASURED', 'IMPORTED', 'SIMULATED')
  ),
  evidence_asset_id UUID,
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 27. tolerance_profiles
CREATE TABLE IF NOT EXISTS tolerance_profiles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  craft_type TEXT NOT NULL,
  shape_tolerance_mm NUMERIC(8, 4) NOT NULL DEFAULT 0.2500,
  volume_tolerance_pct NUMERIC(6, 3) NOT NULL DEFAULT 5.000,
  fine_gold_tolerance_g NUMERIC(10, 4) NOT NULL DEFAULT 0.0500,
  measurement_uncertainty_g NUMERIC(10, 4) NOT NULL DEFAULT 0.0500,
  is_default BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 28. design_assets (CAD / PDF / Reference images)
CREATE TABLE IF NOT EXISTS design_assets (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id UUID REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  file_name TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes > 0),
  sha256_hash TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  uploaded_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 29. inspection_runs (Three-Lock)
CREATE TABLE IF NOT EXISTS inspection_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id UUID REFERENCES karigar_job_cards(id) ON DELETE SET NULL,
  tolerance_profile_id UUID REFERENCES tolerance_profiles(id) ON DELETE SET NULL,
  algorithm_version TEXT NOT NULL,
  source_kind TEXT NOT NULL CHECK (source_kind IN ('SIMULATED', 'MEASURED')),
  input_hashes JSONB NOT NULL DEFAULT '{}'::jsonb,
  result_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  overall_status TEXT NOT NULL CHECK (overall_status IN ('PASS', 'WARNING', 'FAIL')),
  created_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 30. evidence_assets (Unified Evidence Storage)
CREATE TABLE IF NOT EXISTS evidence_assets (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  capture_type TEXT NOT NULL,
  measurement_source TEXT NOT NULL DEFAULT 'CAMERA_READ' CHECK (
    measurement_source IN ('MANUAL', 'CAMERA_READ', 'MEASURED', 'IMPORTED', 'SIMULATED')
  ),
  storage_path TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  sha256_hash TEXT NOT NULL,
  extracted_fields JSONB,
  confirmed BOOLEAN NOT NULL DEFAULT FALSE,
  created_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 31. audit_reports (Deterministic Audit & Explanation Records)
CREATE TABLE IF NOT EXISTS audit_reports (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  explainer_id TEXT NOT NULL,
  entity_type TEXT,
  entity_id TEXT,
  input_hash TEXT NOT NULL,
  policy_version TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT 'DETERMINISTIC_EXPLAINER',
  output_json JSONB NOT NULL,
  created_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 32. ledger_checkpoints (Signed Chain-Head Checkpoints)
CREATE TABLE IF NOT EXISTS ledger_checkpoints (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  sequence_no INTEGER NOT NULL,
  record_hash TEXT NOT NULL,
  signature_b64 TEXT NOT NULL,
  signing_key_id TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Row Level Security
ALTER TABLE job_confirmations ENABLE ROW LEVEL SECURITY;
ALTER TABLE material_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE tolerance_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE design_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE inspection_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE ledger_checkpoints ENABLE ROW LEVEL SECURITY;

CREATE POLICY job_confirmations_tenant ON job_confirmations FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY material_events_tenant ON material_events FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY tolerance_profiles_tenant ON tolerance_profiles FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY design_assets_tenant ON design_assets FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY inspection_runs_tenant ON inspection_runs FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY evidence_assets_tenant ON evidence_assets FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY audit_reports_tenant ON audit_reports FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY ledger_checkpoints_tenant ON ledger_checkpoints FOR SELECT USING (is_store_member(store_id));
CREATE POLICY ledger_checkpoints_insert ON ledger_checkpoints FOR INSERT WITH CHECK (is_store_member(store_id));
