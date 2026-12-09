# Engineering Rules — Jewellers Promise / TolaTwin

See also `AGENTS.md`. Source of truth order:
1. `docs/TolaTwin_Implementation_Architecture_Blueprint.pdf`
2. `PROJECT_BLUEPRINT.md`
3. `API_CONTRACT.md`
4. `DATABASE_SCHEMA.md`
5. `DECISIONS.md`
6. `COMPONENT_OWNERSHIP.md`

## Non-Negotiable Rules
1. **Backend Authority**: Backend is authoritative for money, weights, purity, GST, fine-gold balance, mass balance, inspection metrics, and signatures. Frontend and LLMs never calculate or write these. Frontend may show a debounced server quote, never its own float math.
2. **Exact Arithmetic & Units**: Use `Decimal` or integer paise for money; weights carry explicit units normalised to grams; purity is a fraction plus the conversion rule used; keep unrounded internal values and show the rounding policy.
3. **Measurement Provenance**: Every measurement records source (`MANUAL` / `CAMERA_READ` / `MEASURED` / `IMPORTED` / `SIMULATED`), actor, timestamp, unit, confirmation status, and evidence reference. UI labels these.
4. **Tamper-Evident Ledger**: Ledger is append-only. Corrections are new events. Hash chain + Ed25519 signatures; call it **"tamper-evident hash chain"**, never blockchain. Store signed chain-head checkpoints.
5. **Neutral & Accurate Claims**: Variance is an "investigation flag", never theft. Density is "inconsistent with reference, further test recommended", never certified purity. HUID format validity is not BIS authenticity (never set `EXTERNALLY_VERIFIED` without an authorised source). Photos/OCR are observations, not calibration or assay.
6. **AI Guardrails**: Lyzr/Gemini receive a validated minimal JSON snapshot and return a Pydantic-validated explanation. They can never mutate job cards, inventory, payments, or ledger. Provide a deterministic fallback when the provider is down or unconfigured (return `CONFIGURATION_REQUIRED`, never fake output).
7. **UI Semantics**: Colours: amber = review, red = invalid/tampered, green = verified. No AI trust score without reasons and evidence.
8. **Security & Privacy**: Secrets server-side only; commit only `.env.example` with blanks; never put secrets in `NEXT_PUBLIC_*`. Enforce shop/role authorisation on the server and with RLS, never hidden buttons. Idempotency keys on financial/ledger mutations. Public QR tokens are random, revocable, stored hashed, rate-limited, and expose no PII.
9. **Configurable Tax & Audit Policies**: GST/tax rules are a versioned, configurable policy, not hard-coded truth. Avoid "official CBIC" wording; show `"policy v1, pending accountant review"`. Make the 3% GST check and 5% deduction threshold in `fairness_auditor.py` configurable.
10. **Preserve User Files**: Do not delete user files. Move legacy files to `/legacy` and ask before removing anything.
