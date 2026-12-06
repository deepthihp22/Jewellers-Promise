# PROJECT BLUEPRINT — Jewellers Promise

## 1. Product Vision
**Jewellers Promise** is a full-stack operating system for small and independent jewellery businesses that makes every gram of gold, every deduction, every karigar handover, and every customer receipt transparent and cryptographically verifiable.

It solves two core trust gaps in small jewellery shops:
1. **Old-Gold Exchange Transparency**: Customers often cannot verify how gross weight, stone/non-gold weight, tested purity, melting loss, and making/GST charges lead to the final settlement.
2. **Karigar Job-Work & Inventory Accountability**: Gold issued to artisans (karigars) and returned as finished jewellery + scrap + process loss is often tracked on paper, causing disputes when weights differ.

## 2. Target Users & Roles
| Role | Primary Responsibilities |
| :--- | :--- |
| **Jeweller / Owner (`owner`)** | Full store access: gold exchange, billing, karigar job cards, inventory, ledger verification, reports, key management, demo/live settings. |
| **Manager / Staff (`manager`, `staff`)** | Create exchange quotes/transactions, manage inventory, issue/receive karigar job cards, generate QR receipts. |
| **Karigar (`karigar`)** | View assigned job cards, confirm gold handover receipt, record return/scrap details, review reconciliation variance, and mark settlement/dispute acknowledgement. |
| **Customer (`customer`)** | Verify their digital receipt via mobile QR URL (`/verify/[token]`), inspect itemized valuation/deductions, and ask the AI assistant to explain line items in English or Kannada. |
| **Auditor / Admin (`auditor`)** | Read-only access to transactions, ledger hash chain verification, fairness audits, and compliance logs. |

## 3. Product Modules (A–G)

### Module A — Gold Exchange (`backend/app/engines/old_gold_valuation.py`, `billing.py`)
- Capture gross weight (with unit support: `g`, `mg`, `tola`, `sovereign`), stone weight, other non-gold weight.
- Separate **tested purity** (`FRACTION`, `PERCENT`, `MILLE`) from **hallmark claimed karat** (`24K`, `22K`, `18K`, `14K`, `9K`).
- Apply explicit, disclosed deductions (`MELTING`, `TANKA_SOLDER`, `IMPURITY`, `HANDLING`, `OTHER`) with reasons.
- Compute pure gold equivalent, indicative gold value, CBIC-compliant GST (3% total: 1.5% CGST + 1.5% SGST intra-state or 3% IGST inter-state) when paired with new jewellery sale, and net settlement **authoritatively on the backend using `Decimal` arithmetic**.
- Persist transaction + breakdown + deductions in the database, generate a unique `transaction_code`, emit a ledger event, and issue a verifiable digital receipt.

### Module B — Karigar Job Work (`backend/app/engines/mass_conservation.py`)
- Create digital job cards assigned to a karigar: design description, quantity, issued gold weight, expected finished-weight band (`expected_min_g`–`expected_max_g`), wastage allowance, labour rate, and deadline.
- Enforce workflow states: `Draft → Awaiting Confirmation → Issued → In Progress → Returned → Reconciliation → Settled / Disputed`.
- Record handover confirmation, returned finished jewellery weight, recovered scrap weight, and documented process loss.
- Calculate signed variance neutrally (`mass_conservation.py`)—never accusing a karigar of theft; highlight variances exceeding tolerance/allowance for joint review.
- Maintain a complete, timestamped event history (`job_card_events`) linked to the digital ledger.

### Module C — Inventory (`backend/app/engines/huid.py`)
- Persistent CRUD for jewellery and gold items: SKU, name, category, metal type, purity karat & fineness, gross/stone/net weight, purchase/acquisition details, current lifecycle status (`IN_STOCK`, `AT_KARIGAR`, `UNDER_REPAIR`, `SOLD`, `MELTED`), and location.
- Search and filter by SKU, HUID, status, purity, and category, with `inventory_status_history`.
- **HUID Integrity**: Validate 6-character alphanumeric format (`FORMAT_VALID` / `NOT_PROVIDED` / `VERIFICATION_FAILED`). Never claim `EXTERNALLY_VERIFIED` without an authorized BIS/external data source.

### Module D — Digital Ledger (`backend/app/core/crypto.py`)
- Persistent server-side append-only ledger (`ledger_entries`) recording every critical business event (exchange finalized, job card issued/returned/settled, inventory state change, certificate issued).
- Canonical JSON serialization (`sort_keys=True`, compact separators) + SHA-256 hash chaining (`previous_hash` → `record_hash`) + server-side Ed25519 signature (`signing_key_id`).
- Integrity verification endpoint (`GET /api/v1/ledger/verify`) recomputing all hashes and signatures across the chain.
- Explicitly framed as a **cryptographic hash chain** for tamper-evidence—never called a blockchain.

### Module E — QR Receipt Verification (`transaction_sessions`, `certificates`)
- Generate a unique, non-guessable verification token stored hashed (`token_hash`) in `transaction_sessions` with expiry/revocation support.
- QR code encodes the backend-backed frontend verification URL (`{NEXT_PUBLIC_APP_URL}/verify/{token}`), **never** raw client-generated JSON.
- Public verification endpoint (`GET /api/v1/verify/{token}`) checks session validity, certificate SHA-256 + Ed25519 signature, and returns `VALID`, `INVALID`, `MODIFIED`, `EXPIRED`, or `REVOKED` without exposing unnecessary customer PII.

### Module F — AI Business Assistant
- Server-side integration with Lyzr Agent Studio (and Gemini fallback where configured) using actual database records retrieved by the backend.
- Helps users understand gold exchange calculations, receipt line items, job-card statuses, and reconciliation differences in **English** and **Kannada**.
- **Strict Guardrails**: Never computes authoritative financial totals, never invents records/rates, never accuses karigars, never exposes other stores' data, and displays a clear **"Configuration Required"** state when API credentials are absent.

### Module G — Dashboard & Analytics
- Live operational dashboard and reports computed strictly from persisted database records: total gold exchanged, transaction count, active job cards, pending reconciliations, inventory totals, recent ledger activity, and trends.
- Demo seed data is explicitly tagged (`is_demo = true`) and clearly labeled in the UI.
