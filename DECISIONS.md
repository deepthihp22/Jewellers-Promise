# DECISIONS — Jewellers Promise

All major architectural and technical decisions are recorded here.

| ID | Date | Decision | Rationale | Status |
| :--- | :--- | :--- | :--- | :--- |
| **DEC-001** | 2026-12-06 | Use `frontend/` as the sole active Next.js App Router application. | `frontend/` is the canonical workspace folder; `Jewellers-Promise-Friend/` has flat-uploaded files that cannot build without restructuring. | Approved |
| **DEC-002** | 2026-12-06 | Preserve `Jewellers-Promise-Friend/` untouched until `frontend/` migration is complete and verified. | Prevents accidental loss of prototype UI, copy, and Three.js/Tailwind assets during migration. | Approved |
| **DEC-003** | 2026-12-06 | Standardize all backend routes under `/api/v1/*` (with `/health` or `/api/v1/health`). | Matches `backend/app/core/config.py` (`API_V1_PREFIX=/api/v1`) and `.env.example` (`NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`). | Approved |
| **DEC-004** | 2026-12-06 | Use SQLite (`backend/data/jewellers_promise.db`) for local dev, structured to match `001_initial_schema.sql` for future Supabase/PostgreSQL. | Enables zero-config local hackathon execution and persistence across restarts while preserving the PostgreSQL/RLS migration path. | Approved |
| **DEC-005** | 2026-12-06 | Use `backend/app/engines/` (`Decimal` arithmetic) as the single source of truth for all calculations. | Eliminates client-side float rounding discrepancies and removes duplicate logic from `Jewellers-Promise-Friend/main.py` and `page.tsx`. | Approved |
| **DEC-006** | 2026-12-06 | Replace client-only `ledger.ts` and raw-JSON QR codes with server-side hash-chained `ledger_entries` + Ed25519 `certificates` + tokenized `/verify/{token}`. | Satisfies Modules D & E security requirements: persistent tamper-evident ledger and mobile-verifiable QR receipts without leaking PII. | Approved |
| **DEC-007** | 2026-12-06 | Expand RBAC roles in `security.py` to support `owner`, `manager`, `staff`, `karigar`, `customer`, `auditor`. | Aligns existing `security.py` (`owner`, `manager`, `staff`, `auditor`) with Module B (`karigar`) and Module E/6 (`customer`). | Proposed (for backend) |
| **DEC-008** | 2026-12-06 | Add `karigar_job_cards`, `job_card_events`, and `ledger_entries` tables to the schema. | `001_initial_schema.sql` lacked persistent tables for Module B (Karigar Job Work) and Module D (Hash-chained Digital Ledger). | Approved |
