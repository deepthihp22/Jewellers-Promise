# Architecture and implementation plan

## Product modules

1. **Exchange** — capture gross weight, tested purity, melting-loss deduction, gold rate and agreed charges; calculate the net amount and issue an itemised receipt with a QR payload.
2. **Inventory** — maintain an item record and HUID reference with state transitions (`in_stock`, `with_karigar`, `sold`). A production HUID check must be sourced from an authorised data provider or operator workflow.
3. **Karigar job-work** — define design, issued gold, expected finished-weight band, due date, labour rate and wastage allowance before dispatch; record returned piece and recovered scrap; reconcile the difference without implying fault.
4. **Ledger** — canonicalise each event, link it to the prior event hash and verify the chain. Production records must be persisted and signed server-side.
5. **Reports** — surface overdue jobs, pending settlements, disputed weight variances and record retrieval/settlement metrics for a pilot.

## Frontend

- Next.js App Router, React and TypeScript
- Tailwind CSS and small shadcn/ui-compatible Radix/CVA primitives
- Framer Motion for route-like transitions and modal interactions
- GSAP ScrollTrigger for section reveals
- Three.js / React Three Fiber for the restrained gold-object hero visual
- Recharts for business activity and pilot metrics
- TanStack Query for API health and exchange quote requests

## Backend

FastAPI exposes:

- `GET /health`
- `POST /api/exchange/quote`
- `POST /api/jobs/reconcile`
- `POST /api/ledger/records`
- `GET /api/ledger/verify`

The starter uses in-memory storage for the ledger. Replace this with a transactional database and append-only audit storage before real business use.

## AI integration boundary

The problem statement suggests using a design-derived expected weight band (digital twin). No design files, labelled production outcomes or trained model were supplied in the hackathon deck. The safe implementation is therefore to capture the expected band as a confirmed job-card term. A future AI service can accept a design/CAD representation and relevant material/process metadata, return a predicted weight distribution with confidence/uncertainty, and require jeweller approval before the band is committed to the job card. It should be evaluated against measured returns and hollow-piece geometry; it must not silently determine blame or settlements.

## Production hardening

- PostgreSQL/Supabase persistence, migrations and backups
- Authentication, roles, MFA and dual-party PIN confirmation
- Server-side hash canonicalisation, digital signatures, key rotation and audit retention
- Secure, non-guessable QR receipt URLs and access policy
- Authorised HUID verification and trusted gold-rate provider with timestamp/provenance
- Data retention, consent, encryption at rest and in transit
- Pilot testing across hollow and solid jewellery designs
