# Jewellers Promise

A premium, responsive prototype for the TECH4BHARAT JewelTech problem statement: transparent old-gold exchange, HUID-linked inventory, verified karigar job-work and a tamper-evident ledger.

## Included

- **Next.js App Router + React + TypeScript** frontend
- **Tailwind CSS** styling and responsive workspace layout
- **Framer Motion** page transitions and modal motion
- **GSAP + ScrollTrigger** reveal animations for long dashboard sections
- **shadcn/ui-compatible primitives** using Radix Slot, CVA and Tailwind utility merging
- **TanStack Query** API health polling and server-side exchange quote validation
- **Three.js / React Three Fiber** custom interactive gold ring hero visual
- **Recharts** activity and reporting dashboards
- **TanStack Query-ready API architecture** (API client can be added when a persistent service is deployed; current demo uses local state)
- **Web Crypto SHA-256** hash-chain demonstration with verify and tamper-test actions
- **QR receipt** generation and browser print action
- **FastAPI** starter with exchange quote, job reconciliation and ledger endpoints

## Run the frontend

Requirements: Node.js 20+ and npm.

```bash
npm install
npm run dev
```

Open http://localhost:3000.

## Run the FastAPI backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API routes:

- `GET /health`
- `POST /api/exchange/quote`
- `POST /api/jobs/reconcile`
- `POST /api/ledger/records`
- `GET /api/ledger/verify`

Interactive API docs: http://localhost:8000/docs.

## Demo interactions

- **Gold exchange:** edit weight, purity, melting-loss deduction, rate and agreed charges. The quote recalculates immediately. Generate a receipt to create a session ledger entry and QR code.
- **Inventory:** search the sample HUID register and add a demo stock row.
- **Karigar jobs:** review the presentation's 20.0 g example and create a draft job card.
- **Digital ledger:** create events, verify the chain, and simulate a local record edit to see verification fail.
- **Reports:** inspect illustrative charts and pilot measurement targets.

## Important prototype boundaries

The included UI currently uses illustrative/sample data and browser memory. It does not connect to a real jeweller, hallmarking authority, gold-rate feed, customer identity provider, payment service, trained AI model or persistent database. The presentation does not include a labelled design/weight dataset or a trained model, so the prototype does not pretend to make AI predictions. The expected-weight band is captured as a job-card input; a future model can estimate that band from design/CAD features after training and validation. The browser ledger is a cryptographic integrity demonstration, not a distributed immutable blockchain. Refreshing the page clears session-generated records.

For a production deployment, add:

1. PostgreSQL (or Supabase) persistence with migrations and transaction-safe writes.
2. Authentication, role-based permissions and MFA/PIN confirmation for both parties.
3. Server-side canonical record serialization, signing, immutable audit storage and backups.
4. A verified HUID data integration / authorised operator workflow; never claim a HUID is verified from a manually typed value alone.
5. A trusted gold-rate source with timestamp, location and rate provenance.
6. Proper assay workflow. Density is only a screening signal, not a final purity test.
7. Secure QR receipt URLs with access control and revocation policy.
8. Pilot validation of the expected-weight model, including hollow jewellery and design-specific cavity modelling.

## Design direction

Warm white surfaces, charcoal navigation, muted gold, restrained lavender, generous whitespace, compact data typography and a single purposeful 3D ornament visual. The interface is designed as a jewellery-business operating system, not an online jewellery storefront.
