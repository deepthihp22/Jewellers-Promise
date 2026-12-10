"""Regression tests for critical payment & refund idempotency conflict detection."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from app.db.sqlite import DEMO_STORE_ID
from tests.conftest import get_demo_token


def _setup_invoice(client, headers):
    cust = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"display_name": "Idem Customer", "phone": "+919876543210"},
    )
    assert cust.status_code == 201, cust.text
    inv = client.post(
        "/api/v1/billing/invoices",
        headers=headers,
        json={
            "customer_id": cust.json()["id"],
            "supply_scope": "INTRA_STATE",
            "items": [
                {
                    "description": "22K Chain",
                    "purity_karat": "22K",
                    "gold_weight_g": "10.0000",
                    "wastage_g": "0.0000",
                    "applicable_rate_per_gram_inr": "8000.00",
                    "making_charge_type": "FLAT",
                    "making_charge_value": "2000.00",
                }
            ],
        },
    )
    assert inv.status_code == 201, inv.text
    return inv.json()


def test_payment_and_refund_idempotency_replay_and_409_conflict(client):
    owner_token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {owner_token}"}
    inv = _setup_invoice(client, headers)
    inv_id = inv["id"]

    # 1. First payment succeeds (201)
    p1 = client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers={**headers, "Idempotency-Key": "pay-idem-1"},
        json={"payment_method": "UPI_RECORDED", "amount_inr": "10000.00", "reference_note": "Ref-A"},
    )
    assert p1.status_code == 201, p1.text
    assert Decimal(p1.json()["paid_amount_inr"]) == Decimal("10000.00")
    assert len(p1.json()["payments"]) == 1

    # 2. Identical retry (including equivalent Decimal "10000" and omitted reference_note) replays safely
    p1_retry = client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers={**headers, "Idempotency-Key": "pay-idem-1"},
        json={"payment_method": "UPI_RECORDED", "amount_inr": "10000"},
    )
    assert p1_retry.status_code == 201, p1_retry.text
    assert Decimal(p1_retry.json()["paid_amount_inr"]) == Decimal("10000.00")
    assert len(p1_retry.json()["payments"]) == 1

    # 3. Same key with different amount -> 409 CONFLICT
    p1_diff_amt = client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers={**headers, "Idempotency-Key": "pay-idem-1"},
        json={"payment_method": "UPI_RECORDED", "amount_inr": "12000.00", "reference_note": "Ref-A"},
    )
    assert p1_diff_amt.status_code == 409, p1_diff_amt.text

    # 4. Same key with different payment_method -> 409 CONFLICT
    p1_diff_method = client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers={**headers, "Idempotency-Key": "pay-idem-1"},
        json={"payment_method": "CASH", "amount_inr": "10000.00", "reference_note": "Ref-A"},
    )
    assert p1_diff_method.status_code == 409, p1_diff_method.text

    # 5. Different idempotency key succeeds
    p2 = client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers={**headers, "Idempotency-Key": "pay-idem-2"},
        json={"payment_method": "CASH", "amount_inr": "5000.00"},
    )
    assert p2.status_code == 201, p2.text
    assert Decimal(p2.json()["paid_amount_inr"]) == Decimal("15000.00")
    assert len(p2.json()["payments"]) == 2

    # 6. Cross-endpoint reuse of payment idempotency key on refund -> 409 CONFLICT
    cross_ref = client.post(
        f"/api/v1/billing/invoices/{inv_id}/refunds",
        headers={**headers, "Idempotency-Key": "pay-idem-1"},
        json={"payment_method": "UPI_RECORDED", "amount_inr": "10000.00", "reason": "Ref-A"},
    )
    assert cross_ref.status_code == 409, cross_ref.text

    # 7. Refund first request, identical retry, and different-payload conflict
    r1 = client.post(
        f"/api/v1/billing/invoices/{inv_id}/refunds",
        headers={**headers, "Idempotency-Key": "ref-idem-1"},
        json={"payment_method": "CASH", "amount_inr": "2000.00", "reason": "Customer return"},
    )
    assert r1.status_code == 201, r1.text
    assert Decimal(r1.json()["refunded_amount_inr"]) == Decimal("2000.00")

    r1_retry = client.post(
        f"/api/v1/billing/invoices/{inv_id}/refunds",
        headers={**headers, "Idempotency-Key": "ref-idem-1"},
        json={"payment_method": "CASH", "amount_inr": "2000", "reason": "Customer return"},
    )
    assert r1_retry.status_code == 201, r1_retry.text
    assert Decimal(r1_retry.json()["refunded_amount_inr"]) == Decimal("2000.00")

    r1_conflict = client.post(
        f"/api/v1/billing/invoices/{inv_id}/refunds",
        headers={**headers, "Idempotency-Key": "ref-idem-1"},
        json={"payment_method": "CASH", "amount_inr": "3000.00", "reason": "Customer return"},
    )
    assert r1_conflict.status_code == 409, r1_conflict.text

    # 8. Ledger remains valid and consistent
    verify = client.get("/api/v1/ledger/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True


def test_concurrent_duplicate_payment_requests_do_not_double_charge(client):
    owner_token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {owner_token}"}
    inv = _setup_invoice(client, headers)
    inv_id = inv["id"]

    def _send_payment(_i):
        return client.post(
            f"/api/v1/billing/invoices/{inv_id}/payments",
            headers={**headers, "Idempotency-Key": "concurrent-pay-key"},
            json={"payment_method": "CASH", "amount_inr": "4000.00", "reference_note": "Concurrent"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(_send_payment, range(4)))

    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    final_inv = client.get(f"/api/v1/billing/invoices/{inv_id}", headers=headers).json()
    assert Decimal(final_inv["paid_amount_inr"]) == Decimal("4000.00")
    assert len(final_inv["payments"]) == 1


def test_concurrent_duplicate_refund_requests_do_not_double_refund(client):
    owner_token = get_demo_token(client, role="owner", store_id=DEMO_STORE_ID)
    headers = {"Authorization": f"Bearer {owner_token}"}
    inv = _setup_invoice(client, headers)
    inv_id = inv["id"]

    pay = client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers={**headers, "Idempotency-Key": "pre-refund-pay"},
        json={"payment_method": "CASH", "amount_inr": "10000.00"},
    )
    assert pay.status_code == 201, pay.text
    pre_outstanding = Decimal(pay.json()["outstanding_balance_inr"])

    def _send_refund(_i):
        return client.post(
            f"/api/v1/billing/invoices/{inv_id}/refunds",
            headers={**headers, "Idempotency-Key": "concurrent-ref-key"},
            json={"payment_method": "CASH", "amount_inr": "2500.00", "reason": "Duplicate return"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(_send_refund, range(4)))

    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    final_inv = client.get(f"/api/v1/billing/invoices/{inv_id}", headers=headers).json()
    refund_rows = [p for p in final_inv["payments"] if p["entry_kind"] == "REFUND"]
    assert len(refund_rows) == 1
    assert Decimal(final_inv["refunded_amount_inr"]) == Decimal("2500.00")
    assert Decimal(final_inv["outstanding_balance_inr"]) == pre_outstanding + Decimal("2500.00")

    # Verify ledger has exactly one REFUND_RECORDED event for this invoice
    records = client.get("/api/v1/ledger/records?limit=200", headers=headers).json()["items"]
    refund_events = [
        r for r in records if r["entity_id"] == inv_id and r["event_type"] == "REFUND_RECORDED"
    ]
    assert len(refund_events) == 1

    # Reusing same key with different refund amount or different reason -> 409 CONFLICT
    diff_amt = client.post(
        f"/api/v1/billing/invoices/{inv_id}/refunds",
        headers={**headers, "Idempotency-Key": "concurrent-ref-key"},
        json={"payment_method": "CASH", "amount_inr": "3000.00", "reason": "Duplicate return"},
    )
    assert diff_amt.status_code == 409, diff_amt.text

    diff_reason = client.post(
        f"/api/v1/billing/invoices/{inv_id}/refunds",
        headers={**headers, "Idempotency-Key": "concurrent-ref-key"},
        json={"payment_method": "CASH", "amount_inr": "2500.00", "reason": "Changed reason"},
    )
    assert diff_reason.status_code == 409, diff_reason.text


def test_ledger_manual_append_rbac_and_audit_read_permissions(client):
    owner_h = {"Authorization": f"Bearer {get_demo_token(client, role='owner', store_id=DEMO_STORE_ID)}"}
    manager_h = {"Authorization": f"Bearer {get_demo_token(client, role='manager', store_id=DEMO_STORE_ID)}"}
    staff_h = {"Authorization": f"Bearer {get_demo_token(client, role='staff', store_id=DEMO_STORE_ID)}"}
    auditor_h = {"Authorization": f"Bearer {get_demo_token(client, role='auditor', store_id=DEMO_STORE_ID)}"}

    payload = {
        "event_type": "MANUAL_AUDIT_NOTE",
        "entity_type": "store",
        "entity_id": DEMO_STORE_ID,
        "description": "Manual verification note",
        "payload": {"note": "checked"},
    }

    # Owner and manager allowed (201)
    assert client.post("/api/v1/ledger/records", headers=owner_h, json=payload).status_code == 201
    assert client.post("/api/v1/ledger/records", headers=manager_h, json=payload).status_code == 201

    # Staff and auditor denied manual append (403)
    assert client.post("/api/v1/ledger/records", headers=staff_h, json=payload).status_code == 403
    assert client.post("/api/v1/ledger/records", headers=auditor_h, json=payload).status_code == 403

    # Auditor retains read and verification permissions
    assert client.get("/api/v1/ledger/records", headers=auditor_h).status_code == 200
    assert client.get("/api/v1/ledger/verify", headers=auditor_h).status_code == 200
    assert client.get("/api/v1/ledger/checkpoints", headers=auditor_h).status_code == 200
    assert client.get("/api/v1/ledger/keys", headers=auditor_h).status_code == 200

    # Staff can still trigger automatic ledger appends via normal business workflows
    cust = client.post(
        "/api/v1/customers",
        headers=staff_h,
        json={"display_name": "Staff Auto Ledger", "phone": "+919123456789"},
    )
    assert cust.status_code == 201
    order = client.post(
        "/api/v1/orders",
        headers=staff_h,
        json={
            "customer_id": cust.json()["id"],
            "title": "Staff Order",
            "purity_karat": "22K",
            "estimated_weight_g": "5.0000",
            "quoted_rate_per_gram_inr": "7500.00",
        },
    )
    assert order.status_code == 201, order.text
    verify = client.get("/api/v1/ledger/verify", headers=auditor_h).json()
    assert verify["valid"] is True
