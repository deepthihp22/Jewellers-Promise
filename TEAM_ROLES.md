# TEAM ROLES — Jewellers Promise

## 1. Team Structure & Collaboration Model
This project is built collaboratively across dedicated feature branches (`feature/frontend`, `feature/backend`, `feature/karigar`, `feature/ledger-qr`, `feature/ai-assistant`). Direct pushes to `main` are prohibited; all integration goes through reviewed Pull Requests.

## 2. Role Definitions & Responsibilities

### 1. Frontend Developer (`feature/frontend`)
- **Scope**: `frontend/` (Next.js 14 App Router, TypeScript, Tailwind CSS, TanStack Query, Recharts, `qrcode.react`).
- **Responsibilities**:
  - Migrate and refactor the prototype UI from `Jewellers-Promise-Friend/` into `frontend/src/`.
  - Preserve the warm-white (`#F7F6F2`), charcoal (`#22211F`), subtle gold (`#B88A45`), and restrained lavender (`#A99BCB`) design system while upgrading UX, accessibility, and mobile responsiveness.
  - Integrate every screen strictly with `/api/v1/*` per `API_CONTRACT.md`.
  - Implement form validation, loading/empty/error states, role-aware navigation, and the mobile-friendly `/verify/[token]` QR page.
  - Never perform authoritative financial math on the client, never fabricate dashboard metrics, and never store secrets in `NEXT_PUBLIC_*`.

### 2. Backend Core, Exchange & Inventory Developer (`feature/backend`)
- **Scope**: `backend/app/main.py`, `backend/app/db/`, `backend/app/engines/`, auth/exchange/inventory/rates/dashboard routers.
- **Responsibilities**:
  - Implement SQLite persistence and repository abstraction compatible with `001_initial_schema.sql` (Supabase/PostgreSQL).
  - Expose `/api/v1/health`, `/api/v1/auth/*`, `/api/v1/rates/*`, `/api/v1/exchange/*`, `/api/v1/inventory/*`, and `/api/v1/dashboard/*`.
  - Wire existing `Decimal` engines (`old_gold_valuation.py`, `billing.py`, `huid.py`, `gold_rates.py`).
  - Enforce `AuthPrincipal`, `require_roles`, `enforce_store_ownership`, and input validation.

### 3. Karigar Job-Work Developer (`feature/karigar`)
- **Scope**: `backend/app/routers/jobs.py`, `backend/app/services/job_cards.py`, `mass_conservation.py` integration.
- **Responsibilities**:
  - Implement `karigar_job_cards` and `job_card_events` persistence and state-machine transitions.
  - Expose `/api/v1/jobs/*` for creation, handover confirmation, return/scrap recording, reconciliation, and settlement/dispute.
  - Emit ledger events on every state transition.

### 4. Ledger & QR Verification Developer (`feature/ledger-qr`)
- **Scope**: `backend/app/core/crypto.py`, `backend/app/services/ledger.py`, `backend/app/routers/ledger.py`, `backend/app/routers/verify.py`.
- **Responsibilities**:
  - Implement persistent hash-chained `ledger_entries` with canonical JSON, SHA-256, and Ed25519 signatures.
  - Implement `transaction_sessions` token generation/hashing/revocation and `certificates` verification.
  - Expose `/api/v1/ledger/*` and rate-limited public `GET /api/v1/verify/{token}`.

### 5. AI Assistant Developer (`feature/ai-assistant`)
- **Scope**: `backend/app/services/ai_assistant.py`, `backend/app/routers/assistant.py`.
- **Responsibilities**:
  - Integrate Lyzr Agent Studio (`LYZR_API_KEY`, `LYZR_API_URL`) and optional Gemini fallback (`GEMINI_API_KEY`) strictly server-side.
  - Ground every answer in actual database records retrieved for the authenticated store.
  - Support English and Kannada explanations; return a clear `CONFIGURATION_REQUIRED` status when credentials are missing.

### 6. Integration Owner (Project Lead)
- Reviews cross-module PRs, approves changes to `API_CONTRACT.md`, `DATABASE_SCHEMA.md`, `.env.example`, and `COMPONENT_OWNERSHIP.md`, and coordinates merges into `main`.

## 3. Session Protocol
1. Read `PROJECT_BLUEPRINT.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `COMPONENT_OWNERSHIP.md`, and `INTEGRATION_STATUS.md` before coding.
2. Only modify files owned by your role; coordinate shared-file edits first.
3. Update `INTEGRATION_STATUS.md` at the end of every work session.
