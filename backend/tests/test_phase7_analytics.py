"""Phase 7 tests: Deterministic BI & Reconciliation Engine, RBAC, tenant isolation, & pagination."""

from decimal import Decimal
import sqlite3
from uuid import uuid4

from app.db.sqlite import DEMO_KARIGAR_ID
from tests.conftest import get_demo_token


def test_analytics_empty_store_and_rbac_and_tenant_isolation(client):
    empty_store_id = "99999999-9999-4999-8999-999999999998"
    empty_owner = get_demo_token(client, role="owner", store_id=empty_store_id, email="empty@store.demo")
    auditor = get_demo_token(client, role="auditor", email="auditor@jewellerspromise.demo")
    staff = get_demo_token(client, role="staff", email="staff@jewellerspromise.demo")
    karigar = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")
    customer = get_demo_token(client, role="customer", email="cust@jewellerspromise.demo")

    # RBAC: staff, karigar, customer blocked (403); auditor allowed (200)
    for tok in (staff, karigar, customer):
        assert client.get("/api/v1/analytics/overview", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/v1/analytics/reconciliation", headers={"Authorization": f"Bearer {tok}"}).status_code == 403

    assert client.get("/api/v1/analytics/overview", headers={"Authorization": f"Bearer {auditor}"}).status_code == 200

    # Empty store returns clean zero summaries & 0 findings
    ov = client.get("/api/v1/analytics/overview", headers={"Authorization": f"Bearer {empty_owner}"}).json()
    assert ov["store_id"] == empty_store_id
    assert ov["findings_summary"]["total"] == 0
    assert ov["ledger_integrity"]["cryptographically_valid"] is True
    assert ov["billing_summary"]["total_invoices"] == 0


def test_gold_discrepancy_karigar_and_payment_reconciliation_and_pagination(client, db_path):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    karigar = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")
    headers = {"Authorization": f"Bearer {owner}"}

    # 1. Create overdue job with excessive shortage after return + reconcile
    job = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "karigar_name": "Murugan S.",
            "karigar_user_id": DEMO_KARIGAR_ID,
            "design_name": "Heavy Necklace",
            "purity_karat": "22K",
            "issued_gold_g": "20.0000",
            "wastage_allowance_g": "0.2000",
            "due_date": "2020-01-01",  # overdue
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/confirmations", headers=headers, json={"pin": "1234"})
    client.post(
        f"/api/v1/jobs/{job['id']}/confirmations",
        headers={"Authorization": f"Bearer {karigar}"},
        json={"pin": "5678"},
    )
    client.post(
        f"/api/v1/jobs/{job['id']}/return",
        headers=headers,
        json={"returned_piece_g": "17.0000", "recovered_scrap_g": "0.5000", "documented_process_loss_g": "0.1000"},
    )
    client.post(f"/api/v1/jobs/{job['id']}/reconcile", headers=headers, json={"gold_rate_per_gram_inr": "8650.00"})

    gold_res = client.get("/api/v1/analytics/gold-discrepancies", headers=headers).json()
    assert gold_res["summary"]["finding_count"] >= 1
    assert any(f["detection_rule"] == "FINE_GOLD_CONSERVATION_VARIANCE" for f in gold_res["findings"])

    karigar_res = client.get("/api/v1/analytics/karigar-reconciliation", headers=headers).json()
    assert any(f["detection_rule"] == "OVERDUE_KARIGAR_JOB" for f in karigar_res["findings"])

    # 2. Create invoice + partial payment -> check payment reconciliation summary
    cust = client.post("/api/v1/customers", headers=headers, json={"display_name": "BI Test Customer"}).json()
    inv = client.post(
        "/api/v1/billing/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "items": [
                {
                    "description": "22K Ring",
                    "purity_karat": "22K",
                    "gold_weight_g": "5.0000",
                    "applicable_rate_per_gram_inr": "8000.00",
                    "making_charge_type": "NONE",
                }
            ],
        },
    ).json()
    client.post(
        f"/api/v1/billing/invoices/{inv['id']}/payments",
        headers={**headers, "Idempotency-Key": "bi-pay-1"},
        json={"payment_method": "CASH", "amount_inr": "10000.00"},
    )
    pay_res = client.get("/api/v1/analytics/payment-reconciliation", headers=headers).json()
    assert Decimal(pay_res["summary"]["total_paid_inr"]) == Decimal("10000.00")
    assert pay_res["summary"]["finding_count"] == 0
    assert pay_res["summary"]["by_status"]["PARTIALLY_PAID"] == 1

    # 3. Inject corrupted inventory net weight & unlogged invoice in DB -> verify anomaly & ledger consistency detection
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("UPDATE inventory_items SET net_weight_g = '1.0000' WHERE id = 'inv-demo-1'")
        conn.execute(
            """INSERT INTO invoices (
                 id, store_id, invoice_number, customer_id, supply_scope, billing_mode,
                 subtotal_inr, discount_inr, taxable_value_inr, cgst_inr, sgst_inr, igst_inr,
                 gst_total_inr, gst_policy_version, gross_total_inr, exchange_credit_inr,
                 net_payable_inr, paid_amount_inr, refunded_amount_inr, outstanding_balance_inr,
                 status, created_at, updated_at
               ) VALUES (
                 ?, ?, 'INV-UNLOGGED-1', ?, 'INTRA_STATE', 'STANDARD_NEW_JEWELLERY',
                 '1000.00', '0.00', '1000.00', '15.00', '15.00', '0.00',
                 '30.00', 'policy v1', '1030.00', '0.00',
                 '1030.00', '0.00', '0.00', '1030.00',
                 'ISSUED', '2026-12-10T00:00:00Z', '2026-12-10T00:00:00Z'
               )""",
            (str(uuid4()), inv["store_id"], cust["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    inv_anom = client.get("/api/v1/analytics/inventory-anomalies", headers=headers).json()
    assert any(f["detection_rule"] == "INVENTORY_WEIGHT_ARITHMETIC_MISMATCH" for f in inv_anom["findings"])

    ledger_con = client.get("/api/v1/analytics/ledger-consistency", headers=headers).json()
    assert ledger_con["cryptographic_verification"]["valid"] is True
    assert ledger_con["business_consistency"]["consistent"] is False
    assert any(f["detection_rule"] == "MISSING_INVOICE_LEDGER_ENTRY" for f in ledger_con["findings"])

    # 4. Pagination & category filter on /reconciliation
    paged = client.get("/api/v1/analytics/reconciliation?limit=2&offset=0", headers=headers).json()
    assert len(paged["items"]) == 2
    assert paged["total"] >= 4
    filtered = client.get("/api/v1/analytics/reconciliation?category=GOLD_DISCREPANCY", headers=headers).json()
    assert all(f["category"] == "GOLD_DISCREPANCY" for f in filtered["items"])
