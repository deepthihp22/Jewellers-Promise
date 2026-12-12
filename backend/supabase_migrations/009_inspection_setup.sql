-- Migration 009: Three-Lock Inspection Setup Documents & Configuration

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

CREATE INDEX IF NOT EXISTS idx_dt_documents_store_job
  ON digital_twin_documents (store_id, job_id, document_kind, created_at DESC);

ALTER TABLE IF EXISTS digital_twin_documents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS dt_documents_store_isolation ON digital_twin_documents;
CREATE POLICY dt_documents_store_isolation ON digital_twin_documents
  USING (store_id::text = COALESCE(auth.jwt() -> 'app_metadata' ->> 'store_id', auth.jwt() ->> 'store_id'));

ALTER TABLE IF EXISTS digital_twin_inspections
  ADD COLUMN IF NOT EXISTS setup_config_json TEXT;
