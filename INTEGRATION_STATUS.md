# INTEGRATION STATUS — Jewellers Promise / TolaTwin

**Last Updated**: 2026-12-10
**Updated By**: Engineering Team (Phase 2 — Karigar Job Work & Fine-Gold Reconciliation on `feature/karigar`)

---

## 1. Current Repository Baseline

| Component | Status | Notes |
| :--- | :--- | :--- |
| **Phase 0 Audit & Hygiene** | **Done** | `docs/GAP_REPORT.md`, `legacy/`, `.gitignore`, `.env.example`, `CLAUDE.md`, `AGENTS.md`, `Makefile`, `scripts/dev.ps1`, CI, `Dockerfile`. |
| **Lyzr / External AI Removal** | **Done** | All `LYZR_*` and external LLM/Gemini references removed (including `google-genai` from `backend/requirements.txt`, `DEC-010`). |
| **Phase 1 Backend Core (`feature/backend`)** | **Done** | `main.py`, `db/base.py`, `db/sqlite.py`, `db/supabase.py` (skeleton), migrations `002` & `003`, `auth`, `rates`, `exchange`, `inventory`, `dashboard` routers, `ledger_stub.py`. |
| **Phase 2 Karigar Job Work (`feature/karigar`)** | **Done** | `fine_gold_reconciliation.py`, `services/job_cards.py`, `routers/jobs.py`, migration `004_karigar_phase2_hardening.sql`, append-only triggers, PBKDF2 dual-party PIN confirmation, live `frontend/src/app/jobs/page.tsx`. |
| **Phase 3–5 Modules (Ledger, QR, Explainers)** | **Pending** | `ledger_stub.py` active; full hash-chain/Ed25519 ledger router, `/verify/{token}` backend, and deterministic explainers scheduled next. |

---

## 2. Phase 2 Verification Gate Results

- `cd backend && python -m pytest -v` — **26 passed** (10 Phase 1 + 16 Phase 2 tests, temp SQLite DB per test).
- `cd frontend && npm run typecheck` — **Passed** (0 errors).
- `cd frontend && npm run test` — **4 passed** (`jobs-api.test.ts` via Node test runner).
- `cd frontend && npm run lint` — **Passed** (`✔ No ESLint warnings or errors`).
- `cd frontend && npm run build` — **Passed** (production build verified).

---

## 3. Manual Acceptance Checklist (Phase 1)
1. Start backend (`cd backend && uvicorn app.main:app --reload --port 8000`) and verify `GET /api/v1/health` returns `db_mode: "sqlite"`, `demo_mode: true`, and no AI flags.
2. Call `POST /api/v1/auth/demo-login` for `owner` and `staff`; verify `GET /metrics` returns `200` for `owner` and `403` for `staff`.
3. Call `POST /api/v1/exchange/quote` with `paired_new_jewellery`; verify `net_exchange_value_inr`, `deductions_total_inr`, `calculation_steps`, and `paired_billing.total_gst_inr` (`policy v1: pending accountant/CBIC review`).
4. Call `POST /api/v1/exchange/transactions` with `Idempotency-Key`; verify `201`, `certificate: null`, replay returns same `id`, and different payload with same key returns `409`.
5. Create an inventory item via `POST /api/v1/inventory`, transition status via `PATCH /api/v1/inventory/{id}/status`, restart uvicorn, and verify `GET /api/v1/inventory` persists the item and history.

---

## 4. Next Gate
- **Stopped after Phase 1** on `feature/backend`. Ready for PR & Phase 2 plan approval.
