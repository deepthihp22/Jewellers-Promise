# TESTING GUIDE — Jewellers Promise

## 1. Prerequisites
- **Node.js**: `v20+` (verified locally: `v24.19.0`, `npm 11.17.0`)
- **Python**: `3.11+` (verified locally: `3.13.14`)
- Copy `.env.example` to `.env` (backend) and configure `frontend/.env.local` with `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1` and `NEXT_PUBLIC_APP_URL=http://localhost:3000`. Never place secrets in `NEXT_PUBLIC_*`.

## 2. Running the Backend (Once `backend/app/main.py` is Implemented)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- Verify health: `http://localhost:8000/api/v1/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`

### Backend Tests
```powershell
cd backend
pytest -v
```
Required backend test coverage:
- `Decimal` valuation, deductions, and CBIC GST rounding (`old_gold_valuation.py`, `billing.py`).
- Mass conservation signed variance and neutral flagging (`mass_conservation.py`).
- HUID syntax validation (`huid.py`) and lifecycle transitions.
- Ledger hash-chain integrity + tamper detection + Ed25519 signature verification (`crypto.py`).
- Store-scoped authorization (`enforce_store_ownership`) and role guards (`require_roles`).
- SQLite persistence across server restarts.

## 3. Running the Frontend (Once `frontend/` is Scaffolded)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### Frontend Checks
```powershell
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

## 4. End-to-End Integration Checklist (Per Module)
A module is **only** complete when all 10 criteria are verified against the live FastAPI + SQLite backend:
1. UI renders without console or hydration errors.
2. Client and server input validation reject invalid weights, purities, negative values, or invalid HUIDs.
3. API requests hit `/api/v1/*` with valid Bearer JWTs.
4. Backend `Decimal` logic executes authoritatively.
5. Created records persist in SQLite across a backend restart.
6. Error, loading, and empty states render cleanly.
7. Role-based access and store isolation are enforced server-side.
8. Cross-module side effects work (e.g., Exchange → Certificate + QR Token + Ledger).
9. Responsive layout verified at desktop (`1440px`), tablet (`768px`), and mobile (`375px`), especially `/verify/[token]`.
10. `npx tsc --noEmit`, `npm run build`, and `pytest` pass and are reported honestly.
