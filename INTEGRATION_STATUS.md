# INTEGRATION STATUS — Jewellers Promise / TolaTwin

**Last Updated**: 2026-12-12
**Updated By**: Landing Page, Public 3D Showcase & Advanced 3D Digital Twin Upgrade

---

## 1. Current Repository Baseline

| Component | Status | Notes |
| :--- | :--- | :--- |
| **Public Landing & 3D Showcase** | **Done** | `PublicLandingPage.tsx` + `PublicShowcase3D.tsx` (Gold Ring, Diamond Ring, Interlocking Rings, Pendant, Bracelet); login-first access via `/login`. |
| **Shopkeeper Auth & Isolation** | **Done** | `/auth/register`, `/auth/login` (Mobile OR Shop ID + PBKDF2 password), `/auth/logout`, `/auth/forgot-password`, `/auth/reset-password`, `shop_accounts` + `008_digital_twin_storage_rls.sql`. |
| **Advanced 3D Digital Twin** | **Done** | `DigitalTwinStudio3D.tsx` (`Box3`/`Sphere` framing, auto-rotate + idle resume, Gold/Silver/Platinum/Neutral PBR, Cyan `#22d3ee` wireframe), `cad_pipeline.py`, `digital_twin.py` (unit scaling, watertight/manifold validation, Shape/Volume/Metal Lock). |
| **Three-Lock Inspection Setup** | **Done** | `Configure Inspection` modal in `digital-twin/page.tsx`, `digital_twin_documents` (`009_inspection_setup.sql`), `storage_service.py` (private local + Supabase Storage), `POST/GET /digital-twin/documents/*`, evidence-gated Metal Lock & expected-volume Volume Lock. |
| **Production API & CORS Config** | **Done** | `frontend/src/lib/api.ts` normalizes `NEXT_PUBLIC_API_URL` and blocks silent `localhost:8000` fallback in production; `backend/app/core/config.py` + `main.py` add `ALLOWED_ORIGIN_REGEX` and trailing-slash normalization; `backend/Dockerfile` (`${PORT:-8000}`) + `render.yaml` ready for cloud deployment. |

---

## 2. Verification Gate Results

- `cd backend && python -m pytest -v` — **64 passed, 2 skipped** (live Postgres tests skipped without `DATABASE_URL`).
- `cd frontend && npx tsc --noEmit` — **Passed** (0 errors).
- `cd frontend && npm run lint` — **Passed** (`✔ No ESLint warnings or errors`).
- `cd frontend && npm run build` — **Passed** (15 App Router routes built cleanly).
