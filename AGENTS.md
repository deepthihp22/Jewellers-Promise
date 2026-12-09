# Agent Instructions — Jewellers Promise / TolaTwin

All coding agents must follow the **10 Non-Negotiable Rules** in `CLAUDE.md` and respect the module boundaries in `COMPONENT_OWNERSHIP.md`.

## Quick Commands
- Start frontend + backend: `make dev` (or `powershell -ExecutionPolicy Bypass -File scripts/dev.ps1` on Windows)
- Backend tests: `cd backend && pytest -v`
- Frontend checks: `cd frontend && npx tsc --noEmit && npm run lint && npm run build`

## Verification Gate
Before concluding any phase:
1. Run `pytest`, `tsc --noEmit`, `npm run lint`, and `npm run build` (reporting exact scope if any suite has no tests yet).
2. Update `INTEGRATION_STATUS.md`.
3. Never cite unverified file paths, symbol names, or test results.
