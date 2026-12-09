# Jewellers Promise / TolaTwin

A full-stack jewellery trust &amp; operations platform for independent jewellers: transparent old-gold exchange, fine-gold karigar job-work reconciliation, HUID-linked inventory, a tamper-evident SHA-256 + Ed25519 hash-chain ledger, QR receipt verification, and Three-Lock 3D digital twin inspection.

## Architecture Overview

- **Frontend (`frontend/`)**: Next.js 14 App Router, TypeScript, Tailwind CSS ("The Royal Atelier"), TanStack Query, Recharts, `qrcode.react`, and React Three Fiber.
- **Backend (`backend/`)**: FastAPI + Pydantic v2, authoritative `Decimal` valuation/billing/reconciliation engines, Ed25519 signing, SQLite local persistence (with Supabase/PostgreSQL RLS migration path).
- **Documentation & Specs**:
  - `PROJECT_BLUEPRINT.md` — Product vision, roles, and Modules A–G
  - `API_CONTRACT.md` — `/api/v1` endpoints and payloads
  - `DATABASE_SCHEMA.md` — SQLite &amp; Supabase PostgreSQL schema
  - `docs/GAP_REPORT.md` — Phase 0 baseline audit
  - `CLAUDE.md` — Non-negotiable engineering rules

## Product Modules (A–G)

| Module | Name | Routes / Engines |
| :--- | :--- | :--- |
| **A** | Gold Exchange &amp; Billing | `/exchange` · `old_gold_valuation.py`, `billing.py` |
| **B** | Karigar Job Work &amp; Fine-Gold Reconciliation | `/jobs` · `mass_conservation.py` (melt), `fine_gold_reconciliation.py` (planned) |
| **C** | Inventory &amp; Digital Gold Passport | `/inventory`, `/passport`, `/passport/[id]` · `huid.py` |
| **D** | Tamper-Evident Digital Ledger | `/ledger` · `crypto.py` (SHA-256 hash chain + Ed25519 signatures) |
| **E** | Public QR Receipt Verification | `/verify/[token]` |
| **F** | Deterministic Record Explainer | `AssistantDrawer` (deterministic template explanations in English & Kannada; no LLM) |
| **G** | Dashboard &amp; Analytics | `/`, `/reports` |

## Quick Start

1. Copy `.env.example` to `.env` (and set `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1` in `frontend/.env.local`). Never place secrets in `NEXT_PUBLIC_*`.
2. Install dependencies:
   ```bash
   # Frontend
   cd frontend && npm install

   # Backend
   cd backend && python -m venv .venv
   # Activate venv, then:
   pip install -r requirements.txt
   ```
3. Run both servers:
   ```bash
   make dev
   # On Windows PowerShell:
   powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
   ```
   - Frontend: `http://localhost:3000`
   - Backend API: `http://localhost:8000/api/v1` (once Phase 1 `backend/app/main.py` is wired)

## Verification Commands

```bash
# Backend tests
cd backend && pytest -v

# Frontend typecheck, lint & build
cd frontend && npx tsc --noEmit && npm run lint && npm run build
```

## Important Boundaries

- **Authoritative Calculations**: All money, weights, purity conversions, GST, fine-gold balances, and cryptographic signatures are computed server-side using `Decimal` arithmetic.
- **Tamper-Evident Hash Chain**: The ledger is an append-only SHA-256 + Ed25519 hash chain, not a distributed blockchain.
- **HUID &amp; Density**: 6-character HUID format validation does not prove external BIS authenticity; apparent density is a screening signal, not certified purity.
- **Legacy Files**: Superseded root prototype files are preserved in `legacy/`.
