-- Migration 008: RLS Policies & Private Storage Bucket Policies for Shop Auth & 3D Digital Twin

ALTER TABLE IF EXISTS shop_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS cad_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS digital_twin_inspections ENABLE ROW LEVEL SECURITY;

-- Expand overall_status check constraint for INVALID_MESH and AWAITING_REFERENCE_MODEL
ALTER TABLE IF EXISTS digital_twin_inspections
  DROP CONSTRAINT IF EXISTS digital_twin_inspections_overall_status_check;

ALTER TABLE IF EXISTS digital_twin_inspections
  ADD CONSTRAINT digital_twin_inspections_overall_status_check
  CHECK (overall_status IN ('PASS', 'WARNING', 'FAIL', 'AWAITING_DATA', 'AWAITING_REFERENCE_MODEL', 'INVALID_MESH'));

-- Tenant isolation policies keyed by JWT store_id claim
DROP POLICY IF EXISTS shop_accounts_store_isolation ON shop_accounts;
CREATE POLICY shop_accounts_store_isolation ON shop_accounts
  USING (store_id::text = COALESCE(auth.jwt() -> 'app_metadata' ->> 'store_id', auth.jwt() ->> 'store_id'));

DROP POLICY IF EXISTS cad_models_store_isolation ON cad_models;
CREATE POLICY cad_models_store_isolation ON cad_models
  USING (store_id::text = COALESCE(auth.jwt() -> 'app_metadata' ->> 'store_id', auth.jwt() ->> 'store_id'));

DROP POLICY IF EXISTS dt_inspections_store_isolation ON digital_twin_inspections;
CREATE POLICY dt_inspections_store_isolation ON digital_twin_inspections
  USING (store_id::text = COALESCE(auth.jwt() -> 'app_metadata' ->> 'store_id', auth.jwt() ->> 'store_id'));
