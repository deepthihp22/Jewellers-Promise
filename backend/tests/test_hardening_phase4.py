"""Phase 4 hardening tests: Decimal edge cases, rollbacks, key rotation, RBAC, & concurrency."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import sqlite3
import pytest

from app.core import crypto
from app.core.crypto import SigningKeyManager, canonical_json_bytes, get_key_manager
from app.db import get_repository
from app.db.sqlite import DEMO_STORE_ID
from app.engines.billing import NewJewelleryBillingInput, calculate_new_jewellery_billing
from app.services.ledger import LedgerService
from tests.conftest import get_demo_token


def test_decimal_canonical_json_and_billing_refund_edge_case():
    raw = canonical_json_bytes({"amount": Decimal("1234.50"), "weight": Decimal("0.9160")})
    assert b'"1234.50"' in raw
    assert b'"0.9160"' in raw

    # Exchange credit exceeds gross invoice total -> negative final_payable (refund to customer)
    res = calculate_new_jewellery_billing(
        NewJewelleryBillingInput(
            gold_weight_g=Decimal("2.0000"),
            purity_karat="22K",
            applicable_rate_per_gram=Decimal("7800.00"),
            making_charge_type="NONE",
            exchange_credit_inr=Decimal("25000.00"),
        )
    )
    assert res.gross_invoice_total_inr == Decimal("16068.00")
    assert res.final_payable_amount_inr == Decimal("-8932.00")


def test_exchange_transaction_rollback_on_mid_insert_failure(client):
    repo = get_repository()
    with pytest.raises(sqlite3.IntegrityError):
        repo.create_exchange_transaction(
            transaction={
                "id": "tx-rb-1",
                "store_id": DEMO_STORE_ID,
                "customer_id": None,
                "customer_display_name": "Rollback Customer",
                "transaction_code": "TXN-RB-001",
                "transaction_type": "OLD_GOLD_BUY",
                "status": "FINALIZED",
                "currency": "INR",
                "gross_payable_inr": "1000.00",
                "gst_total_inr": "0.00",
                "exchange_credit_inr": "980.00",
                "net_settlement_inr": "980.00",
                "notes": None,
                "is_demo": 0,
                "created_by": "u1",
                "created_at": "2026-12-10T00:00:00Z",
                "updated_at": "2026-12-10T00:00:00Z",
            },
            item={
                "id": "ti-rb-1",
                "store_id": DEMO_STORE_ID,
                "transaction_id": "tx-rb-1",
                "inventory_item_id": None,
                "item_role": "INVALID_ROLE",  # CHECK constraint failure!
                "description": "Chain",
                "gross_weight_g": "1.0000",
                "stone_weight_g": "0.0000",
                "non_gold_weight_g": "0.0000",
                "net_weight_g": "1.0000",
                "tested_purity_fraction": "0.9160",
                "hallmark_karat": "22K",
                "huid": None,
                "gold_rate_per_gram": "7850.00",
                "making_charge_type": None,
                "making_charge_value": "0.00",
                "created_at": "2026-12-10T00:00:00Z",
            },
            breakdown={
                "id": "bd-rb-1",
                "store_id": DEMO_STORE_ID,
                "transaction_id": "tx-rb-1",
                "breakdown_kind": "OLD_GOLD_VALUATION",
                "gross_weight_g": "1.0000",
                "removed_non_gold_g": "0.0000",
                "net_gold_weight_g": "1.0000",
                "tested_purity_fraction": "0.9160",
                "fine_gold_content_g": "0.9160",
                "applicable_rate_per_gram": "7850.00",
                "indicative_gold_value_inr": "1000.00",
                "making_charges_inr": "0.00",
                "other_charges_inr": "0.00",
                "deductions_total_inr": "20.00",
                "taxable_value_inr": "0.00",
                "cgst_inr": "0.00",
                "sgst_inr": "0.00",
                "igst_inr": "0.00",
                "exchange_credit_inr": "980.00",
                "final_amount_inr": "980.00",
                "calculation_metadata": "{}",
                "created_at": "2026-12-10T00:00:00Z",
            },
            deductions=[],
        )
    # Must be completely rolled back
    assert repo.get_exchange_transaction(DEMO_STORE_ID, "tx-rb-1") is None


def test_rbac_blocks_customer_and_karigar_from_store_financials_and_ledger(client):
    customer_token = get_demo_token(client, role="customer", email="cust@jewellerspromise.demo")
    karigar_token = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")
    staff_token = get_demo_token(client, role="staff", email="staff@jewellerspromise.demo")

    for tok in (customer_token, karigar_token):
        assert client.get("/api/v1/ledger/records", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/v1/ledger/verify", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/v1/exchange/transactions", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/v1/dashboard/summary", headers={"Authorization": f"Bearer {tok}"}).status_code == 403

    # Only owner can rotate signing keys
    assert client.post("/api/v1/ledger/keys/rotate", headers={"Authorization": f"Bearer {staff_token}"}).status_code == 403


def test_signing_key_rotation_preserves_old_entry_verification(client, tmp_path):
    crypto._key_manager = SigningKeyManager(key_dir=tmp_path / "keys")
    try:
        owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
        headers = {"Authorization": f"Bearer {owner}"}

        # 1. Emit ledger event under initial active key
        inv = client.post(
            "/api/v1/inventory",
            headers=headers,
            json={
                "sku": "SKU-ROT-001",
                "name": "Rotation Test Ring",
                "category": "Ring",
                "purity_karat": "22K",
                "gross_weight_g": "5.0000",
                "stone_weight_g": "0.0000",
                "huid": "AB12CD",
            },
        )
        assert inv.status_code == 201, inv.text

        # 2. Rotate key
        rot = client.post("/api/v1/ledger/keys/rotate", headers=headers)
        assert rot.status_code == 201, rot.text
        new_key_id = rot.json()["key_id"]

        # 3. Emit manual rate override under new key
        rate = client.post(
            "/api/v1/rates/manual",
            headers=headers,
            json={"purity_karat": "22K", "rate_per_gram": "7990.00", "override_reason": "Evening desk update"},
        )
        assert rate.status_code == 201, rate.text

        # 4. Entire ledger chain (old v1 + new v2 entries) must verify cleanly
        ver = client.get("/api/v1/ledger/verify", headers=headers).json()
        assert ver["valid"] is True
        assert ver["total_records"] >= 3

        keys = client.get("/api/v1/ledger/keys", headers=headers).json()["items"]
        assert any(k["key_id"] == new_key_id and k["status"] == "ACTIVE" for k in keys)
        assert any(k["status"] == "ROTATED" for k in keys)

        # 5. Revoking a key invalidates verification for entries signed by that key
        get_key_manager().revoke_key(new_key_id)
        ver_after_revoke = client.get("/api/v1/ledger/verify", headers=headers).json()
        assert ver_after_revoke["valid"] is False
        assert "REVOKED" in ver_after_revoke["reason"]
    finally:
        crypto._key_manager = None


def test_concurrent_ledger_appends_maintain_strict_sequence_and_chain(client):
    repo = get_repository()
    svc = LedgerService(repo)

    def _append(idx: int):
        return svc.append_event(
            store_id=DEMO_STORE_ID,
            event_type="CONCURRENT_TEST",
            entity_type="test",
            entity_id=f"item-{idx}",
            actor_id="u-conc",
            actor_role="owner",
            description=f"Concurrent event {idx}",
            payload={"idx": idx},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_append, range(8)))

    seqs = sorted(r["sequence_no"] for r in results)
    assert seqs == list(range(1, 9))
    ver = svc.verify_chain(DEMO_STORE_ID)
    assert ver["valid"] is True
    assert ver["total_records"] == 8
