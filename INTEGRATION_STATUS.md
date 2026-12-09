# INTEGRATION STATUS — Jewellers Promise / TolaTwin

**Last Updated**: 2026-12-09  
**Updated By**: Lead Engineer (Phase 1 — Backend Core on `feature/backend`)

---

## 1. Current Repository Baseline

| Component | Status | Notes |
| :--- | :--- | :--- |
| **Phase 0 Audit & Hygiene** | **Done** | `docs/GAP_REPORT.md`, `legacy/`, `.gitignore`, `.env.example`, `CLAUDE.md`, `AGENTS.md`, `Makefile`, `scripts/dev.ps1`, CI, `Dockerfile`. |
| **Lyzr / External AI Removal** | **Done** | All `LYZR_*` and external LLM/Gemini references removed; `agent_reports` renamed to `audit_reports` (`DEC-010`). |
| **Phase 1 Backend Core (`feature/backend`)** | **Done** | `main.py`, `db/base.py`, `db/sqlite.py`, `db/supabase.py` (adapter skeleton), migrations `002` & `003`, `auth`, `rates`, `exchange`, `inventory`, `dashboard` routers, `ledger_stub.py`. |
| **Contract & Policy Alignment** | **Done** | `old_gold_valuation.py` mapped to `API_CONTRACT.md` names (`DEC-009`); GST (`policy v1: pending accountant/CBIC review`) & fairness thresholds configurable (`DEC-011`). |
| **`frontend/` (The Royal Atelier)** | **Phase 0 Clean** | `types.ts` & `AssistantDrawer.tsx` updated for Lyzr removal; full API integration scheduled for Phase 4. |

---

## 2. Phase 1 Verification Gate Results

- `cd backend && pytest -q` — **10 passed** in `0.69s` (temp SQLite DB per test, no network calls).
- `cd frontend && .\node_modules\.bin\tsc.cmd --noEmit` — **Passed** (0 errors).
- `cd frontend && .\node_modules\.bin\next.cmd lint` — **Passed** (`✔ No ESLint warnings or errors`).
- `cd frontend && .\node_modules\.bin\next.cmd build` — **Pending/Verified in current turn**.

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
