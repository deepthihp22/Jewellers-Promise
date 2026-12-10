-- ============================================================================
-- JEWELERS PROMISE — Migration 004: Karigar Phase 2 Hardening & Append-Only Triggers
-- ============================================================================

-- 1. Extend karigar_job_cards with inventory reference, fine-gold & reconciliation fields
ALTER TABLE karigar_job_cards
  ADD COLUMN IF NOT EXISTS inventory_item_id UUID REFERENCES inventory_items(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS issued_purity_fraction NUMERIC(6, 4) NOT NULL DEFAULT 0.9160
    CHECK (issued_purity_fraction > 0 AND issued_purity_fraction <= 1),
  ADD COLUMN IF NOT EXISTS issued_fine_gold_g NUMERIC(12, 4),
  ADD COLUMN IF NOT EXISTS returned_purity_fraction NUMERIC(6, 4)
    CHECK (returned_purity_fraction IS NULL OR (returned_purity_fraction > 0 AND returned_purity_fraction <= 1)),
  ADD COLUMN IF NOT EXISTS recovered_scrap_purity_fraction NUMERIC(6, 4)
    CHECK (recovered_scrap_purity_fraction IS NULL OR (recovered_scrap_purity_fraction > 0 AND recovered_scrap_purity_fraction <= 1)),
  ADD COLUMN IF NOT EXISTS gold_rate_per_gram_inr NUMERIC(14, 2),
  ADD COLUMN IF NOT EXISTS tolerance_g NUMERIC(10, 4) NOT NULL DEFAULT 0.0500 CHECK (tolerance_g >= 0),
  ADD COLUMN IF NOT EXISTS reconciliation_json JSONB,
  ADD COLUMN IF NOT EXISTS reconciliation_status TEXT,
  ADD COLUMN IF NOT EXISTS investigation_flag BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS settled_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS settled_by UUID REFERENCES profiles(id) ON DELETE SET NULL;

-- 2. Extend job_confirmations for handover-specific replay prevention
ALTER TABLE job_confirmations
  ADD COLUMN IF NOT EXISTS handover_type TEXT NOT NULL DEFAULT 'ISSUE_HANDOVER'
    CHECK (handover_type IN ('ISSUE_HANDOVER', 'INTERMEDIATE_HANDOVER', 'RETURN_HANDOVER')),
  ADD COLUMN IF NOT EXISTS handover_ref TEXT NOT NULL DEFAULT 'ISSUE';

CREATE UNIQUE INDEX IF NOT EXISTS idx_job_confirmations_unique_party_handover
  ON job_confirmations (job_card_id, handover_ref, party_role);

-- 3. Per-user PIN credentials (hashed with PBKDF2-HMAC-SHA256, never plaintext)
CREATE TABLE IF NOT EXISTS user_pins (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  pin_salt TEXT NOT NULL,
  pin_hash TEXT NOT NULL,
  failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, user_id)
);

ALTER TABLE user_pins ENABLE ROW LEVEL SECURITY;
CREATE POLICY user_pins_tenant ON user_pins
  FOR ALL USING (is_store_member(store_id) AND user_id = auth.uid())
  WITH CHECK (is_store_member(store_id) AND user_id = auth.uid());

-- 4. Performance & query indexes
CREATE INDEX IF NOT EXISTS idx_karigar_jobs_status ON karigar_job_cards(store_id, status);
CREATE INDEX IF NOT EXISTS idx_material_events_job ON material_events(job_card_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_job_confirmations_job ON job_confirmations(job_card_id, handover_ref, party_role);

-- 5. Append-only protections on audit & event tables
CREATE OR REPLACE FUNCTION prevent_append_only_mutation()
RETURNS TRIGGER AS $$
BEGIN
  RAISE EXCEPTION '% is append-only: % is prohibited', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_job_card_events_append_only ON job_card_events;
CREATE TRIGGER trg_job_card_events_append_only
  BEFORE UPDATE OR DELETE ON job_card_events
  FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();

DROP TRIGGER IF EXISTS trg_material_events_append_only ON material_events;
CREATE TRIGGER trg_material_events_append_only
  BEFORE UPDATE OR DELETE ON material_events
  FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();

DROP TRIGGER IF EXISTS trg_ledger_entries_append_only ON ledger_entries;
CREATE TRIGGER trg_ledger_entries_append_only
  BEFORE UPDATE OR DELETE ON ledger_entries
  FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation();
