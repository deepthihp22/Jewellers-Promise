# ARCHITECTURE — Jewellers Promise

## 1. High-Level System Architecture
Jewellers Promise follows a clean, decoupled **Client–Server** architecture:
- **Frontend (`frontend/`)**: Next.js 14 (App Router), TypeScript, Tailwind CSS, TanStack Query, Framer Motion, Recharts, Three.js (`GoldObject`), `qrcode.react`.
- **Backend (`backend/`)**: Python 3.13 + FastAPI (`/api/v1/*`), Pydantic v2, `Decimal` arithmetic engines, Ed25519 + SHA-256 cryptography (`cryptography`), rate limiting, and RBAC.
- **Database**: SQLite (`backend/data/jewellers_promise.db`) for zero-setup local development, behind a repository layer whose schema and SQL semantics mirror `backend/supabase_migrations/001_initial_schema.sql` for a clean transition to Supabase/PostgreSQL.
- **External AI (Optional, Server-Side Only)**: Lyzr Agent Studio (`https://agent-prod.studio.lyzr.ai/v3/inference/chat/`) and Google Gemini (`google-genai`).

```
+-----------------------------------+        HTTPS / JSON (/api/v1/*)        +-----------------------------------+
|  Next.js 14 Frontend (frontend/)  |  <---------------------------------->  |  FastAPI Backend (backend/app/)   |
|  - App Router Pages (Modules A-G) |        Bearer JWT / Public Token       |  - Routers (/api/v1/*)            |
|  - TanStack Query API Client      |                                        |  - Decimal Engines (Valuation,    |
|  - Mobile QR Verify (/verify/[t]) |                                        |    Billing, Mass, HUID, Rates)    |
+-----------------------------------+                                        |  - Crypto (SHA-256 + Ed25519)     |
                                                                             |  - Lyzr / Gemini AI Wrapper       |
                                                                             +-----------------+-----------------+
                                                                                               |
                                                                                               v
                                                                             +-----------------------------------+
                                                                             |  Persistence Layer (Repository)   |
                                                                             |  - Local: SQLite                  |
                                                                             |  - Cloud Path: Supabase/Postgres  |
                                                                             +-----------------------------------+
```

## 2. Current Codebase Baseline & Migration Plan
- **Existing Backend (`backend/app/`)**:
  - `core/config.py`: `Settings` loaded from `.env` / `../.env` with `API_V1_PREFIX=/api/v1`.
  - `core/crypto.py`: `SigningKeyManager` (Ed25519 key generation, rotation, revocation, canonical JSON, SHA-256).
  - `core/security.py`: `AuthPrincipal`, HS256 JWT verification, `require_roles`, `enforce_store_ownership`, `SlidingWindowRateLimiter`.
  - `engines/`: `old_gold_valuation.py`, `billing.py`, `mass_conservation.py`, `huid.py`, `gold_rates.py`, `fairness_auditor.py`, `buyback.py`.
  - **To be added**: `main.py`, `db/` (SQLite connection + migrations + repositories), `services/` (ledger, job cards, AI assistant, verification), and `routers/` (`/api/v1/*`).
- **Existing Prototype (`Jewellers-Promise-Friend/`)**:
  - Contains a flat-uploaded Next.js 14 prototype (`page.tsx`, `layout.tsx`, `Providers.tsx`, `GoldObject.tsx`, `button.tsx`, `ledger.ts`, `utils.ts`, `globals.css`, `tailwind.config.ts`) and a minimal `main.py`.
  - **Migration Rule**: Migrate and refactor all useful UI/design system elements into `frontend/` (`src/app/`, `src/components/`, `src/lib/`). Do **not** delete or archive `Jewellers-Promise-Friend/` until `frontend/` is built, verified, and approved.

## 3. Security & Trust Boundaries
1. **Authoritative Backend Math**: All monetary and weight calculations run exclusively on the backend using `Decimal` with `ROUND_HALF_UP`. Frontend previews are clearly labeled or fetched from `/api/v1/exchange/quote`.
2. **Tenant & Role Isolation**: Every protected endpoint extracts `AuthPrincipal` from a verified JWT (`Authorization: Bearer <token>`) and enforces `store_id` ownership server-side.
3. **Cryptographic Integrity**: Digital receipts (`certificates`) and ledger entries (`ledger_entries`) are canonically serialized, SHA-256 hashed, hash-chained, and signed with server-side Ed25519 keys.
4. **QR Verification**: QR codes encode `{NEXT_PUBLIC_APP_URL}/verify/{token}` where `{token}` is an opaque random token hashed (`token_hash`) in `transaction_sessions`. Public verification returns only non-PII receipt proof.
5. **No Secret Leakage**: `LYZR_API_KEY`, `GEMINI_API_KEY`, `ED25519_PRIVATE_KEY_B64`, `SUPABASE_SERVICE_ROLE_KEY`, and `AUTH_TOKEN_SECRET` remain strictly in backend environment variables.
