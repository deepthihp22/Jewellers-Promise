# GAP REPORT — Jewellers Promise / TolaTwin

**Generated**: 2026-12-09 (Phase 0 Verification)  
**Scope**: Full repository audit against `PROJECT_BLUEPRINT.md`, `API_CONTRACT.md`, `DATABASE_SCHEMA.md`, `DECISIONS.md`, `COMPONENT_OWNERSHIP.md`, and Phase 0–10 requirements.

> [!IMPORTANT]
> `docs/TolaTwin_Implementation_Architecture_Blueprint.pdf` is **Missing** from `/docs`. Please add the PDF to `docs/` so any extensions beyond the markdown specs can be cross-checked directly.

---

## 1. Documentation & Repo Hygiene

| Item | Status | Evidence Paths & Notes |
| :--- | :--- | :--- |
| Architecture Blueprint PDF | **Missing** | Expected at `docs/TolaTwin_Implementation_Architecture_Blueprint.pdf` (not present in repo). |
| Core Markdown Specs | **Done** | `PROJECT_BLUEPRINT.md`, `API_CONTRACT.md`, `DATABASE_SCHEMA.md`, `DECISIONS.md`, `COMPONENT_OWNERSHIP.md`, `TEAM_ROLES.md`, `TESTING_GUIDE.md`, `DEMO_GUIDE.md`. |
| `.gitignore` & `download` | **Divergent** | Both `.gitignore` and `download` existed; `.gitignore` lacked `*.sqlite`, `*.priv`, `keys/`, `.env*`. Merged & extended in Phase 0. |
| `.env.example` vs `env.example` | **Divergent** | Duplicate `env.example` at root; `.env.example` lacked `AUTH_TOKEN_SECRET`. Consolidated in Phase 0. |
| Legacy Root Prototype Files | **Divergent** | `main.py` (uses floats), `page.tsx`, `ledger.ts`, `button.tsx`, `GoldObject.tsx`, `Providers.tsx`, `globals.css`, `layout.tsx`, `package.json`, `requirements.txt`, `TESTING_GUIDE - Copy.md`, etc. cluttering root. Moved to `legacy/` in Phase 0. |
| `README.md` | **Divergent** | Described old browser-only prototype and root `uvicorn main:app`. Rewritten in Phase 0. |
| `CLAUDE.md` / `AGENTS.md` | **Missing** | Added in Phase 0 with non-negotiable engineering rules. |
| `Makefile` / CI / `Dockerfile` | **Missing** | Added in Phase 0 (`Makefile`, `.github/workflows/ci.yml`, `backend/Dockerfile`). |
| Git History Secret Scan | **Done** | Scanned all commits for `AIzaSy`, private keys, and non-empty API keys; no committed secrets found. |

---

## 2. Backend Core, Engines & Persistence (`backend/`)

| Item | Status | Evidence Paths & Notes |
| :--- | :--- | :--- |
| Config, Crypto, Security | **Partial** | `backend/app/core/config.py`, `backend/app/core/crypto.py`, `backend/app/core/security.py` exist. `security.py` `AuthPrincipal` comment/roles need `karigar` & `customer` alignment (DEC-007). |
| Old Gold Valuation Engine | **Divergent** | `backend/app/engines/old_gold_valuation.py` uses `Decimal`, but field names diverge from `API_CONTRACT.md` (`final_payout_inr` vs `net_exchange_value_inr`, `total_deductions_inr` vs `deductions_total_inr`, `formula_steps` vs `calculation_steps`). |
| Billing & GST Engine | **Partial** | `backend/app/engines/billing.py` uses `Decimal`, but hard-codes `0.03` GST and uses `"Official CBIC GST Rules"` wording (must become configurable policy v1, pending accountant review). Not yet wired into exchange. |
| Fairness Auditor Engine | **Partial** | `backend/app/engines/fairness_auditor.py` exists, but hard-codes `3%` GST check and `5%` deduction threshold instead of config. |
| Gold Rates Engine | **Done** | `backend/app/engines/gold_rates.py` has provider abstraction, `DEMO`/`CACHED`/`MANUAL`/`LIVE`, and staleness annotation. |
| HUID Engine | **Done** | `backend/app/engines/huid.py` validates 6-char syntax and lifecycle transitions without claiming `EXTERNALLY_VERIFIED`. |
| Mass Conservation Engine (Melt) | **Done** | `backend/app/engines/mass_conservation.py` exists for melt mass balance. |
| Fine-Gold Reconciliation Engine | **Missing** | `backend/app/engines/fine_gold_reconciliation.py` (for Karigar job-work with alloy weight × purity fraction) does not exist yet. |
| Three-Lock Engine | **Divergent** | `backend/app/engines/three_lock.py` (untracked) uses `float` inputs/calculations and hard-coded densities instead of `Decimal`/config. |
| Buyback Engine | **Done** | `backend/app/engines/buyback.py` exists; no router yet. |
| FastAPI Entrypoint & Routers | **Missing** | `backend/app/main.py` and `backend/app/routers/*` do not exist. |
| Database Layer & Migrations | **Partial** | `backend/supabase_migrations/001_initial_schema.sql` exists with RLS, but `store_members.role` CHECK lacks `karigar` and `customer`. No `backend/app/db/`, no SQLite adapter, no `002+` migrations. |
| Services, Workers & Tests | **Missing** | `backend/app/services/`, `backend/app/workers/`, and `backend/tests/` do not exist. |

---

## 3. Frontend (`frontend/`)

| Item | Status | Evidence Paths & Notes |
| :--- | :--- | :--- |
| Royal Atelier UI & Routes | **Partial** | `frontend/src/app/{page,exchange/page,inventory/page,jobs/page,ledger/page,passport/page,passport/[id]/page,reports/page,verify/[token]/page,digital-twin/page}.tsx` exist, all backed by in-memory `frontend/src/lib/demo-store.tsx`. |
| Module Labels (A–G) | **Divergent** | Exchange says `MODULE B`, Inventory says `MODULE G`, Ledger says `MODULE F`, Reports says `MODULE I`. Fixed in Phase 0 to match `PROJECT_BLUEPRINT.md` A–G. |
| Typed API Client & Auth | **Partial** | `frontend/src/lib/api.ts` only has `fetchApiHealth`, `postExchangeQuote`, `fetchPublicVerification`. No login screen, no JWT handling, no TanStack Query hooks for CRUD. |
| Exchange Client Math | **Divergent** | `frontend/src/app/exchange/page.tsx` computes `preview` with JS `number` float math (`UNIT_FACTORS`, `Number(...)`). Must use debounced `POST /api/v1/exchange/quote`. |
| Karigar & Customer Portals | **Missing** | Role switcher exists in `AppShell.tsx`, but no dedicated `/karigar` portal, no PIN confirmation, no fine-gold purity inputs per material event. |
| Provenance & Rounding UI | **Missing** | No `<Provenance>` badge (`MANUAL`/`CAMERA_READ`/`MEASURED`/`IMPORTED`/`SIMULATED`) or rounding policy disclosure on numeric fields. |
| Dashboard & Reports Data | **Divergent** | `page.tsx` and `reports/page.tsx` use `DEMO_SERIES` / `DEMO_CHART` and `demo-store.tsx` instead of `/api/v1/dashboard/summary`. |
| i18n (English + Kannada) | **Missing** | Only `AssistantDrawer.tsx` has a hardcoded Kannada fallback string; `/verify/[token]` and rest of UI are English-only. |
| 3D Digital Twin Prototype | **Partial** | Untracked `frontend/src/app/digital-twin/page.tsx`, `JewelleryViewport3D.tsx`, `mesh-utils.ts`, `three-lock.ts` exist using client-side procedural/mock math (`three-lock.ts`). |

---

## 4. AI, Evidence, Verification & Hardening

| Item | Status | Evidence Paths & Notes |
| :--- | :--- | :--- |
| Ledger Service & Checkpoints | **Missing** | `services/ledger.py`, signed chain-head checkpoints, and `/api/v1/ledger/*` endpoints do not exist. |
| QR Verification Service | **Missing** | `services/verification.py`, hashed token lookup, revocation, and `/api/v1/verify/{token}` do not exist. |
| Deterministic Explainers (Phase 5) | **Missing** | `services/explainers.py`, `audit_reports`, and `/api/v1/explain/*` + `/compliance/help` do not exist. |
| Evidence Capture / OCR / Voice | **Missing** | No upload endpoint, SHA-256 hashing, OCR, or voice intake. |
| Realtime WebSockets & Hardening | **Missing** | No `/ws/*`, no audit logging service, no rate-limit middleware wiring, no deployment configs. |
