"""Phase 8 tests: Analytics accuracy, deterministic finding IDs, evidence traceability,
ledger coverage, single-pass snapshot queries, date filtering, pagination, and PII safety.
"""

from app.db import get_repository
from app.db.sqlite import DEMO_STORE_ID
from app.services import analytics as analytics_service
from tests.conftest import get_demo_token


def _create_customer(client, headers, name="Asha Rao", phone="+919876543210"):
    res = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"display_name": name, "phone": phone},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _create_invoice(client, headers, customer_id, weight_g="10.0000", rate="7200.00"):
    res = client.post(
        "/api/v1/billing/invoices",
        headers=headers,
        json={
            "customer_id": customer_id,
            "supply_scope": "INTRA_STATE",
            "items": [
                {
                    "description": "22K Gold Ring",
                    "purity_karat": "22K",
                    "gold_weight_g": weight_g,
                    "wastage_g": "0.0000",
                    "applicable_rate_per_gram_inr": rate,
                    "making_charge_type": "PER_GRAM",
                    "making_charge_value": "500.00",
                    "stone_value_inr": "0.00",
                }
            ],
            "discount_inr": "0.00",
            "exchange_credit_inr": "0.00",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_deterministic_finding_id_and_rule_version(client):
    token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {token}"}

    # Create an inventory item and set huid_status = 'EXTERNALLY_VERIFIED' to trigger a deterministic finding
    inv_res = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "sku": "P8-RING-01",
            "name": "22K Test Ring",
            "category": "RING",
            "purity_karat": "22K",
            "gross_weight_g": "10.000",
            "stone_weight_g": "0.000",
            "huid": "AB12CD",
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    item_id = inv_res.json()["item"]["id"]
    repo = get_repository()
    with repo._connect() as conn:
        conn.execute(
            "UPDATE inventory_items SET huid_status = 'EXTERNALLY_VERIFIED' WHERE id = ?",
            (item_id,),
        )
        conn.commit()

    r1 = client.get("/api/v1/analytics/inventory-anomalies", headers=headers).json()
    r2 = client.get("/api/v1/analytics/inventory-anomalies", headers=headers).json()

    assert r1["summary"]["finding_count"] >= 1
    ids_1 = [f["finding_id"] for f in r1["findings"]]
    ids_2 = [f["finding_id"] for f in r2["findings"]]
    assert ids_1 == ids_2
    for f in r1["findings"]:
        assert f["rule_version"] == "1.0"
        assert len(f["evidence_references"]) >= 1


def test_false_positive_prevention_normal_workflows(client):
    token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Normal PARTIALLY_PAID invoice -> 0 payment reconciliation findings
    cust_id = _create_customer(client, headers, name="Priya Sharma", phone="+919988776655")
    inv = _create_invoice(client, headers, cust_id)
    pay_res = client.post(
        f"/api/v1/billing/invoices/{inv['id']}/payments",
        headers={**headers, "Idempotency-Key": "p8-pay-partial-1"},
        json={
            "amount_inr": "5000.00",
            "payment_method": "UPI_RECORDED",
            "reference_note": "UPI-P8-001",
        },
    )
    assert pay_res.status_code == 201, pay_res.text
    assert pay_res.json()["status"] == "PARTIALLY_PAID"

    pay_recon = client.get("/api/v1/analytics/payment-reconciliation", headers=headers).json()
    assert pay_recon["summary"]["finding_count"] == 0

    # 2. Normal AWAITING_CONFIRMATION karigar job with only 1 party confirmed -> 0 karigar findings
    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "karigar_name": "Ramesh",
            "design_name": "BANGLE",
            "issued_gold_g": "20.000",
            "purity_karat": "22K",
            "wastage_allowance_g": "0.400",
            "due_date": "2099-12-31",
        },
    )
    assert job_res.status_code == 201, job_res.text
    job_id = job_res.json()["id"]

    repo = get_repository()
    with repo._connect() as conn:
        conn.execute(
            "UPDATE karigar_job_cards SET status = 'AWAITING_CONFIRMATION' WHERE id = ?",
            (job_id,),
        )
        conn.commit()

    karigar_recon = client.get("/api/v1/analytics/karigar-reconciliation", headers=headers).json()
    assert karigar_recon["summary"]["finding_count"] == 0

    # 3. CANCELLED invoice with 0.00 collected -> 0 payment findings
    inv2 = _create_invoice(client, headers, cust_id, weight_g="5.0000")
    with repo._connect() as conn:
        conn.execute(
            "UPDATE invoices SET status = 'CANCELLED' WHERE id = ?",
            (inv2["id"],),
        )
        conn.commit()

    pay_recon_2 = client.get("/api/v1/analytics/payment-reconciliation", headers=headers).json()
    assert pay_recon_2["summary"]["finding_count"] == 0


def test_new_detection_rules_and_pii_exclusion(client):
    token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. INVOICE_STATUS_BALANCE_CONTRADICTION: PAID invoice with outstanding > 0
    secret_name = "SensitiveCustomerNameXYZ"
    secret_phone = "+919111222333"
    cust_id = _create_customer(client, headers, name=secret_name, phone=secret_phone)
    inv = _create_invoice(client, headers, cust_id)

    repo = get_repository()
    with repo._connect() as conn:
        conn.execute(
            "UPDATE invoices SET status = 'PAID' WHERE id = ?",
            (inv["id"],),
        )
        conn.commit()

    pay_recon = client.get("/api/v1/analytics/payment-reconciliation", headers=headers).json()
    assert any(
        f["detection_rule"] == "INVOICE_STATUS_BALANCE_CONTRADICTION"
        and f["affected_record_id"] == inv["id"]
        for f in pay_recon["findings"]
    )

    # 2. UNVERIFIED_EXTERNAL_HUID_CLAIM: valid HUID syntax claiming EXTERNALLY_VERIFIED
    inv_item = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "sku": "P8-NECK-01",
            "name": "22K Necklace",
            "category": "NECKLACE",
            "purity_karat": "22K",
            "gross_weight_g": "15.000",
            "stone_weight_g": "0.000",
            "huid": "AB12CD",
        },
    )
    assert inv_item.status_code == 201, inv_item.text
    item_id = inv_item.json()["item"]["id"]
    with repo._connect() as conn:
        conn.execute(
            "UPDATE inventory_items SET huid_status = 'EXTERNALLY_VERIFIED' WHERE id = ?",
            (item_id,),
        )
        conn.commit()

    inv_anom = client.get("/api/v1/analytics/inventory-anomalies", headers=headers).json()
    assert any(
        f["detection_rule"] == "UNVERIFIED_EXTERNAL_HUID_CLAIM"
        and f["affected_record_id"] == item_id
        for f in inv_anom["findings"]
    )

    # 3. MISSING_MATERIAL_RETURN_EVENT: RETURNED job with returned_gold_g > 0 and no RETURN event
    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "karigar_name": "Suresh",
            "design_name": "CHAIN",
            "issued_gold_g": "12.000",
            "purity_karat": "22K",
            "wastage_allowance_g": "0.180",
            "due_date": "2099-12-31",
        },
    )
    assert job_res.status_code == 201, job_res.text
    job_id = job_res.json()["id"]
    with repo._connect() as conn:
        conn.execute(
            "UPDATE karigar_job_cards SET status = 'RETURNED', returned_piece_g = '11.800' WHERE id = ?",
            (job_id,),
        )
        conn.commit()

    gold_recon = client.get("/api/v1/analytics/gold-discrepancies", headers=headers).json()
    assert any(
        f["detection_rule"] == "MISSING_MATERIAL_RETURN_EVENT"
        and f["affected_record_id"] == job_id
        for f in gold_recon["findings"]
    )

    # 4. Verify zero customer PII leaks across combined reconciliation findings
    all_recon = client.get("/api/v1/analytics/reconciliation?limit=200", headers=headers).json()
    serialized = str(all_recon)
    assert secret_name not in serialized
    assert secret_phone not in serialized


def test_ledger_coverage_all_entity_types(client):
    token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {token}"}

    cust_id = _create_customer(client, headers, name="Kiran", phone="+919000111222")
    order_res = client.post(
        "/api/v1/orders",
        headers=headers,
        json={
            "customer_id": cust_id,
            "title": "Custom Ring",
            "purity_karat": "22K",
            "estimated_weight_g": "8.0000",
            "quoted_rate_per_gram_inr": "7200.00",
            "due_date": "2099-12-31",
        },
    )
    assert order_res.status_code == 201, order_res.text
    order_id = order_res.json()["id"]

    inv_res = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "sku": "P8-LEDGER-01",
            "name": "22K Ledger Ring",
            "category": "RING",
            "purity_karat": "22K",
            "gross_weight_g": "8.000",
            "stone_weight_g": "0.000",
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    item_id = inv_res.json()["item"]["id"]

    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "karigar_name": "Mahesh",
            "design_name": "RING",
            "issued_gold_g": "8.000",
            "purity_karat": "22K",
            "wastage_allowance_g": "0.120",
            "due_date": "2099-12-31",
        },
    )
    assert job_res.status_code == 201, job_res.text
    job_id = job_res.json()["id"]

    invoice = _create_invoice(client, headers, cust_id, weight_g="8.0000")
    invoice_id = invoice["id"]
    pay_res = client.post(
        f"/api/v1/billing/invoices/{invoice_id}/payments",
        headers={**headers, "Idempotency-Key": "p8-pay-ledger-1"},
        json={
            "amount_inr": "1000.00",
            "payment_method": "CASH",
        },
    )
    assert pay_res.status_code == 201, pay_res.text
    payment_id = pay_res.json()["payments"][0]["id"]

    # Simulate missing ledger entries via snapshot (ledger_entries table is append-only)
    repo = get_repository()
    snap = analytics_service.load_store_snapshot(repo, DEMO_STORE_ID)
    for it in snap.inventory:
        if it["id"] == item_id:
            it["is_demo"] = 0
    snap.ledger_entries = [
        e
        for e in snap.ledger_entries
        if e.get("entity_id") not in {job_id, order_id, item_id, invoice_id}
    ]

    ledger_report = analytics_service.analyze_ledger_consistency(repo, DEMO_STORE_ID, snapshot=snap)
    rules_found = {f["detection_rule"] for f in ledger_report["findings"]}
    assert "MISSING_JOB_LEDGER_ENTRY" in rules_found
    assert "MISSING_ORDER_LEDGER_ENTRY" in rules_found
    assert "MISSING_INVENTORY_LEDGER_ENTRY" in rules_found
    assert "MISSING_INVOICE_LEDGER_ENTRY" in rules_found
    assert "MISSING_PAYMENT_LEDGER_ENTRY" in rules_found


def test_single_pass_snapshot_query_efficiency(client, monkeypatch):
    token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {token}"}

    repo = get_repository()
    counts = {"jobs": 0, "invoices": 0}
    orig_jobs = repo.list_job_cards
    orig_invoices = repo.list_invoices

    def counted_jobs(*args, **kwargs):
        counts["jobs"] += 1
        return orig_jobs(*args, **kwargs)

    def counted_invoices(*args, **kwargs):
        counts["invoices"] += 1
        return orig_invoices(*args, **kwargs)

    monkeypatch.setattr(repo, "list_job_cards", counted_jobs)
    monkeypatch.setattr(repo, "list_invoices", counted_invoices)

    ov = client.get("/api/v1/analytics/overview", headers=headers)
    assert ov.status_code == 200, ov.text
    assert counts["jobs"] == 1
    assert counts["invoices"] == 1

    counts["jobs"] = 0
    counts["invoices"] = 0
    rec = client.get("/api/v1/analytics/reconciliation", headers=headers)
    assert rec.status_code == 200, rec.text
    assert counts["jobs"] == 1
    assert counts["invoices"] == 1


def test_date_filtering_pagination_and_rbac(client):
    owner_token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # Create 2 inventory items with net_weight mismatch to generate >= 2 findings
    repo = get_repository()
    for idx in range(2):
        res = client.post(
            "/api/v1/inventory",
            headers=owner_headers,
            json={
                "sku": f"P8-PAGE-{idx}",
                "name": f"22K Page Ring {idx}",
                "category": "RING",
                "purity_karat": "22K",
                "gross_weight_g": "5.000",
                "stone_weight_g": "0.000",
            },
        )
        assert res.status_code == 201, res.text
        item_id = res.json()["item"]["id"]
        with repo._connect() as conn:
            conn.execute(
                "UPDATE inventory_items SET net_weight_g = '4.000' WHERE id = ?",
                (item_id,),
            )
            conn.commit()

    # Future since filter excludes today's records
    future_ov = client.get("/api/v1/analytics/overview?since=2099-01-01", headers=owner_headers).json()
    assert future_ov["inventory_summary"]["total_items"] == 0

    future_rec = client.get("/api/v1/analytics/reconciliation?since=2099-01-01", headers=owner_headers).json()
    assert future_rec["total"] == 0

    # Pagination boundary: limit=1, offset=1
    page = client.get("/api/v1/analytics/reconciliation?limit=1&offset=1", headers=owner_headers).json()
    assert page["limit"] == 1
    assert page["offset"] == 1
    assert len(page["items"]) == 1
    assert page["total"] >= 2

    # RBAC: staff/karigar/customer denied (403)
    for denied_role in ("staff", "karigar", "customer"):
        denied_token = get_demo_token(client, role=denied_role, store_id=DEMO_STORE_ID)
        resp = client.get(
            "/api/v1/analytics/overview",
            headers={"Authorization": f"Bearer {denied_token}"},
        )
        assert resp.status_code == 403
