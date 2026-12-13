# INTEGRATION STATUS — Jewellers Promise / TolaTwin

**Last Updated**: 2026-12-13
**Updated By**: Production Bug Investigation & Targeted Repair (Phase 13)

---

## 1. Current Repository Baseline

| Component | Status | Notes |
| :--- | :--- | :--- |
| **Public Landing & 3D Showcase** | **Done** | `PublicLandingPage.tsx` + `PublicShowcase3D.tsx` (Gold Ring, Diamond Ring, Interlocking Rings, Pendant, Bracelet); login-first access via `/login`. |
| **Shopkeeper Auth & Isolation** | **Done** | `/auth/register`, `/auth/login` (Mobile OR Shop ID + PBKDF2 password), `/auth/logout`, `/auth/forgot-password`, `/auth/reset-password`, `shop_accounts` + `008_digital_twin_storage_rls.sql`. |
| **Advanced 3D Digital Twin** | **Done** | `DigitalTwinStudio3D.tsx` (`Box3`/`Sphere` framing, auto-rotate + idle resume, Gold/Silver/Platinum/Neutral PBR, Cyan `#22d3ee` wireframe), `cad_pipeline.py`, `digital_twin.py` (unit scaling, watertight/manifold validation, Shape/Volume/Metal Lock). |
| **Three-Lock Inspection Setup** | **Done** | `Configure Inspection` modal in `digital-twin/page.tsx`, `digital_twin_documents` (`009_inspection_setup.sql`), `storage_service.py` (private local + Supabase Storage for CAD, GLB, heatmap, and certificates), `POST/GET /digital-twin/documents/*`, evidence-gated Metal Lock & expected-volume Volume Lock. |
| **Mesh Repair & Heatmap Pipeline** | **Done** | `_validate_and_repair_mesh` in `cad_pipeline.py` (conservative vertex merge, hole-fill, normal/winding repair + post-repair verification), continuous multi-stop heatmap `COLOR_0` gradient, `file_sha256` + same-model-ID guard in `digital_twin.py`. |
| **JWT Consistency & Registry Sync** | **Done** | Deterministic server-side JWT secret derivation in `security.py`, `jp:auth-invalid` 401 session cleanup in `api.ts` + `auth-context.tsx`, Supabase Storage GLB restore, and persistent registry selection + upload validation in `digital-twin/page.tsx`. |
| **Production API & CORS Config** | **Done** | `frontend/src/lib/api.ts` normalizes `NEXT_PUBLIC_API_URL` and blocks silent `localhost:8000` fallback in production; `backend/app/core/config.py` + `main.py` add `ALLOWED_ORIGIN_REGEX` and trailing-slash normalization; `backend/Dockerfile` (`${PORT:-8000}`) + `render.yaml` ready for cloud deployment. |
| **Phase 13 Production Bug Repairs** | **Done** | Decoupled comparison error from upload error/Retry Upload in `digital-twin/page.tsx`; added `Idempotency-Key` deduplication for CAD upload retries (`digital_twin.py` + `api.ts`); moved original-file Supabase upload into background task; added `non_manifold_edges` diagnostics & vectorized NumPy heatmap coloring (`cad_pipeline.py`); added `networkx>=3.2` to `backend/requirements.txt`; reduced `AL1ZE-RC-RG01.stl` peak Python alloc from 735.1 MB → 358.5 MB (8.22s → 4.49s) using `scipy.sparse.csgraph.connected_components`, `uint64` edge packing, streamed GLB export, and in-place repair; added `MemoryError` handler + `gc.collect()` in `digital_twin.py`; added unhandled 500 JSON handler in `main.py` inside `CORSMiddleware`; prevented transient 502/500/CORS/network errors from logging out users in `auth-context.tsx`; stopped infinite 1.5s polling on error/timeout in `digital-twin/page.tsx`. |

---

## 2. Verification Gate Results

- `cd backend && pytest -v` — **74 passed, 2 skipped** (live Postgres tests skipped without `DATABASE_URL`).
- `cd frontend && node ./node_modules/typescript/bin/tsc --noEmit` — **Passed** (0 errors).
- `cd frontend && node ./node_modules/eslint/bin/eslint.js src --max-warnings 0` — **Passed** (0 errors, 0 warnings).
- `cd frontend && node ./node_modules/next/dist/bin/next build` — **Passed** (15/15 App Router routes built cleanly).
