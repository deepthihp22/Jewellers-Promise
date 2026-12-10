# DATABASE SCHEMA — Jewellers Promise

## 1. Persistence Strategy
- **Local Development**: SQLite (`backend/data/jewellers_promise.db`) managed by `backend/app/db/sqlite.py`.
- **Production / Cloud Path**: PostgreSQL / Supabase via `backend/supabase_migrations/`.
- **Rule**: Both schemas share identical table names, primary/foreign keys, enum `CHECK` constraints, and store-level tenant isolation (`store_id`). Demo seed data is tagged with `is_demo = 1 / TRUE` and kept strictly separate from user-created records.

## 2. Core Tables (from `001_initial_schema.sql`)
1. `profiles` (`id` PK, `email` UNIQUE, `full_name`, `phone`, `preferred_language` `en|kn|hi|ta`)
2. `stores` (`id` PK, `name`, `legal_name`, `gstin`, `bis_registration_no`, `city`, `state`, `is_demo`)
3. `store_members` (`id` PK, `store_id` FK, `user_id` FK, `role` `owner|manager|staff|karigar|customer|auditor`, `is_active`, UNIQUE `(store_id, user_id)`)
4. `customers` (`id` PK, `store_id` FK, `display_name`, `phone_masked`, `preferred_language`)
5. `inventory_items` (`id` PK, `store_id` FK, `sku`, `name`, `category`, `metal_type`, `purity_karat`, `purity_fineness`, `gross_weight_g`, `stone_weight_g`, `net_weight_g`, `huid`, `huid_status`, `supplier`, `purchase_cost_inr`, `lifecycle_status`, UNIQUE `(store_id, sku)`)
6. `inventory_status_history` (`id` PK, `store_id` FK, `inventory_item_id` FK, `from_status`, `to_status`, `note`, `changed_by`)
7. `gold_rates` (`id` PK, `store_id` FK, `purity_karat`, `rate_per_gram`, `provider`, `status` `LIVE|CACHED|MANUAL|DEMO`, `effective_at`, `expires_at`, `override_reason`)
8. `transactions` (`id` PK, `store_id` FK, `customer_id` FK, `transaction_code`, `transaction_type`, `status`, `gross_payable_inr`, `gst_total_inr`, `exchange_credit_inr`, `net_settlement_inr`, UNIQUE `(store_id, transaction_code)`)
9. `transaction_items` (`id` PK, `store_id` FK, `transaction_id` FK, `inventory_item_id` FK, `item_role`, `description`, `gross_weight_g`, `stone_weight_g`, `non_gold_weight_g`, `net_weight_g`, `tested_purity_fraction`, `hallmark_karat`, `huid`, `gold_rate_per_gram`)
10. `valuation_breakdowns` (`id` PK, `store_id` FK, `transaction_id` FK, `breakdown_kind`, `gross_weight_g`, `removed_non_gold_g`, `net_gold_weight_g`, `tested_purity_fraction`, `fine_gold_content_g`, `applicable_rate_per_gram`, `indicative_gold_value_inr`, `making_charges_inr`, `other_charges_inr`, `deductions_total_inr`, `taxable_value_inr`, `cgst_inr`, `sgst_inr`, `igst_inr`, `exchange_credit_inr`, `final_amount_inr`, `calculation_metadata`)
11. `deductions` (`id` PK, `store_id` FK, `transaction_id` FK, `label`, `deduction_type`, `amount_inr`, `percentage_equivalent`, `disclosed_to_customer`, `reason`)
12. `evidence_records`, `13. transaction_sessions` (`token_hash` UNIQUE, `status` `ACTIVE|EXPIRED|REVOKED`, `expires_at`), `14. fairness_audits`, `15. compliance_checks`, `16. signing_keys_metadata`, `17. certificates` (`certificate_code` UNIQUE, `canonical_payload`, `payload_sha256`, `signature_b64`, `signing_key_id` FK), `18. audit_logs`, `19. buyback_quotes`, `20. agent_interactions`.

## 3. Additional Required Tables (Migration `002_karigar_and_ledger.sql`)

### 21. `karigar_job_cards` (Module B)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | TEXT / UUID | PK |
| `store_id` | TEXT / UUID | FK → `stores(id)`, NOT NULL |
| `job_code` | TEXT | NOT NULL, UNIQUE `(store_id, job_code)` (e.g., `JOB-0248`) |
| `karigar_user_id` | TEXT / UUID | Nullable FK → `profiles(id)` |
| `karigar_name` | TEXT | NOT NULL |
| `design_name` | TEXT | NOT NULL |
| `purity_karat` | TEXT | `24K|22K|18K|14K|9K` |
| `quantity` | INTEGER | `> 0`, DEFAULT 1 |
| `issued_gold_g` | NUMERIC(12,4) | `> 0` |
| `expected_min_g` | NUMERIC(12,4) | `>= 0` |
| `expected_max_g` | NUMERIC(12,4) | `>= expected_min_g` |
| `wastage_allowance_g` | NUMERIC(12,4) | `>= 0`, DEFAULT 0 |
| `labour_rate_inr` | NUMERIC(14,2) | `>= 0`, DEFAULT 0 |
| `returned_piece_g` | NUMERIC(12,4) | Nullable |
| `recovered_scrap_g` | NUMERIC(12,4) | Nullable |
| `documented_process_loss_g` | NUMERIC(12,4) | Nullable |
| `signed_variance_g` | NUMERIC(12,4) | Nullable (`issued - accounted`) |
| `status` | TEXT | `DRAFT|AWAITING_CONFIRMATION|ISSUED|IN_PROGRESS|RETURNED|RECONCILIATION|SETTLED|DISPUTED` |
| `due_date` | TEXT | ISO date |
| `handover_confirmed_at` | TEXT | Nullable ISO timestamp |
| `return_confirmed_at` | TEXT | Nullable ISO timestamp |
| `settlement_note` | TEXT | Nullable |
| `is_demo` | BOOLEAN | DEFAULT FALSE |
| `created_at` / `updated_at` | TEXT / TIMESTAMPTZ | NOT NULL |

### 22. `job_card_events` (Module B History)
- `id` PK, `store_id` FK, `job_card_id` FK → `karigar_job_cards(id)`, `event_type`, `from_status`, `to_status`, `actor_id`, `actor_role`, `payload_json`, `note`, `created_at`.

### 23. `ledger_entries` (Module D Hash Chain)
- `id` PK, `store_id` FK, `sequence_no` INTEGER NOT NULL, `event_type` TEXT NOT NULL, `entity_type` TEXT NOT NULL, `entity_id` TEXT NOT NULL, `actor_id` TEXT, `actor_role` TEXT, `description` TEXT NOT NULL, `canonical_payload` TEXT NOT NULL, `payload_sha256` TEXT NOT NULL, `previous_hash` TEXT NOT NULL, `record_hash` TEXT NOT NULL, `signature_b64` TEXT NOT NULL, `signing_key_id` TEXT NOT NULL, `created_at` TEXT NOT NULL, UNIQUE `(store_id, sequence_no)`.

### 24. `idempotency_keys` (Financial & Ledger Mutation Safety)
- `id` PK, `store_id` FK, `idempotency_key` TEXT NOT NULL, `endpoint` TEXT NOT NULL, `request_sha256` TEXT NOT NULL, `response_status` INTEGER NOT NULL, `response_body` TEXT/JSONB NOT NULL, `created_at`, UNIQUE `(store_id, endpoint, idempotency_key)`.

## 4. Extended Domain Tables (Migration `003_extended_entities.sql`)
- `job_confirmations`: Both-party PIN acknowledgement (`pin_salt`, `pin_hash`, `terms_hash`, `failed_attempts`, `locked_until`, `confirmed_at`).
- `material_events`: Fine-gold `ISSUE`/`RETURN`/`SCRAP`/`LOSS` events (`alloy_weight_g`, `purity_fraction`, `fine_gold_g`, `measurement_source`, `evidence_asset_id`).
- `tolerance_profiles`: Craft-specific shape/volume/fine-gold tolerances and measurement uncertainty.
- `design_assets`: CAD/PDF/image uploads with SHA-256 and private storage path.
- `inspection_runs`: Three-Lock inspection runs (`algorithm_version`, `source_kind`, `input_hashes`, `result_payload`, `overall_status`).
- `evidence_assets`: Unified evidence storage with SHA-256, `capture_type`, `measurement_source`, `extracted_fields`, `confirmed`.
- `audit_reports`: Deterministic explainer & audit reports (`explainer_id`, `input_hash`, `policy_version`, `provider='DETERMINISTIC_EXPLAINER'`, `output_json`).
- `ledger_checkpoints`: Signed chain-head checkpoints (`sequence_no`, `record_hash`, `signature_b64`, `signing_key_id`).

## 5. Phase 2 Karigar Hardening (Migration `004_karigar_phase2_hardening.sql`)
- Extends `karigar_job_cards` with `inventory_item_id`, `issued_purity_fraction`, `issued_fine_gold_g`, `returned_purity_fraction`, `recovered_scrap_purity_fraction`, `gold_rate_per_gram_inr`, `tolerance_g`, `reconciliation_json`, `reconciliation_status`, `investigation_flag`, `settled_at`, `settled_by`.
- Extends `job_confirmations` with `handover_type`, `handover_ref`, and `UNIQUE (job_card_id, handover_ref, party_role)` for replay prevention.
- Adds `user_pins` (`pin_salt`, `pin_hash`, `failed_attempts`, `locked_until`) for PBKDF2-HMAC-SHA256 PIN verification.
- Enforces **append-only triggers** (`BEFORE UPDATE` / `BEFORE DELETE`) on `job_card_events`, `material_events`, and `ledger_entries` in both SQLite and PostgreSQL.
