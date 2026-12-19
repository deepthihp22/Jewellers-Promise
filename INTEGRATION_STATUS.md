# INTEGRATION STATUS — Jewellers Promise / TolaTwin

**Last Updated**: 2026-12-18
**Updated By**: Production Stability, CAD Verification & Analytics Fix

---

## 1. Current Repository Baseline

| Component | Status | Notes |
| :--- | :--- | :--- |
| **Public Landing & 3D Showcase** | **Done** | `PublicLandingPage.tsx` + `PublicShowcase3D.tsx` (Gold Ring, Diamond Ring, Interlocking Rings, Pendant, Bracelet); login-first access via `/login`. |
| **Shopkeeper Auth & Isolation** | **Done** | `/auth/register`, `/auth/login` (Mobile OR Shop ID + PBKDF2 password), `/auth/logout`, `/auth/forgot-password`, `/auth/reset-password`, `shop_accounts` + `008_digital_twin_storage_rls.sql`. |
| **Advanced 3D Digital Twin** | **Done** | `DigitalTwinStudio3D.tsx` (`Box3`/`Sphere` framing, auto-rotate + idle resume, Gold/Silver/Platinum/Neutral PBR, Cyan `#22d3ee` wireframe, `side_by_side` mode, exact mm heatmap legend), `cad_pipeline.py`, `digital_twin.py` (unit scaling, watertight/manifold validation, Shape/Volume/Metal Lock, `POST /models/{id}/retry`). |
| **Three-Lock Inspection Setup** | **Done** | `Configure Inspection` modal in `digital-twin/page.tsx`, `digital_twin_documents` (`009_inspection_setup.sql`), `storage_service.py` (private local + Supabase Storage for CAD, GLB, heatmap, and certificates), `POST/GET/DELETE /digital-twin/documents/*`, evidence-gated Metal Lock & expected-volume Volume Lock. |
| **Mesh Repair & Heatmap Pipeline** | **Done** | `_validate_and_repair_mesh` in `cad_pipeline.py` (conservative vertex merge, hole-fill, normal/winding repair + post-repair verification), continuous multi-stop heatmap `COLOR_0` gradient, identical-file / same-model heatmap generation (`0.0000 mm` uniform green + `PASS`). |
| **JWT Consistency & Registry Sync** | **Done** | Deterministic server-side JWT secret derivation in `security.py`, strict `401`-only `jp:auth-invalid` dispatch in `api.ts` (never on 502/503/504/403/timeout/network or public auth routes), Supabase Storage GLB restore, persistent registry selection + upload validation in `digital-twin/page.tsx`. |
| **Production API & CORS Config** | **Done** | `frontend/src/lib/api.ts` adds `AbortController` timeouts, transient `GET` retries (502/503/504/network), `ApiError.kind` classification; `backend/app/core/config.py` defaults `demo_mode=False` when `APP_ENV=production`; `backend/app/main.py` `/health` reports `db_connected`, `environment`, `db_mode`, `storage_mode`, and `demo_mode`; `backend/Dockerfile` (`${PORT:-8000}`) + `render.yaml` ready for cloud deployment. |
| **Reports & Three-Lock Analytics** | **Done** | Enhanced `frontend/src/app/reports/page.tsx` with real Recharts visualizations (Monthly Volume, Three-Lock Outcomes, Business Reconciliation INR), date filters (`since`/`until`), CSV export, Retry banner, and empty states. |
| **Phase 13 Production Bug Repairs** | **Done** | Decoupled comparison error from upload error/Retry Upload in `digital-twin/page.tsx`; added `Idempotency-Key` deduplication for CAD upload retries (`digital_twin.py` + `api.ts`); moved original-file Supabase upload into background task; added `non_manifold_edges` diagnostics & vectorized NumPy heatmap coloring (`cad_pipeline.py`); added `networkx>=3.2` to `backend/requirements.txt`; reduced `AL1ZE-RC-RG01.stl` peak Python alloc from 735.1 MB → 358.5 MB (8.22s → 4.49s) using `scipy.sparse.csgraph.connected_components`, `uint64` edge packing, streamed GLB export, and in-place repair; added `MemoryError` handler + `gc.collect()` in `digital_twin.py`; added unhandled 500 JSON handler in `main.py` inside `CORSMiddleware`; prevented transient 502/500/CORS/network errors from logging out users in `auth-context.tsx`; stopped infinite 1.5s polling on error/timeout in `digital-twin/page.tsx`. |
| **Phase 14 Presentation Readiness** | **Done** | Added `EXACT` / `REPAIRED` / `ESTIMATED` / `UNAVAILABLE` volume hierarchy in `cad_pipeline.py`; generated real watertight ring STL pair (`backend/app/assets/examples/example_cad_master.stl` & `example_as_made.stl`); added `GET /digital-twin/examples` & `POST /digital-twin/examples/load` (idempotent, tenant-isolated, `is_example=True`); separated **Example Jewellery Assets** card from real uploaded `CAD Master Model` / `As-Made 3D Scan` selectors in `digital-twin/page.tsx` with auto-comparison heatmap generation, `Switch to My Uploads`, and clear `404` error guidance; refined prominent overall result banner (`PASS` / `FAIL` / `NEEDS REPAIR` / `AWAITING DATA`); restarted local FastAPI with `--reload`; enlarged Reports charts (`300px`) with real CAD Geometric Deviation & Customer Mesh Quality charts. |

| **Reports Calendar & Manual Gold Rates** | **Done** | Replaced date inputs in `reports/page.tsx` with interactive `CalendarPicker` (single-day / date-range, month navigation, clear selection, CSV export with date range, empty state `"No business activity recorded for this date."`); disabled external live gold-price API calls in `backend/app/routers/rates.py`, added `POST /api/v1/rates/manual/batch` (exact `Decimal` 24K/22K/18K derivation or custom per-karat values), and added manual store gold rates bar + modal in `exchange/page.tsx`. |

| **CAD Comparison & Auto-Heatmap** | **Done** | Auto-runs `POST /api/v1/digital-twin/compare` once when both CAD Master and As-Made models are `READY` without an existing heatmap; denser reference sampling (`max(12000, faces * 2)`) and explicit empty-mesh guards in `cad_pipeline.py`; `THREE.DoubleSide` on heatmap material in `DigitalTwinStudio3D.tsx`; surfaces heatmap fetch errors in `digital-twin/page.tsx`; verified across 8 scenarios in `test_phase15_heatmap_comparison.py`. |

---

## 2. Verification Gate Results

- `cd backend && python -m pytest -v` — **77 passed, 2 skipped, 0 failed** (live Postgres tests skipped without `DATABASE_URL`).
- `cd frontend && npx tsc --noEmit` — **Passed** (0 errors).
- `cd frontend && npm run lint` — **Passed** (`✔ No ESLint warnings or errors`).
- `cd frontend && npm run build` — **Passed** (15/15 App Router routes built cleanly).
