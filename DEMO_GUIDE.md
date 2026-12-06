# DEMO GUIDE — Jewellers Promise (National Hackathon Walkthrough)

This guide defines the 12-step end-to-end live demonstration flow matching Section 11 of the Master Instruction.

## Pre-Demo Setup
1. Start FastAPI backend (`uvicorn app.main:app --port 8000`) with `DEMO_MODE=true` and SQLite initialized.
2. Start Next.js frontend (`npm run dev` on `http://localhost:3000`).
3. Confirm the header status pill shows **API connected** and demo seed data is clearly labeled.

## Live Demonstration Script

1. **Gold Exchange Creation (Jeweller)**  
   - Sign in as Jeweller (`owner` role). Navigate to **Gold exchange**.  
   - Enter `10.000 g` gross weight, `0.400 g` stone weight, `0.916` (22K) tested purity, `2%` melting-loss deduction with reason, and `₹7,850/g` rate.
2. **Authoritative Backend Calculation**  
   - Click **Calculate Quote** → backend returns `Decimal`-exact breakdown (`9.6000 g` net gold, `8.7936 g` fine gold, itemized deduction, net settlement).
3. **Digital Receipt Generation**  
   - Enter customer display name (`Anita R.`), click **Generate & Save Receipt**.  
   - Backend persists the transaction, signs an Ed25519 `certificate`, creates a `transaction_sessions` token, and opens the itemized receipt modal.
4. **Customer Mobile QR Verification**  
   - Scan or open the QR URL (`/verify/{token}`) on a mobile viewport (`375px`).  
   - Verify it displays `VALID` status, cryptographic hash/signature check, and itemized summary **without** exposing private customer phone/PII.
5. **Karigar Job Card Creation**  
   - Navigate to **Karigar jobs**. Create a job card for `Murugan S.` (`20.000 g` 22K gold issued, expected piece `18.2–18.8 g`, wastage allowance `0.500 g`).
6. **Karigar Handover Acknowledgement**  
   - Switch to `karigar` role (or confirm handover) to transition `Awaiting Confirmation → Issued`.
7. **Return & Scrap Recording**  
   - Record `17.100 g` returned finished piece + `1.300 g` recovered scrap.
8. **Neutral Variance Reconciliation**  
   - Backend `mass_conservation.py` computes `1.600 g` unexplained difference, flagging it neutrally for joint review without accusing the karigar.
9. **Joint Review & Settlement / Dispute**  
   - Add a review note and settle or mark disputed (`Settled` / `Disputed`), recording the event.
10. **Digital Ledger Audit**  
    - Open **Digital ledger**. Show the persisted SHA-256 hash-chained & Ed25519-signed events from steps 3, 5, 6, 7, and 9, then click **Verify chain** (`VALID`).
11. **AI Business Assistant Explanation**  
    - Open the AI Assistant and ask in English or Kannada to explain the latest exchange deduction or job-card variance (or verify the `Configuration Required` state if no API key is configured).
12. **Live Dashboard & Analytics**  
    - Return to **Overview** and **Reports** to show updated gold exchanged, transaction count, active job cards, and pending reconciliations sourced directly from SQLite.
