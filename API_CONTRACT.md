# API CONTRACT — Jewellers Promise (`/api/v1`)

**Base URL (Local Dev)**: `http://localhost:8000/api/v1`  
**Content-Type**: `application/json`  
**Auth Header**: `Authorization: Bearer <jwt>` (required for all store-scoped endpoints; omitted only on `/health`, `/auth/demo-login`, and public `/verify/{token}`).

---

## 1. Standard Response & Error Format

### Success Envelope
All endpoints return structured JSON directly or wrapped consistently:
- Resource / Action responses return the resource object or summary object with HTTP `200` / `201`.
- List responses return `{ "items": [...], "total": <int>, "demo_data_included": <bool> }`.

### Error Format (FastAPI Standard + Code)
```json
{
  "detail": "Human-readable error message",
  "error_code": "VALIDATION_ERROR | UNAUTHORIZED | FORBIDDEN | NOT_FOUND | CONFLICT | RATE_LIMITED | CONFIGURATION_REQUIRED"
}
```

---

## 2. Health & Authentication

### `GET /api/v1/health` (Public)
Returns service status, DB mode (`sqlite` | `supabase`), and integration readiness flags (`lyzr_configured`, `gemini_configured`, `demo_mode`).

### `POST /api/v1/auth/demo-login` (Public when `DEMO_MODE=true`)
- **Request**: `{ "email": "meena@jewellerspromise.demo", "role": "owner", "store_id": "..." }` (allowed roles: `owner`, `manager`, `staff`, `karigar`, `customer`, `auditor`).
- **Response (`200`)**: `{ "access_token": "<jwt>", "token_type": "bearer", "principal": { "user_id": "...", "email": "...", "full_name": "...", "store_id": "...", "role": "owner", "auth_mode": "DEMO_SIGNED_TOKEN" } }`

### `GET /api/v1/auth/me` (Authenticated)
- **Response (`200`)**: Current `AuthPrincipal` derived strictly from the verified JWT.

---

## 3. Gold Rates (`/rates`)

### `GET /api/v1/rates` (Authenticated)
- **Response (`200`)**: `{ "items": [GoldRateRecord], "is_demo": true }`

### `POST /api/v1/rates/manual` (`owner`, `manager`)
- **Request**: `{ "purity_karat": "22K", "rate_per_gram": "7200.00", "override_reason": "Morning MCX desk rate" }`
- **Response (`201`)**: `GoldRateRecord` (`status: "MANUAL"`).

---

## 4. Module A — Gold Exchange (`/exchange`)

### `POST /api/v1/exchange/quote` (Authenticated)
Authoritative `Decimal` calculation using `old_gold_valuation.py` (and optional `billing.py` if paired with new jewellery).
- **Request**:
```json
{
  "gross_weight": "10.0000",
  "weight_unit": "g",
  "stone_weight": "0.4000",
  "other_non_gold_weight": "0.0000",
  "tested_purity_value": "0.916",
  "tested_purity_format": "FRACTION",
  "hallmark_claimed_karat": "22K",
  "applicable_rate_per_gram": "7850.00",
  "rate_status": "DEMO",
  "deductions": [
    {
      "label": "Melting & assay loss",
      "deduction_type": "MELTING",
      "percentage_of_gold_value": "2.00",
      "disclosed_to_customer": true,
      "reason": "Standard crucible melting allowance"
    }
  ],
  "other_disclosed_charges_inr": "0.00"
}
```
- **Response (`200`)**: Full `OldGoldValuationResult` with `gross_weight_g`, `net_gold_weight_g`, `fine_gold_content_g`, `indicative_gold_value_inr`, itemized `deductions`, `deductions_total_inr`, `net_exchange_value_inr`, and `calculation_steps[]`.

### `POST /api/v1/exchange/transactions` (`owner`, `manager`, `staff`)
Persists the transaction, `transaction_items`, `valuation_breakdowns`, `deductions`, signs an Ed25519 `certificate`, creates a `transaction_sessions` QR token, and appends a `ledger_entries` record.
- **Request**: Quote payload + `{ "customer_display_name": "Anita R.", "item_description": "Old gold chain", "notes": "..." }`
- **Response (`201`)**:
```json
{
  "transaction": { "id": "...", "transaction_code": "TXN-...", "status": "FINALIZED", "net_settlement_inr": "67638.75", "created_at": "..." },
  "breakdown": { "...": "..." },
  "certificate": { "certificate_code": "CERT-...", "payload_sha256": "...", "signing_key_id": "jp-ed25519-v1" },
  "qr_verification": { "verification_token": "<opaque-token>", "verification_url": "http://localhost:3000/verify/<opaque-token>", "expires_at": "..." }
}
```

### `GET /api/v1/exchange/transactions` & `GET /api/v1/exchange/transactions/{id}` (Authenticated, store-scoped)
Retrieves saved transactions and full itemized breakdowns.

---

## 5. Module B — Karigar Job Work (`/jobs`)

### `POST /api/v1/jobs` (`owner`, `manager`, `staff`)
- **Request**: `{ "karigar_name": "Murugan S.", "karigar_id": null, "design_name": "Floral pendant · 22K", "purity_karat": "22K", "quantity": 1, "issued_gold_g": "20.0000", "expected_min_g": "18.2000", "expected_max_g": "18.8000", "wastage_allowance_g": "0.5000", "labour_rate_inr": "1200.00", "due_date": "2026-12-10" }`
- **Response (`201`)**: `KarigarJobCard` (`status: "DRAFT"` or `"AWAITING_CONFIRMATION"`).

### `GET /api/v1/jobs` & `GET /api/v1/jobs/{id}` (Authenticated; `karigar` sees assigned jobs)
Returns job card(s), reconciliation summary, and `events[]`.

### `POST /api/v1/jobs/{id}/handover-confirm` (`owner`, `manager`, `staff`, `karigar`)
Transitions `DRAFT / AWAITING_CONFIRMATION → ISSUED` (or `IN_PROGRESS`), logs event, appends ledger record.

### `POST /api/v1/jobs/{id}/return` (`owner`, `manager`, `staff`, `karigar`)
Records `returned_piece_g`, `recovered_scrap_g`, `documented_process_loss_g`, runs `mass_conservation.py`, transitions to `RETURNED` or `RECONCILIATION`, and returns neutral signed variance (`unexplained_difference_g`, `investigation_flagged`, `neutral_note`).

### `POST /api/v1/jobs/{id}/settle` (`owner`, `manager`, `karigar`)
- **Request**: `{ "resolution": "SETTLED | DISPUTED", "note": "..." }`
- **Response (`200`)**: Updated `KarigarJobCard` + ledger entry.

---

## 6. Module C — Inventory (`/inventory`)

### `GET /api/v1/inventory` (Authenticated)
Query params: `search`, `status`, `karat`, `category`.

### `POST /api/v1/inventory` (`owner`, `manager`, `staff`)
Creates item, runs `huid.py` syntax validation (never claims external verification), and logs initial `inventory_status_history`.

### `PATCH /api/v1/inventory/{id}/status` (`owner`, `manager`, `staff`)
- **Request**: `{ "lifecycle_status": "AT_KARIGAR", "note": "Assigned to JOB-0248" }`
- Validates via `validate_lifecycle_transition()`, updates status, appends history + ledger record.

---

## 7. Module D — Digital Ledger (`/ledger`)

### `GET /api/v1/ledger/records` (Authenticated, store-scoped)
Returns ordered `ledger_entries` with `sequence_no`, `event_type`, `actor_id`, `actor_role`, `payload_sha256`, `previous_hash`, `record_hash`, `signature_b64`, `signing_key_id`, `created_at`.

### `POST /api/v1/ledger/records` (`owner`, `manager`, `staff`)
Appends a manual/audit ledger event signed server-side.

### `GET /api/v1/ledger/verify` (Authenticated)
Recomputes canonical SHA-256 chain and Ed25519 signatures for all store records.
- **Response (`200`)**: `{ "valid": true, "total_records": 14, "broken_sequence": null, "reason": "All records verified.", "disclaimer": "Hash chaining detects unauthorized modifications; it is not a distributed blockchain." }`

---

## 8. Module E — QR Receipt Verification (`/verify`)

### `GET /api/v1/verify/{token}` (Public, rate-limited)
Hashes `token` → looks up `transaction_sessions` → verifies `certificates` SHA-256 + Ed25519 signature.
- **Response (`200`)**:
```json
{
  "status": "VALID",
  "certificate_code": "CERT-...",
  "store_name": "Meena Jewellers",
  "issued_at": "...",
  "transaction_code": "TXN-...",
  "summary": {
    "gross_weight_g": "10.0000",
    "net_gold_weight_g": "9.6000",
    "tested_purity_fraction": "0.9160",
    "deductions_total_inr": "1380.42",
    "net_settlement_inr": "67638.75"
  },
  "cryptographic_proof": {
    "hash_matches": true,
    "signature_valid": true,
    "signing_key_id": "jp-ed25519-v1",
    "security_meaning": "..."
  }
}
```
*(No customer phone or private PII is returned on the public endpoint.)*

---

## 9. Module F — AI Business Assistant (`/assistant`)

### `POST /api/v1/assistant/chat` (Authenticated)
- **Request**: `{ "question": "Explain why 1380 INR was deducted", "language": "en", "transaction_id": "...", "job_id": null }` (`language`: `"en"` | `"kn"`).
- **Response (`200`)** when configured: `{ "status": "OK", "provider": "LYZR_CLOUD | GEMINI_CLOUD", "answer": "...", "grounded_records": ["TXN-..."], "disclaimer": "AI explanation only; authoritative totals are computed deterministically." }`
- **Response (`200`)** when credentials missing: `{ "status": "CONFIGURATION_REQUIRED", "provider": "NONE", "answer": "AI assistant is not configured on this server. Set LYZR_API_KEY or GEMINI_API_KEY.", "grounded_records": [] }`

---

## 10. Module G — Dashboard & Analytics (`/dashboard`)

### `GET /api/v1/dashboard/summary` (Authenticated)
Computes live totals from persisted DB records for the authenticated `store_id`:
- `total_gold_exchanged_g`, `total_exchange_value_inr`, `transaction_count`, `active_job_cards`, `pending_reconciliations`, `inventory_counts`, `recent_activity[]`, `monthly_trend[]`, and `demo_data_present: bool`.
