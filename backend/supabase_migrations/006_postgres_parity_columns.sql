-- ============================================================================
-- JEWELERS PROMISE — Migration 006: SQLite/PostgreSQL Schema Parity Columns
-- ============================================================================

ALTER TABLE inventory_items
  ADD COLUMN IF NOT EXISTS location TEXT DEFAULT 'Main Vault',
  ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE transactions
  ADD COLUMN IF NOT EXISTS customer_display_name TEXT,
  ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT FALSE;
