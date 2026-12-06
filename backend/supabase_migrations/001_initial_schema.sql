-- ============================================================================
-- JEWELERS PROMISE — Supabase PostgreSQL Initial Schema & RLS Migration
-- Migration: 001_initial_schema.sql
-- Covers all 20 core domain entities with UUID PKs, FK integrity, indexes,
-- updated_at triggers, and Store-level Tenant Isolation via Row Level Security.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Helper function for updated_at timestamps
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1. profiles (linked to auth.users in Supabase)
CREATE TABLE IF NOT EXISTS profiles (
  id UUID PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL,
  phone TEXT,
  preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'kn', 'hi', 'ta')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. stores
CREATE TABLE IF NOT EXISTS stores (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  legal_name TEXT NOT NULL,
  gstin TEXT,
  bis_registration_no TEXT,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  address TEXT,
  phone TEXT,
  is_demo BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. store_members (tenant membership + RBAC)
CREATE TABLE IF NOT EXISTS store_members (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('owner', 'manager', 'staff', 'auditor')),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, user_id)
);

-- 4. customers
CREATE TABLE IF NOT EXISTS customers (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  display_name TEXT NOT NULL,
  phone_masked TEXT,
  preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'kn', 'hi', 'ta')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. inventory_items
CREATE TABLE IF NOT EXISTS inventory_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  metal_type TEXT NOT NULL DEFAULT 'GOLD' CHECK (metal_type IN ('GOLD', 'SILVER', 'PLATINUM')),
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  purity_fineness NUMERIC(6, 4) NOT NULL CHECK (purity_fineness > 0 AND purity_fineness <= 1),
  gross_weight_g NUMERIC(12, 4) NOT NULL CHECK (gross_weight_g > 0),
  stone_weight_g NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (stone_weight_g >= 0),
  net_weight_g NUMERIC(12, 4) NOT NULL CHECK (net_weight_g > 0 AND net_weight_g <= gross_weight_g),
  huid TEXT CHECK (huid IS NULL OR huid ~ '^[A-Z0-9]{6}$'),
  huid_status TEXT NOT NULL DEFAULT 'FORMAT_VALID' CHECK (
    huid_status IN ('NOT_PROVIDED', 'FORMAT_VALID', 'EXTERNAL_VERIFICATION_PENDING', 'EXTERNALLY_VERIFIED', 'VERIFICATION_UNAVAILABLE', 'VERIFICATION_FAILED')
  ),
  supplier TEXT,
  purchase_cost_inr NUMERIC(14, 2) CHECK (purchase_cost_inr IS NULL OR purchase_cost_inr >= 0),
  photo_url TEXT,
  lifecycle_status TEXT NOT NULL DEFAULT 'IN_STOCK' CHECK (
    lifecycle_status IN ('IN_STOCK', 'AT_KARIGAR', 'UNDER_REPAIR', 'SOLD', 'MELTED')
  ),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, sku)
);

-- Prevent duplicate non-null HUID within the same store
CREATE UNIQUE INDEX IF NOT EXISTS idx_inventory_store_huid_unique
  ON inventory_items (store_id, huid)
  WHERE huid IS NOT NULL;

-- 6. inventory_status_history
CREATE TABLE IF NOT EXISTS inventory_status_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  inventory_item_id UUID NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status TEXT NOT NULL,
  note TEXT,
  changed_by UUID REFERENCES profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. gold_rates
CREATE TABLE IF NOT EXISTS gold_rates (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  rate_per_gram NUMERIC(14, 2) NOT NULL CHECK (rate_per_gram > 0),
  currency TEXT NOT NULL DEFAULT 'INR',
  unit TEXT NOT NULL DEFAULT 'GRAM',
  provider TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('LIVE', 'CACHED', 'MANUAL', 'DEMO')),
  effective_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ,
  override_reason TEXT,
  created_by UUID REFERENCES profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. transactions
CREATE TABLE IF NOT EXISTS transactions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  customer_id UUID REFERENCES customers(id),
  transaction_code TEXT NOT NULL,
  transaction_type TEXT NOT NULL CHECK (transaction_type IN ('OLD_GOLD_BUY', 'NEW_JEWELLERY_SALE', 'EXCHANGE')),
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'LIVE_REVIEW', 'AUDITED', 'FINALIZED', 'CANCELLED')),
  currency TEXT NOT NULL DEFAULT 'INR',
  gross_payable_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  gst_total_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  exchange_credit_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  net_settlement_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  notes TEXT,
  created_by UUID REFERENCES profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, transaction_code)
);

-- 9. transaction_items
CREATE TABLE IF NOT EXISTS transaction_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  inventory_item_id UUID REFERENCES inventory_items(id),
  item_role TEXT NOT NULL CHECK (item_role IN ('OLD_GOLD_IN', 'NEW_JEWELLERY_OUT')),
  description TEXT NOT NULL,
  gross_weight_g NUMERIC(12, 4) NOT NULL CHECK (gross_weight_g > 0),
  stone_weight_g NUMERIC(12, 4) NOT NULL DEFAULT 0,
  non_gold_weight_g NUMERIC(12, 4) NOT NULL DEFAULT 0,
  net_weight_g NUMERIC(12, 4) NOT NULL CHECK (net_weight_g >= 0),
  tested_purity_fraction NUMERIC(6, 4),
  hallmark_karat TEXT,
  huid TEXT,
  gold_rate_per_gram NUMERIC(14, 2) NOT NULL CHECK (gold_rate_per_gram > 0),
  making_charge_type TEXT CHECK (making_charge_type IN ('PER_GRAM', 'PERCENTAGE', 'FLAT', 'NONE')),
  making_charge_value NUMERIC(14, 2) DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. valuation_breakdowns
CREATE TABLE IF NOT EXISTS valuation_breakdowns (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  breakdown_kind TEXT NOT NULL CHECK (breakdown_kind IN ('OLD_GOLD_VALUATION', 'NEW_JEWELLERY_BILLING')),
  gross_weight_g NUMERIC(12, 4),
  removed_non_gold_g NUMERIC(12, 4),
  net_gold_weight_g NUMERIC(12, 4),
  tested_purity_fraction NUMERIC(6, 4),
  fine_gold_content_g NUMERIC(12, 4),
  applicable_rate_per_gram NUMERIC(14, 2) NOT NULL,
  indicative_gold_value_inr NUMERIC(14, 2) NOT NULL,
  making_charges_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  other_charges_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  deductions_total_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  taxable_value_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  cgst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  sgst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  igst_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  exchange_credit_inr NUMERIC(14, 2) NOT NULL DEFAULT 0,
  final_amount_inr NUMERIC(14, 2) NOT NULL,
  calculation_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. deductions
CREATE TABLE IF NOT EXISTS deductions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  deduction_type TEXT NOT NULL CHECK (deduction_type IN ('MELTING', 'TANKA_SOLDER', 'IMPURITY', 'HANDLING', 'OTHER')),
  amount_inr NUMERIC(14, 2) NOT NULL CHECK (amount_inr >= 0),
  percentage_equivalent NUMERIC(6, 3),
  disclosed_to_customer BOOLEAN NOT NULL DEFAULT TRUE,
  reason TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. evidence_records
CREATE TABLE IF NOT EXISTS evidence_records (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  category TEXT NOT NULL CHECK (category IN ('JEWELLERY_PHOTO', 'WEIGHT_DISPLAY', 'PURITY_TEST_DISPLAY', 'HUID_EVIDENCE', 'OTHER_DOCUMENT')),
  storage_path TEXT NOT NULL,
  sha256_hash TEXT NOT NULL,
  ocr_extracted_text TEXT,
  ocr_extracted_fields JSONB,
  user_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
  disclaimer TEXT NOT NULL DEFAULT 'Photograph and OCR output are recorded observations and do not independently verify scale calibration or physical gold purity.',
  captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_by UUID REFERENCES profiles(id)
);

-- 13. transaction_sessions (QR customer mirror tokens)
CREATE TABLE IF NOT EXISTS transaction_sessions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'EXPIRED', 'REVOKED')),
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  last_accessed_at TIMESTAMPTZ,
  created_by UUID REFERENCES profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. fairness_audits
CREATE TABLE IF NOT EXISTS fairness_audits (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  overall_risk TEXT NOT NULL CHECK (overall_risk IN ('LOW', 'MEDIUM', 'HIGH')),
  findings JSONB NOT NULL DEFAULT '[]'::jsonb,
  ai_narrative TEXT,
  ai_provider TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. compliance_checks
CREATE TABLE IF NOT EXISTS compliance_checks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID REFERENCES transactions(id) ON DELETE SET NULL,
  inventory_item_id UUID REFERENCES inventory_items(id) ON DELETE SET NULL,
  check_type TEXT NOT NULL,
  question TEXT,
  answer TEXT NOT NULL,
  citations JSONB NOT NULL DEFAULT '[]'::jsonb,
  law_vs_best_practice_note TEXT,
  provider TEXT NOT NULL,
  created_by UUID REFERENCES profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. signing_keys_metadata (created before certificates FK)
CREATE TABLE IF NOT EXISTS signing_keys_metadata (
  key_id TEXT PRIMARY KEY,
  algorithm TEXT NOT NULL DEFAULT 'Ed25519',
  public_key_b64 TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'ROTATED', 'REVOKED')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  rotated_at TIMESTAMPTZ
);

-- 17. certificates (Digital Gold Twin)
CREATE TABLE IF NOT EXISTS certificates (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  certificate_code TEXT NOT NULL UNIQUE,
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  version INT NOT NULL DEFAULT 1,
  canonical_payload JSONB NOT NULL,
  payload_sha256 TEXT NOT NULL,
  signature_b64 TEXT NOT NULL,
  signing_key_id TEXT NOT NULL REFERENCES signing_keys_metadata(key_id),
  issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID REFERENCES stores(id) ON DELETE SET NULL,
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. buyback_quotes
CREATE TABLE IF NOT EXISTS buyback_quotes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID REFERENCES transactions(id) ON DELETE SET NULL,
  fine_gold_g NUMERIC(12, 4) NOT NULL,
  current_rate_per_gram NUMERIC(14, 2) NOT NULL,
  hypothetical_future_rate_per_gram NUMERIC(14, 2) NOT NULL,
  deduction_percent NUMERIC(5, 2) NOT NULL DEFAULT 0,
  current_indicative_value_inr NUMERIC(14, 2) NOT NULL,
  hypothetical_future_value_inr NUMERIC(14, 2) NOT NULL,
  disclaimer TEXT NOT NULL DEFAULT 'Hypothetical simulation only. Not a contractual rate lock or guaranteed future return.',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 20. agent_interactions
CREATE TABLE IF NOT EXISTS agent_interactions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  transaction_id UUID REFERENCES transactions(id) ON DELETE SET NULL,
  agent_role TEXT NOT NULL CHECK (agent_role IN ('FAIRNESS_AUDITOR', 'BIS_COMPLIANCE', 'CUSTOMER_EXPLAINER', 'GEMINI_OCR', 'GEMINI_VOICE')),
  provider TEXT NOT NULL CHECK (provider IN ('LYZR_CLOUD', 'GEMINI_CLOUD', 'FALLBACK_LOCAL')),
  session_id TEXT,
  latency_ms INT,
  status TEXT NOT NULL CHECK (status IN ('SUCCESS', 'TIMEOUT', 'ERROR', 'FALLBACK')),
  request_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
  response_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_store_members_user ON store_members(user_id);
CREATE INDEX IF NOT EXISTS idx_inventory_store ON inventory_items(store_id);
CREATE INDEX IF NOT EXISTS idx_gold_rates_store_purity ON gold_rates(store_id, purity_karat, effective_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_store ON transactions(store_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_evidence_tx ON evidence_records(transaction_id);
CREATE INDEX IF NOT EXISTS idx_sessions_tx ON transaction_sessions(transaction_id);
CREATE INDEX IF NOT EXISTS idx_certs_code ON certificates(certificate_code);
CREATE INDEX IF NOT EXISTS idx_audit_logs_store ON audit_logs(store_id, created_at DESC);

-- Triggers for updated_at
CREATE TRIGGER trg_profiles_updated BEFORE UPDATE ON profiles FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_stores_updated BEFORE UPDATE ON stores FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_store_members_updated BEFORE UPDATE ON store_members FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_customers_updated BEFORE UPDATE ON customers FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_inventory_updated BEFORE UPDATE ON inventory_items FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_transactions_updated BEFORE UPDATE ON transactions FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ============================================================================
-- ROW LEVEL SECURITY (RLS) — Enforce Store-Level Tenant Isolation
-- ============================================================================
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE gold_rates ENABLE ROW LEVEL SECURITY;
ALTER TABLE transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE transaction_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE valuation_breakdowns ENABLE ROW LEVEL SECURITY;
ALTER TABLE deductions ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE transaction_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE fairness_audits ENABLE ROW LEVEL SECURITY;
ALTER TABLE compliance_checks ENABLE ROW LEVEL SECURITY;
ALTER TABLE certificates ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE buyback_quotes ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_interactions ENABLE ROW LEVEL SECURITY;

-- Membership check helper
CREATE OR REPLACE FUNCTION is_store_member(target_store_id UUID)
RETURNS BOOLEAN AS $$
  SELECT EXISTS (
    SELECT 1 FROM store_members
    WHERE store_id = target_store_id
      AND user_id = auth.uid()
      AND is_active = TRUE
  );
$$ LANGUAGE sql SECURITY DEFINER STABLE;

CREATE POLICY profiles_self ON profiles
  FOR ALL USING (id = auth.uid());

CREATE POLICY stores_member_select ON stores
  FOR SELECT USING (is_store_member(id));

CREATE POLICY store_members_self ON store_members
  FOR SELECT USING (user_id = auth.uid() OR is_store_member(store_id));

-- Tenant-scoped policies for all store tables
CREATE POLICY customers_tenant ON customers FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY inventory_tenant ON inventory_items FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY inventory_history_tenant ON inventory_status_history FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY gold_rates_tenant ON gold_rates FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY transactions_tenant ON transactions FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY tx_items_tenant ON transaction_items FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY breakdowns_tenant ON valuation_breakdowns FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY deductions_tenant ON deductions FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY evidence_tenant ON evidence_records FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY sessions_tenant ON transaction_sessions FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY fairness_tenant ON fairness_audits FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY compliance_tenant ON compliance_checks FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY certificates_tenant ON certificates FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY audit_logs_tenant ON audit_logs FOR SELECT USING (is_store_member(store_id));
CREATE POLICY buyback_tenant ON buyback_quotes FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
CREATE POLICY agent_interactions_tenant ON agent_interactions FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
