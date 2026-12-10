"""Integration tests for Phase 1 FastAPI endpoints, RBAC, IDOR, idempotency, and persistence."""

from pathlib import Path

from app.db import reset_repository
from app.db.sqlite import DEMO_STORE_ID, SQLiteRepository
from app.main import create_app
from tests.conftest import ASGISyncClient, get_demo_token


def test_health_ready_version_and_protected_metrics(client: ASGISyncClient):
    h = client.get("/health")
    assert h.status_code == 200
    assert "lyzr_configured" not in h.json()
    assert "gemini_configured" not in h.json()

    v1_health = client.get("/api/v1/health")
    assert v1_health.status_code == 200
    assert v1_health.json()["db_mode"] == "sqlite"
    assert client.get("/ready").status_code == 200
    assert client.get("/version").status_code == 200

    # /metrics requires owner/manager/auditor
    assert client.get("/metrics").status_code == 401
    staff_token = get_demo_token(client, role="staff", email="staff@jewellerspromise.demo")
    assert (
        client.get("/metrics", headers={"Authorization": f"Bearer {staff_token}"}).status_code
        == 403
    )
    owner_token = get_demo_token(client, role="owner")
    assert (
        client.get("/metrics", headers={"Authorization": f"Bearer {owner_token}"}).status_code
        == 200
    )


def test_auth_roles_and_rates(client: ASGISyncClient):
    for role in ("owner", "manager", "staff", "karigar", "customer", "auditor"):
        tok = get_demo_token(client, role=role, email=f"{role}@jewellerspromise.demo")
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert me.status_code == 200
        assert me.json()["role"] == role

    staff_tok = get_demo_token(client, role="staff", email="staff@jewellerspromise.demo")
    # Staff cannot override gold rate
    r_forbidden = client.post(
        "/api/v1/rates/manual",
        headers={"Authorization": f"Bearer {staff_tok}"},
        json={"purity_karat": "22K", "rate_per_gram": "7900.00", "override_reason": "Test"},
    )
    assert r_forbidden.status_code == 403
    assert r_forbidden.json()["error_code"] == "FORBIDDEN"

    owner_tok = get_demo_token(client, role="owner")
    r_ok = client.post(
        "/api/v1/rates/manual",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={"purity_karat": "22K", "rate_per_gram": "7950.00", "override_reason": "Morning MCX"},
    )
    assert r_ok.status_code == 201
    assert r_ok.json()["status"] == "MANUAL"


def test_exchange_quote_paired_billing_and_idempotency(client: ASGISyncClient):
    owner_tok = get_demo_token(client, role="owner")
    headers = {"Authorization": f"Bearer {owner_tok}"}

    quote_payload = {
        "gross_weight": "10.0000",
        "weight_unit": "g",
        "stone_weight": "0.4000",
        "other_non_gold_weight": "0.0000",
        "tested_purity_value": "0.916",
        "tested_purity_format": "FRACTION",
        "hallmark_claimed_karat": "22K",
        "applicable_rate_per_gram": "7850.00",
        "rate_status": "DEMO",
        "deductions": [
            {
                "label": "Melting loss",
                "deduction_type": "MELTING",
                "percentage_of_gold_value": "2.00",
                "disclosed_to_customer": True,
                "reason": "Crucible allowance",
            }
        ],
        "paired_new_jewellery": {
            "description": "New 22K Necklace",
            "gold_weight_g": "15.0000",
            "purity_karat": "22K",
            "applicable_rate_per_gram": "7500.00",
            "making_charge_type": "PERCENTAGE",
            "making_charge_value": "10",
            "supply_scope": "INTRA_STATE",
        },
    }

    q = client.post("/api/v1/exchange/quote", headers=headers, json=quote_payload)
    assert q.status_code == 200
    q_data = q.json()
    assert "net_exchange_value_inr" in q_data
    assert "deductions_total_inr" in q_data
    assert "calculation_steps" in q_data
    assert q_data["paired_billing"] is not None
    assert q_data["paired_billing"]["total_gst_inr"] == "3712.50"

    tx_payload = {
        **quote_payload,
        "customer_display_name": "Kavitha M.",
        "item_description": "Old 22K Bangles",
    }

    # Missing Idempotency-Key -> 400
    no_key = client.post("/api/v1/exchange/transactions", headers=headers, json=tx_payload)
    assert no_key.status_code == 400

    # Valid Idempotency-Key -> 201, signed Ed25519 certificate & hashed QR session via Phase 3 LedgerService
    idem_headers = {**headers, "Idempotency-Key": "idem-tx-001"}
    created = client.post("/api/v1/exchange/transactions", headers=idem_headers, json=tx_payload)
    assert created.status_code == 201
    c_data = created.json()
    assert c_data["certificate"] is not None
    assert c_data["certificate"]["certificate_code"].startswith("CERT-")
    assert c_data["qr_verification"] is not None
    assert c_data["qr_verification"]["verification_token"]
    assert c_data["ledger_stub_reason"] is None
    tx_id = c_data["transaction"]["id"]

    # Replay with same key & payload returns identical result
    replay = client.post("/api/v1/exchange/transactions", headers=idem_headers, json=tx_payload)
    assert replay.status_code == 201
    assert replay.json()["transaction"]["id"] == tx_id

    # Reuse same key with different payload -> 409 CONFLICT
    conflict_payload = {**tx_payload, "customer_display_name": "Different Person"}
    conflict = client.post(
        "/api/v1/exchange/transactions", headers=idem_headers, json=conflict_payload
    )
    assert conflict.status_code == 409
    assert conflict.json()["error_code"] == "CONFLICT"

    # Cross-store IDOR check: Store B cannot read Store A's transaction
    other_store_tok = get_demo_token(
        client,
        role="owner",
        store_id="99999999-9999-4999-8999-999999999999",
        email="other@store.demo",
    )
    idor = client.get(
        f"/api/v1/exchange/transactions/{tx_id}",
        headers={"Authorization": f"Bearer {other_store_tok}"},
    )
    assert idor.status_code == 404


def test_inventory_and_dashboard_and_restart_persistence(db_path: Path):
    # Boot 1: create inventory item & transition status
    repo1 = SQLiteRepository(db_path=db_path)
    repo1.initialize()
    reset_repository(repo1)
    c1 = ASGISyncClient(create_app())

    tok = get_demo_token(c1, role="owner")
    headers = {"Authorization": f"Bearer {tok}"}

    inv_resp = c1.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "sku": "SKU-22K-9901",
            "name": "Test Temple Haram",
            "category": "Necklace",
            "purity_karat": "22K",
            "gross_weight_g": "25.0000",
            "stone_weight_g": "1.0000",
            "huid": "9B1234",
        },
    )
    assert inv_resp.status_code == 201
    item_id = inv_resp.json()["item"]["id"]
    assert inv_resp.json()["huid_check"]["status"] == "FORMAT_VALID"

    patch_ok = c1.patch(
        f"/api/v1/inventory/{item_id}/status",
        headers=headers,
        json={"lifecycle_status": "AT_KARIGAR", "note": "Sent for polish"},
    )
    assert patch_ok.status_code == 200
    assert patch_ok.json()["lifecycle_status"] == "AT_KARIGAR"
    assert len(patch_ok.json()["history"]) == 2

    # Invalid transition: AT_KARIGAR -> SOLD directly is disallowed
    patch_bad = c1.patch(
        f"/api/v1/inventory/{item_id}/status",
        headers=headers,
        json={"lifecycle_status": "SOLD"},
    )
    assert patch_bad.status_code == 400

    dash = c1.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["demo_data_present"] is True
    assert dash.json()["transaction_count"] >= 1

    # Boot 2: simulate server restart on same SQLite DB
    repo2 = SQLiteRepository(db_path=db_path)
    repo2.initialize()
    reset_repository(repo2)
    c2 = ASGISyncClient(create_app())

    tok2 = get_demo_token(c2, role="owner", store_id=DEMO_STORE_ID)
    items = c2.get(
        "/api/v1/inventory?search=SKU-22K-9901",
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert items.status_code == 200
    assert items.json()["total"] == 1
    assert items.json()["items"][0]["lifecycle_status"] == "AT_KARIGAR"

    reset_repository(None)
