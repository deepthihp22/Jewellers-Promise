-- ============================================================================
-- JEWELERS PROMISE — Migration 002: Karigar Job Cards, Ledger Entries, Idempotency & RBAC
-- ============================================================================

-- Expand RBAC roles on store_members (DEC-007)
ALTER TABLE store_members DROP CONSTRAINT IF EXISTS store_members_role_check;
ALTER TABLE store_members
  ADD CONSTRAINT store_members_role_check
  CHECK (role IN ('owner', 'manager', 'staff', 'karigar', 'customer', 'auditor'));

-- 21. karigar_job_cards (Module B)
CREATE TABLE IF NOT EXISTS karigar_job_cards (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_code TEXT NOT NULL,
  karigar_user_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  karigar_name TEXT NOT NULL,
  design_name TEXT NOT NULL,
  purity_karat TEXT NOT NULL CHECK (purity_karat IN ('24K', '22K', '18K', '14K', '9K')),
  quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
  issued_gold_g NUMERIC(12, 4) NOT NULL CHECK (issued_gold_g > 0),
  expected_min_g NUMERIC(12, 4) NOT NULL CHECK (expected_min_g >= 0),
  expected_max_g NUMERIC(12, 4) NOT NULL CHECK (expected_max_g >= expected_min_g),
  wastage_allowance_g NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (wastage_allowance_g >= 0),
  labour_rate_inr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (labour_rate_inr >= 0),
  returned_piece_g NUMERIC(12, 4),
  recovered_scrap_g NUMERIC(12, 4),
  documented_process_loss_g NUMERIC(12, 4),
  signed_variance_g NUMERIC(12, 4),
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
    status IN ('DRAFT', 'AWAITING_CONFIRMATION', 'ISSUED', 'IN_PROGRESS', 'RETURNED', 'RECONCILIATION', 'SETTLED', 'DISPUTED')
  ),
  due_date TEXT,
  handover_confirmed_at TIMESTAMPTZ,
  return_confirmed_at TIMESTAMPTZ,
  settlement_note TEXT,
  is_demo BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, job_code)
);

CREATE TRIGGER trg_karigar_jobs_updated
  BEFORE UPDATE ON karigar_job_cards
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 22. job_card_events
CREATE TABLE IF NOT EXISTS job_card_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  job_card_id UUID NOT NULL REFERENCES karigar_job_cards(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  from_status TEXT,
  to_status TEXT NOT NULL,
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  actor_role TEXT,
  payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 23. ledger_entries (Module D Tamper-Evident Hash Chain)
CREATE TABLE IF NOT EXISTS ledger_entries (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  sequence_no INTEGER NOT NULL,
  event_type TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
  actor_role TEXT,
  description TEXT NOT NULL,
  canonical_payload TEXT NOT NULL,
  payload_sha256 TEXT NOT NULL,
  previous_hash TEXT NOT NULL,
  record_hash TEXT NOT NULL,
  signature_b64 TEXT NOT NULL,
  signing_key_id TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, sequence_no)
);

-- 24. idempotency_keys (Financial & Ledger Mutation Safety)
CREATE TABLE IF NOT EXISTS idempotency_keys (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
  idempotency_key TEXT NOT NULL,
  endpoint TEXT NOT NULL,
  request_sha256 TEXT NOT NULL,
  response_status INTEGER NOT NULL,
  response_body JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (store_id, endpoint, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_karigar_jobs_store ON karigar_job_cards(store_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_job_events_card ON job_card_events(job_card_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ledger_store_seq ON ledger_entries(store_id, sequence_no ASC);

-- Row Level Security
ALTER TABLE karigar_job_cards ENABLE ROW LEVEL SECURITY;
ALTER TABLE job_card_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ledger_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY;

CREATE POLICY karigar_jobs_tenant ON karigar_job_cards
  FOR ALL USING (
    is_store_member(store_id)
    AND (
      NOT EXISTS (
        SELECT 1 FROM store_members sm
        WHERE sm.store_id = karigar_job_cards.store_id
          AND sm.user_id = auth.uid()
          AND sm.role = 'karigar'
      )
      OR karigar_user_id = auth.uid()
    )
  )
  WITH CHECK (is_store_member(store_id));

CREATE POLICY job_events_tenant ON job_card_events
  FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));

CREATE POLICY ledger_entries_tenant ON ledger_entries
  FOR SELECT USING (is_store_member(store_id));

CREATE POLICY ledger_entries_insert ON ledger_entries
  FOR INSERT WITH CHECK (is_store_member(store_id));

CREATE POLICY idempotency_keys_tenant ON idempotency_keys
  FOR ALL USING (is_store_member(store_id)) WITH CHECK (is_store_member(store_id));
