# TolaTwin / Jewellers Promise â€” Phase 9 Frontend Integration Reference

**Backend Status:** Frozen (59 passed, 0 failed, 2 skipped for live PostgreSQL in SQLite-verified test suite).
**Base URL:** `NEXT_PUBLIC_API_URL` (default `http://localhost:8000/api/v1`).
**Operational URLs (root, no `/api/v1` prefix):** `GET /health`, `GET /ready`, `GET /version`, `GET /metrics`. Also `GET /api/v1/health`.
**CORS:** Server `ALLOWED_ORIGINS` defaults to `http://localhost:3000,http://127.0.0.1:3000`.
**Numeric Precision:** All monetary (`*_inr`) and weight (`*_g`, `purity_fineness`, `tested_purity_fraction`) values are serialized as Decimal stringsâ€”treat them as strings/Decimal display values; never perform authoritative gold or tax math in JavaScript.

---

## 1. Module-by-Module API Reference

### 1.1 Authentication
- **`POST /api/v1/auth/demo-login`** â€” *Public when `DEMO_MODE=true`; `403` when `false`.*
  - **Request:** `{ email (min 3), role ("owner"|"manager"|"staff"|"karigar"|"customer"|"auditor"), store_id?, full_name? }`
  - **Response (`200`):** `{ access_token, token_type: "bearer", principal: { user_id, email, full_name, store_id, role, auth_mode } }`
- **`GET /api/v1/auth/me`** â€” *Bearer, all 6 roles.*
  - **Response (`200`):** `{ user_id, email, full_name, store_id, role, auth_mode }`
- **`POST /api/v1/auth/pin`** â€” *Bearer, all 6 roles.*
  - **Request:** `{ pin (4â€“8 numeric digits) }`
  - **Response (`204`):** Empty body.

### 1.2 Dashboard
- **`GET /api/v1/dashboard/summary`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.*
  - **Response (`200`):** Store-scoped operational summary object.

### 1.3 Gold Rates & Exchange
- **`GET /api/v1/rates`** â€” *Bearer: all 6 roles.*
  - **Response (`200`):** `{ items: GoldRateRecord[], is_demo: bool }`
- **`POST /api/v1/rates/manual`** â€” *Bearer: `owner`, `manager`.*
  - **Request:** `{ purity_karat ("24K"|"22K"|"18K"|"14K"|"9K"), rate_per_gram (>0), override_reason (3â€“300 chars) }`
  - **Response (`201`):** `GoldRateRecord`
- **`POST /api/v1/exchange/quote`** â€” *Bearer: all 6 roles.*
  - **Request:** `OldGoldValuationInput` + optional `paired_new_jewellery` (`description`, `gold_weight_g`, `purity_karat`, `applicable_rate_per_gram`, `rate_status`, `making_charge_type`, `making_charge_value`, `other_disclosed_charges_inr`, `supply_scope`, `billing_mode`, `original_purchase_cost_for_margin_inr?`).
  - **Response (`200`):** Valuation breakdown fields + `paired_billing` (object or `null`).
- **`POST /api/v1/exchange/transactions`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Required Headers:** `Authorization: Bearer <token>`, **`Idempotency-Key: <unique-key>`**.
  - **Request:** `ExchangeQuoteRequest` + `{ customer_display_name, item_description, notes? }`.
  - **Response (`201`):** `{ transaction, breakdown, paired_billing, certificate, qr_verification, ledger_stub_reason }`.
- **`GET /api/v1/exchange/transactions`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.*
  - **Response (`200`):** `{ items, total, demo_data_included }`.
- **`GET /api/v1/exchange/transactions/{transaction_id}`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.*
  - **Response (`200`):** Transaction object (`404` if not found in store).

### 1.4 Inventory
- **`GET /api/v1/inventory`** â€” *Bearer: all 6 roles.*
  - **Query:** `search?`, `status?`, `karat?`, `category?`
  - **Response (`200`):** `{ items, total, demo_data_included }`
- **`POST /api/v1/inventory`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Request:** `{ sku, name, category, metal_type ("GOLD"|"SILVER"|"PLATINUM"), purity_karat, purity_fineness?, gross_weight_g (>0), stone_weight_g (< gross), huid? (6 uppercase alphanumeric), supplier?, purchase_cost_inr?, location?, lifecycle_status? }`
  - **Response (`201`):** **`{ item, huid_check }`** *(Note: wrapped, unlike `PATCH`)*; `409` on duplicate SKU/HUID; `422` on invalid HUID syntax.
- **`PATCH /api/v1/inventory/{item_id}/status`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Request:** `{ lifecycle_status ("IN_STOCK"|"AT_KARIGAR"|"UNDER_REPAIR"|"SOLD"|"MELTED"), note? }`
  - **Response (`200`):** Updated inventory item object (`400` on invalid transition, `404` if missing).

### 1.5 Karigar Job Work
- **`POST /api/v1/jobs`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Request:** `{ karigar_name, karigar_user_id?, inventory_item_id?, design_name, purity_karat, issued_purity_fraction?, quantity (1â€“500), issued_gold_g (>0), expected_min_g?, expected_max_g?, wastage_allowance_g?, labour_rate_inr?, gold_rate_per_gram_inr?, tolerance_g?, due_date?, request_confirmation? }`
  - **Response (`201`):** Job card object.
- **`GET /api/v1/jobs`** â€” *Bearer: all 6 roles (`karigar` sees own `user_id` jobs only).*
  - **Query:** `status?`, `search?`, `limit (1..200, default 50)`, `offset (>=0, default 0)`
  - **Response (`200`):** `{ items, total, limit, offset, demo_data_included }`
- **`GET /api/v1/jobs/{job_id}`** â€” *Bearer: all 6 roles (`karigar` own jobs only).*
  - **Response (`200`):** Job card object (`403`/`404`).
- **`POST /api/v1/jobs/{job_id}/request-confirmation`** â€” *Bearer: `owner`, `manager`, `staff`.* Request: `{ note? }`.
- **`POST /api/v1/jobs/{job_id}/confirmations`** & **`/handover-confirm`** â€” *Bearer: `owner`, `manager`, `staff`, `karigar`.* Request: `{ pin, handover_type?, handover_ref?, note? }`. (`401`/`423` on PIN failure/lockout).
- **`POST /api/v1/jobs/{job_id}/intermediate-handover`** â€” *Bearer: `owner`, `manager`, `staff`, `karigar`.* Request: `{ stage_name, alloy_weight_g?, purity_fraction?, note? }`.
- **`POST /api/v1/jobs/{job_id}/return`** â€” *Bearer: `owner`, `manager`, `staff`, `karigar`.* Request: `{ returned_piece_g, returned_purity_fraction?, recovered_scrap_g?, recovered_scrap_purity_fraction?, documented_process_loss_g?, measurement_source?, note? }`.
- **`POST /api/v1/jobs/{job_id}/reconcile`** â€” *Bearer: `owner`, `manager`, `staff`, `karigar`.* Request: `{ gold_rate_per_gram_inr?, tolerance_g?, note? }`.
- **`POST /api/v1/jobs/{job_id}/settle`** â€” *Bearer: `owner`, `manager`, `karigar`.* Request: `{ resolution ("SETTLED"|"DISPUTED"), note? }`.
- **`POST /api/v1/jobs/{job_id}/dispute`** â€” *Bearer: `owner`, `manager`, `karigar`.* Request: `{ note? }`.

### 1.6 Customers
- **`POST /api/v1/customers`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Request:** `{ display_name, phone?, preferred_language ("en"|"kn"|"hi"|"ta") }`
  - **Response (`201`):** `{ id, store_id, display_name, phone_masked, preferred_language, created_at, updated_at }` *(raw phone is never stored or returned)*.
- **`GET /api/v1/customers`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Query: `search?`. Response: `{ items, total, demo_data_included }`.
- **`GET /api/v1/customers/{customer_id}`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Response: Customer object (`404`).
- **`PATCH /api/v1/customers/{customer_id}`** â€” *Bearer: `owner`, `manager`, `staff`.* Request: `{ display_name?, phone?, preferred_language? }`. Response: Updated customer (`404`).

### 1.7 Orders
- **`POST /api/v1/orders`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Request:** `{ customer_id, title, metal_type?, purity_karat?, estimated_weight_g (>0), wastage_allowance_g?, quoted_rate_per_gram_inr (>0), inventory_item_id?, karigar_job_card_id?, due_date?, notes?, confirm_immediately? }`
  - **Response (`201`):** Order object (`404` if referenced customer/item/job missing).
- **`GET /api/v1/orders`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Query: `status?`, `customer_id?`, `search?`. Response: `{ items, total, demo_data_included }`.
- **`GET /api/v1/orders/{order_id}`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Response: Order object (`404`).
- **`PATCH /api/v1/orders/{order_id}`** â€” *Bearer: `owner`, `manager`, `staff`.* Request: `{ status? ("CONFIRMED"|"IN_PRODUCTION"|"READY"|"COMPLETED"|"CANCELLED"), karigar_job_card_id?, inventory_item_id?, due_date?, notes?, note? }`. Response: Updated order (`409` on invalid transition).

### 1.8 Billing & Payments
- **`POST /api/v1/billing/invoices`** â€” *Bearer: `owner`, `manager`, `staff` (`discount_inr > 0` requires `owner` or `manager`; `staff` gets `403`).*
  - **Request:** `{ customer_id, order_id?, supply_scope ("INTRA_STATE"|"INTER_STATE"), billing_mode ("STANDARD_NEW_JEWELLERY"|"SECOND_HAND_MARGIN_RULE_32_5"), items (1â€“50 line items), discount_inr?, exchange_credit_inr?, notes? }`
  - **Response (`201`):** Invoice object with `subtotal_inr`, `discount_inr`, `taxable_value_inr`, `cgst_inr`, `sgst_inr`, `igst_inr`, `gst_total_inr`, `gross_total_inr`, `exchange_credit_inr`, `net_payable_inr`, `paid_amount_inr`, `refunded_amount_inr`, `outstanding_balance_inr`, `status`, `items`, `payments`.
- **`GET /api/v1/billing/invoices`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Query: `customer_id?`, `status?`. Response: `{ items, total, demo_data_included }`.
- **`GET /api/v1/billing/invoices/{invoice_id}`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Response: Invoice object (`404`).
- **`POST /api/v1/billing/invoices/{invoice_id}/payments`** â€” *Bearer: `owner`, `manager`, `staff`.*
  - **Required Headers:** `Authorization: Bearer <token>`, **`Idempotency-Key: <unique-key>`**.
  - **Request:** `{ payment_method ("CASH"|"UPI_RECORDED"|"CARD_RECORDED"|"BANK_TRANSFER"|"CHEQUE"|"EXCHANGE_CREDIT"), amount_inr (>0), reference_note? }`
  - **Response (`201`):** Updated invoice object (`400` missing key, `409` cancelled/paid/refunded or key conflict, `422` > outstanding).
- **`POST /api/v1/billing/invoices/{invoice_id}/refunds`** â€” *Bearer: `owner`, `manager`.*
  - **Required Headers:** `Authorization: Bearer <token>`, **`Idempotency-Key: <unique-key>`**.
  - **Request:** `{ payment_method?, amount_inr (>0), reason (3â€“300 chars) }`
  - **Response (`201`):** Updated invoice object (`400` missing key, `409` key conflict, `422` > net refundable paid amount).

### 1.9 Ledger & QR Verification
- **`GET /api/v1/ledger/records`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Query: `limit (1..500, default 100)`, `offset (>=0)`. Response: `{ items, total, limit, offset, demo_data_included }`.
- **`POST /api/v1/ledger/records`** â€” *Bearer: `owner`, `manager` ONLY (`staff` and `auditor` receive `403`).* Request: `{ event_type, entity_type, entity_id, description, payload }`. Response (`201`): Ledger entry.
- **`GET /api/v1/ledger/verify`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Response: Chain verification object (`{ valid, ... }`).
- **`POST /api/v1/ledger/checkpoints`** â€” *Bearer: `owner`, `manager`, `auditor`.* Response (`201`): Signed checkpoint (`409` if ledger empty).
- **`GET /api/v1/ledger/checkpoints`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Response: `{ items, total, demo_data_included }`.
- **`GET /api/v1/ledger/keys`** â€” *Bearer: `owner`, `manager`, `staff`, `auditor`.* Response: `{ items, total }` (public Ed25519 keys only).
- **`POST /api/v1/ledger/keys/rotate`** â€” *Bearer: `owner`.* Response (`201`): `{ key_id, algorithm, public_key_b64, status, created_at }`.
- **`GET /api/v1/verify/{token}`** â€” *Public (rate-limited: 60 req/min/IP).*
  - **Response (`200` always for valid/invalid/expired/revoked tokens):** `{ status: "VALID"|"INVALID"|"EXPIRED"|"REVOKED", ... , cryptographic_proof: { hash_matches, signature_valid, security_meaning } }`. Never returns customer PII.
- **`POST /api/v1/verify/{session_id}/revoke`** â€” *Bearer: `owner`, `manager`, `staff`.* Response (`200`): `{ status: "REVOKED", session_id, revoked_at }` (`404`).

### 1.10 Analytics
All analytics endpoints require *Bearer: `owner`, `manager`, `auditor`*. (`staff`, `karigar`, `customer` receive `403`).
- **`GET /api/v1/analytics/overview`** â€” Query: `since?`, `until?`. Response: Single-pass store business overview.
- **`GET /api/v1/analytics/reconciliation`** â€” Query: `category?`, `severity?`, `since?`, `until?`, `limit (1..200)`, `offset (>=0)`. Response: `{ store_id, items, total, limit, offset }`.
- **`GET /api/v1/analytics/gold-discrepancies`**, **`/inventory-anomalies`**, **`/karigar-reconciliation`**, **`/payment-reconciliation`**, **`/ledger-consistency`** â€” Query: `limit (1..200)`, `offset (>=0)`. Response: `{ summary (or cryptographic_verification + business_consistency), findings, total_findings, limit, offset }`.

---

## 2. Operations Not Currently Supported by Backend Endpoints

1. **Single Inventory Item Detail (`GET /api/v1/inventory/{item_id}`):** Use `GET /api/v1/inventory` and filter client-side, or avoid deep-linking a dedicated detail fetch until added.
2. **Invoice Cancellation (`POST /api/v1/billing/invoices/{id}/cancel`):** No endpoint exists to transition an `ISSUED` invoice to `CANCELLED`.
3. **Aggregated Customer History:** No single `/customers/{id}/history` endpoint exists; query `GET /api/v1/orders?customer_id=...` and `GET /api/v1/billing/invoices?customer_id=...` separately.
4. **Server-Side PDF Invoice Generation:** Only JSON invoice payloads are returned; use browser print/client rendering of server-returned JSON fields.
5. **Unmasked Customer Phone Retrieval:** Only `phone_masked` is stored and returned.

---

## 3. Required Frontend States

- **Loading:** Show skeleton/disabled submit state on mutations (`POST /exchange/transactions`, `/billing/invoices`, `/payments`, `/refunds`, `/orders`, `/jobs`) to prevent double-clicks.
- **Empty:** Check `items.length === 0` (or `findings.length === 0`) and display `demo_data_included` banner whenever `true`.
- **Validation (`400` / `422 VALIDATION_ERROR`):** Surface `err.detail` inline (e.g., `stone_weight_g >= gross_weight_g`, invalid 6-char HUID, `amount_inr > outstanding_balance_inr`).
- **Unauthorized (`401 UNAUTHORIZED`):** Clear token and redirect/prompt login.
- **Forbidden (`403 FORBIDDEN`):** Hide or disable role-restricted controls (`staff` cannot authorize invoice discounts `> 0`, issue refunds, set manual gold rates, rotate keys, append manual ledger records, or view `/analytics/*`; `karigar`/`customer` cannot access store financials).
- **Conflict (`409 CONFLICT`) & PIN Lockout (`423`):** Handle duplicate SKU/HUID, invalid order/job/invoice state transitions, idempotency payload mismatches, and 15-minute PIN lockouts cleanly with `err.detail`.
- **Rate Limited (`429 RATE_LIMITED`):** Show retry-shortly message on `/verify/{token}`.
- **QR Verification (`200 OK`):** Always branch UI on `response.status` (`VALID` vs `INVALID` / `EXPIRED` / `REVOKED`), **not** HTTP status code.

---

## 4. Idempotency Requirements

- **Mandatory `Idempotency-Key` Header (`400` if omitted):**
  - `POST /api/v1/exchange/transactions`: Hashes full JSON body (`409` on mismatch; replays cached `201` on match).
  - `POST /api/v1/billing/invoices/{id}/payments`: Hashes `entry_kind`, `payment_method`, and Decimal-normalized `amount_inr` (`409` on mismatch or cross-endpoint key reuse on same invoice; `reference_note` may be omitted on retry).
  - `POST /api/v1/billing/invoices/{id}/refunds`: Hashes `entry_kind`, `payment_method`, Decimal-normalized `amount_inr`, and `reason` (`409` on mismatch).
- **Endpoints Without `Idempotency-Key`:** `POST /api/v1/billing/invoices`, `POST /api/v1/orders`, `POST /api/v1/inventory`, `POST /api/v1/jobs`. Frontend must disable submit buttons while requests are in flight to prevent duplicate creation.

---

## 5. Pagination & Response-Format Differences

| Endpoint Group | Array Key | Count Key | Pagination Params (`limit`, `offset`) | Notes |
|---|---|---|---|---|
| `/jobs`, `/ledger/records`, `/analytics/reconciliation` | `items` | `total` | Yes | Standard paginated envelope |
| `/analytics/{gold-discrepancies, inventory-anomalies, karigar-reconciliation, payment-reconciliation, ledger-consistency}` | `findings` | `total_findings` | Yes | No `since`/`until` params |
| `/inventory`, `/customers`, `/orders`, `/billing/invoices`, `/exchange/transactions`, `/ledger/checkpoints`, `/rates`, `/ledger/keys` | `items` | `total` | **No** | Returns all store records |
| `POST /inventory` | â€” | â€” | â€” | Returns `{ item, huid_check }` instead of bare item |
