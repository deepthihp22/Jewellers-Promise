"""Phase 5 tests: Customers, Orders, Billing/Invoices, Partial Payments, Refunds, & Ledger integration."""

from decimal import Decimal
import sqlite3
import pytest

from app.db import get_repository
from app.db.sqlite import DEMO_STORE_ID
from app.services.ledger import LedgerService
from tests.conftest import get_demo_token


def test_customer_crud_privacy_masking_and_cross_store_isolation(client):
    staff = get_demo_token(client, role="staff", email="staff@jewellerspromise.demo")
    other_owner = get_demo_token(
        client,
        role="owner",
        store_id="99999999-9999-4999-8999-999999999999",
        email="other@store.demo",
    )

    created = client.post(
        "/api/v1/customers",
        headers={"Authorization": f"Bearer {staff}"},
        json={"display_name": "Lakshmi Devi", "phone": "+91 98765 43210", "preferred_language": "kn"},
    )
    assert created.status_code == 201, created.text
    cust = created.json()
    assert cust["display_name"] == "Lakshmi Devi"
    assert cust["phone_masked"].endswith("3210")
    assert "98765" not in cust["phone_masked"]

    # Search & update
    listed = client.get("/api/v1/customers?search=Lakshmi", headers={"Authorization": f"Bearer {staff}"}).json()
    assert listed["total"] == 1
    upd = client.patch(
        f"/api/v1/customers/{cust['id']}",
        headers={"Authorization": f"Bearer {staff}"},
        json={"display_name": "Lakshmi D."},
    )
    assert upd.status_code == 200
    assert upd.json()["display_name"] == "Lakshmi D."

    # Cross-store isolation
    assert client.get(f"/api/v1/customers/{cust['id']}", headers={"Authorization": f"Bearer {other_owner}"}).status_code == 404


def test_order_lifecycle_and_karigar_assignment(client):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    headers = {"Authorization": f"Bearer {owner}"}

    cust = client.post("/api/v1/customers", headers=headers, json={"display_name": "Ramesh K."}).json()
    job = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={"karigar_name": "Murugan S.", "design_name": "Custom Haram", "purity_karat": "22K", "issued_gold_g": "30.0000"},
    ).json()

    order = client.post(
        "/api/v1/orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "title": "Custom 22K Haram",
            "purity_karat": "22K",
            "estimated_weight_g": "30.0000",
            "wastage_allowance_g": "0.5000",
            "quoted_rate_per_gram_inr": "7931.00",
            "due_date": "2026-12-25",
        },
    )
    assert order.status_code == 201, order.text
    oid = order.json()["id"]
    assert order.json()["status"] == "DRAFT"

    # Invalid jump DRAFT -> COMPLETED rejected (409)
    bad = client.patch(f"/api/v1/orders/{oid}", headers=headers, json={"status": "COMPLETED"})
    assert bad.status_code == 409

    # Valid lifecycle + karigar assignment
    assert client.patch(f"/api/v1/orders/{oid}", headers=headers, json={"status": "CONFIRMED"}).json()["status"] == "CONFIRMED"
    in_prod = client.patch(
        f"/api/v1/orders/{oid}",
        headers=headers,
        json={"status": "IN_PRODUCTION", "karigar_job_card_id": job["id"]},
    )
    assert in_prod.status_code == 200
    assert in_prod.json()["karigar_job_card_id"] == job["id"]
    assert client.patch(f"/api/v1/orders/{oid}", headers=headers, json={"status": "READY"}).json()["status"] == "READY"
    assert client.patch(f"/api/v1/orders/{oid}", headers=headers, json={"status": "COMPLETED"}).json()["status"] == "COMPLETED"
    assert client.get("/api/v1/ledger/verify", headers=headers).json()["valid"] is True


def test_invoice_decimal_gst_discount_auth_partial_payments_and_refunds(client, db_path):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    staff = get_demo_token(client, role="staff", email="staff@jewellerspromise.demo")
    cust_role = get_demo_token(client, role="customer", email="cust@jewellerspromise.demo")

    cust = client.post(
        "/api/v1/customers",
        headers={"Authorization": f"Bearer {staff}"},
        json={"display_name": "Meenakshi S.", "phone": "9988776655"},
    ).json()

    inv_payload = {
        "customer_id": cust["id"],
        "supply_scope": "INTRA_STATE",
        "items": [
            {
                "description": "22K Bangle Pair",
                "purity_karat": "22K",
                "gold_weight_g": "10.0000",
                "wastage_g": "0.5000",
                "applicable_rate_per_gram_inr": "8000.00",
                "making_charge_type": "PERCENTAGE",
                "making_charge_value": "10.00",
                "stone_value_inr": "1000.00",
            }
        ],
        "discount_inr": "400.00",
        "exchange_credit_inr": "10000.00",
    }

    # Staff cannot authorize discount > 0 (403)
    assert (
        client.post(
            "/api/v1/billing/invoices",
            headers={"Authorization": f"Bearer {staff}"},
            json=inv_payload,
        ).status_code
        == 403
    )

    # Customer role blocked from billing/customers/orders (403)
    assert client.get("/api/v1/billing/invoices", headers={"Authorization": f"Bearer {cust_role}"}).status_code == 403
    assert client.get("/api/v1/customers", headers={"Authorization": f"Bearer {cust_role}"}).status_code == 403
    assert client.get("/api/v1/orders", headers={"Authorization": f"Bearer {cust_role}"}).status_code == 403

    # Owner creates invoice -> exact Decimal math:
    # gold = 10.5 * 8000 = 84000.00; making = 8400.00; stone = 1000.00 => subtotal = 93400.00
    # discount = 400.00 => taxable = 93000.00; CGST 1.5% = 1395.00; SGST 1.5% = 1395.00 => GST = 2790.00
    # gross = 95790.00; exchange_credit = 10000.00 => net_payable = 85790.00
    inv_resp = client.post(
        "/api/v1/billing/invoices",
        headers={"Authorization": f"Bearer {owner}"},
        json=inv_payload,
    )
    assert inv_resp.status_code == 201, inv_resp.text
    inv = inv_resp.json()
    assert Decimal(inv["subtotal_inr"]) == Decimal("93400.00")
    assert Decimal(inv["taxable_value_inr"]) == Decimal("93000.00")
    assert Decimal(inv["gst_total_inr"]) == Decimal("2790.00")
    assert Decimal(inv["net_payable_inr"]) == Decimal("85790.00")
    assert Decimal(inv["outstanding_balance_inr"]) == Decimal("85790.00")
    assert inv["status"] == "ISSUED"

    # Partial payment 1 (UPI_RECORDED) + duplicate idempotency replay
    p1 = client.post(
        f"/api/v1/billing/invoices/{inv['id']}/payments",
        headers={"Authorization": f"Bearer {staff}", "Idempotency-Key": "pay-1"},
        json={"payment_method": "UPI_RECORDED", "amount_inr": "50000.00", "reference_note": "UPI Ref 123"},
    )
    assert p1.status_code == 201, p1.text
    assert p1.json()["status"] == "PARTIALLY_PAID"
    assert Decimal(p1.json()["outstanding_balance_inr"]) == Decimal("35790.00")

    p1_dup = client.post(
        f"/api/v1/billing/invoices/{inv['id']}/payments",
        headers={"Authorization": f"Bearer {staff}", "Idempotency-Key": "pay-1"},
        json={"payment_method": "UPI_RECORDED", "amount_inr": "50000.00"},
    )
    assert p1_dup.status_code == 201
    assert Decimal(p1_dup.json()["paid_amount_inr"]) == Decimal("50000.00")

    # Overpayment rejected (422)
    over = client.post(
        f"/api/v1/billing/invoices/{inv['id']}/payments",
        headers={"Authorization": f"Bearer {staff}", "Idempotency-Key": "pay-over"},
        json={"payment_method": "CASH", "amount_inr": "40000.00"},
    )
    assert over.status_code == 422

    # Final payment -> PAID
    p2 = client.post(
        f"/api/v1/billing/invoices/{inv['id']}/payments",
        headers={"Authorization": f"Bearer {staff}", "Idempotency-Key": "pay-2"},
        json={"payment_method": "CASH", "amount_inr": "35790.00"},
    )
    assert p2.status_code == 201
    assert p2.json()["status"] == "PAID"
    assert Decimal(p2.json()["outstanding_balance_inr"]) == Decimal("0.00")

    # Staff cannot issue refund (403); owner can refund
    assert (
        client.post(
            f"/api/v1/billing/invoices/{inv['id']}/refunds",
            headers={"Authorization": f"Bearer {staff}", "Idempotency-Key": "ref-1"},
            json={"payment_method": "CASH", "amount_inr": "5000.00", "reason": "Adjustment"},
        ).status_code
        == 403
    )
    ref = client.post(
        f"/api/v1/billing/invoices/{inv['id']}/refunds",
        headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": "ref-1"},
        json={"payment_method": "CASH", "amount_inr": "5000.00", "reason": "Stone weight adjustment"},
    )
    assert ref.status_code == 201, ref.text
    assert Decimal(ref.json()["refunded_amount_inr"]) == Decimal("5000.00")
    assert Decimal(ref.json()["outstanding_balance_inr"]) == Decimal("5000.00")

    # Customer profile reflects linked invoice
    cust_detail = client.get(f"/api/v1/customers/{cust['id']}", headers={"Authorization": f"Bearer {owner}"}).json()
    assert len(cust_detail["invoices"]) == 1

    # Payments table is append-only
    conn = sqlite3.connect(str(db_path))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE payments SET amount_inr = '1.00' WHERE invoice_id = ?", (inv["id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM payments WHERE invoice_id = ?", (inv["id"],))
    finally:
        conn.close()

    assert client.get("/api/v1/ledger/verify", headers={"Authorization": f"Bearer {owner}"}).json()["valid"] is True


def test_invoice_rollback_if_ledger_fails(client, monkeypatch):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    cust = client.post(
        "/api/v1/customers",
        headers={"Authorization": f"Bearer {owner}"},
        json={"display_name": "Rollback Cust"},
    ).json()
    repo = get_repository()
    initial_count = len(repo.list_invoices(DEMO_STORE_ID))

    def _boom_bundle(**_kwargs):
        return [], lambda _s, _p: (_ for _ in ()).throw(RuntimeError("Simulated ledger failure"))

    monkeypatch.setattr(LedgerService, "build_ledger_bundle", staticmethod(_boom_bundle))
    with pytest.raises(RuntimeError, match="Simulated ledger failure"):
        client.post(
            "/api/v1/billing/invoices",
            headers={"Authorization": f"Bearer {owner}"},
            json={
                "customer_id": cust["id"],
                "items": [
                    {
                        "description": "Ring",
                        "purity_karat": "22K",
                        "gold_weight_g": "5.0000",
                        "applicable_rate_per_gram_inr": "8000.00",
                    }
                ],
            },
        )
    assert len(repo.list_invoices(DEMO_STORE_ID)) == initial_count
