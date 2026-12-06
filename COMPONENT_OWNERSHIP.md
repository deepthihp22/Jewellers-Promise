# COMPONENT OWNERSHIP — Jewellers Promise

## 1. Ownership Matrix

| Developer / Branch | Owned Files & Directories | Restrictions |
| :--- | :--- | :--- |
| **Frontend Developer**<br>`feature/frontend` | `frontend/src/**`<br>`frontend/public/**`<br>`frontend/package.json`<br>`frontend/tsconfig.json`<br>`frontend/tailwind.config.ts`<br>`frontend/next.config.mjs`<br>`frontend/postcss.config.js` | Do not modify `backend/**`, `Jewellers-Promise-Friend/**`, or root `*.md` without coordination. Never place secrets in `NEXT_PUBLIC_*`. |
| **Backend Core, Exchange & Inventory**<br>`feature/backend` | `backend/app/main.py`<br>`backend/app/db/**`<br>`backend/app/engines/**`<br>`backend/app/routers/auth.py`<br>`backend/app/routers/rates.py`<br>`backend/app/routers/exchange.py`<br>`backend/app/routers/inventory.py`<br>`backend/app/routers/dashboard.py`<br>`backend/tests/test_exchange.py`<br>`backend/tests/test_inventory.py` | Do not alter `API_CONTRACT.md` response shapes without updating the contract and notifying Frontend. |
| **Karigar Workflow Developer**<br>`feature/karigar` | `backend/app/routers/jobs.py`<br>`backend/app/services/job_cards.py`<br>`backend/tests/test_jobs.py` | Reuse `backend/app/engines/mass_conservation.py` and the shared ledger service; do not duplicate weight math. |
| **Ledger & QR Verification Developer**<br>`feature/ledger-qr` | `backend/app/core/crypto.py`<br>`backend/app/services/ledger.py`<br>`backend/app/services/verification.py`<br>`backend/app/routers/ledger.py`<br>`backend/app/routers/verify.py`<br>`backend/tests/test_ledger_verify.py` | Maintain canonical JSON + SHA-256 + Ed25519 compatibility. Never label the hash chain as blockchain. |
| **AI Assistant Developer**<br>`feature/ai-assistant` | `backend/app/services/ai_assistant.py`<br>`backend/app/routers/assistant.py`<br>`backend/tests/test_assistant.py` | Never calculate authoritative totals in AI prompts; always return `CONFIGURATION_REQUIRED` if Lyzr/Gemini keys are unset. |

## 2. Shared Files (Coordination Required)
The following files affect multiple developers and **must not** be modified unilaterally without Project Lead approval:
- `PROJECT_BLUEPRINT.md`
- `TEAM_ROLES.md`
- `ARCHITECTURE.md`
- `API_CONTRACT.md`
- `DATABASE_SCHEMA.md`
- `COMPONENT_OWNERSHIP.md`
- `DECISIONS.md`
- `backend/app/core/config.py`
- `backend/app/core/security.py`
- `backend/supabase_migrations/**`
- `backend/requirements.txt`
- `.env.example`

## 3. Legacy Reference Folder (Read-Only)
- `Jewellers-Promise-Friend/**` — **Do not modify or delete** until the `frontend/` migration is verified complete by the Project Lead.
