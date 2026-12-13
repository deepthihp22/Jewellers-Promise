"""End-to-end tests for JWT consistency across restarts, CAD registry/GLB, and Exchange quote/certificate finalization."""

import io
import time
from uuid import uuid4

import trimesh
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import decode_principal, issue_shop_access_token
from app.main import create_app


def _make_stl_bytes(scale: float = 10.0) -> bytes:
    mesh = trimesh.creation.box(extents=[scale, scale, 5.0])
    buf = io.BytesIO()
    mesh.export(buf, file_type="stl")
    return buf.getvalue()


def test_jwt_secret_derived_consistently_across_settings_reloads(monkeypatch):
    monkeypatch.setenv("AUTH_TOKEN_SECRET", "")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "persistent-supabase-jwt-secret-for-test")
    get_settings.cache_clear()
    try:
        token = issue_shop_access_token(
            user_id="user-1",
            email="shop@example.com",
            full_name="Owner",
            store_id="store-1",
            role="owner",
            shop_code="SHP-1234",
        )
        # Simulate worker/container reload clearing cached Settings
        get_settings.cache_clear()
        principal = decode_principal(token)
        assert principal.user_id == "user-1"
        assert principal.store_id == "store-1"
        assert principal.auth_mode == "SHOP_AUTH_JWT"
    finally:
        get_settings.cache_clear()


def test_end_to_end_cad_registry_three_lock_and_exchange_certificate():
    app = create_app()
    uid = uuid4().hex[:9]
    mobile_a = f"9{str(int(uid[:6], 16)).zfill(9)[:9]}"
    mobile_b = f"9{str(int(uid[3:], 16)).zfill(9)[:9]}"

    with TestClient(app) as client:
        reg_a = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "EndToEnd Studio A",
                "owner_name": "Owner A",
                "mobile_number": mobile_a,
                "password": "E2EPassword!2026",
                "city": "Mysuru",
                "state": "Karnataka",
            },
        )
        assert reg_a.status_code == 201, reg_a.text
        tok_a = reg_a.json()["access_token"]

        reg_b = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "EndToEnd Studio B",
                "owner_name": "Owner B",
                "mobile_number": mobile_b,
                "password": "E2EPassword!2026",
                "city": "Bengaluru",
                "state": "Karnataka",
            },
        )
        assert reg_b.status_code == 201, reg_b.text
        tok_b = reg_b.json()["access_token"]

        # 1. Upload CAD Master & As-Made Scan
        up_cad = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("ring_master.stl", _make_stl_bytes(10.0), "application/octet-stream")},
            data={"role_kind": "CAD_MASTER", "unit_system": "mm"},
        )
        assert up_cad.status_code == 202, up_cad.text
        cad_id = up_cad.json()["id"]

        up_scan = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("ring_scan.stl", _make_stl_bytes(10.05), "application/octet-stream")},
            data={"role_kind": "AS_MADE", "unit_system": "mm"},
        )
        assert up_scan.status_code == 202, up_scan.text
        scan_id = up_scan.json()["id"]

        # Poll until both READY
        for mid in (cad_id, scan_id):
            for _ in range(15):
                r = client.get(
                    f"/api/v1/digital-twin/models/{mid}",
                    headers={"Authorization": f"Bearer {tok_a}"},
                )
                if r.json()["status"] == "READY":
                    break
                time.sleep(0.05)

        # 2. Registry lists both models for Shop A and none for Shop B
        reg_list_a = client.get("/api/v1/digital-twin/models", headers={"Authorization": f"Bearer {tok_a}"})
        assert reg_list_a.status_code == 200
        ids_a = {m["id"] for m in reg_list_a.json()["items"]}
        assert cad_id in ids_a and scan_id in ids_a

        reg_list_b = client.get("/api/v1/digital-twin/models", headers={"Authorization": f"Bearer {tok_b}"})
        assert reg_list_b.status_code == 200
        assert reg_list_b.json()["total"] == 0

        # 3. Fetch GLB for viewer
        glb = client.get(f"/api/v1/digital-twin/models/{cad_id}/glb", headers={"Authorization": f"Bearer {tok_a}"})
        assert glb.status_code == 200
        assert glb.content[:4] == b"glTF"

        # 4. Run Three-Lock comparison
        cmp_res = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"cad_model_id": cad_id, "as_made_model_id": scan_id, "tolerance_mm": 0.35},
        )
        assert cmp_res.status_code == 201, cmp_res.text
        assert cmp_res.json()["shape_lock"]["status"] == "PASS"

        # 5. Refresh Server Quote & Finalize Certificate with the exact same Bearer token
        quote_payload = {
            "gross_weight": "10.000",
            "weight_unit": "GRAM",
            "declared_purity": "22K",
            "tested_purity_value": "0.916",
            "assay_method": "XRF",
            "melting_loss_pct": "1.5",
            "assay_fee_inr": "250.00",
            "refining_fee_inr": "0.00",
            "applicable_rate_per_gram": "7800.00",
            "rate_status": "MANUAL",
            "paired_new_jewellery": {
                "description": "22K Gold Ring",
                "gold_weight_g": "8.000",
                "purity_karat": "22K",
                "applicable_rate_per_gram": "7150.00",
                "rate_status": "MANUAL",
                "making_charge_type": "PERCENTAGE",
                "making_charge_value": "12.0",
                "other_disclosed_charges_inr": "0.00",
                "supply_scope": "INTRA_STATE",
                "billing_mode": "STANDARD_NEW_JEWELLERY",
            },
        }
        q_res = client.post(
            "/api/v1/exchange/quote",
            headers={"Authorization": f"Bearer {tok_a}"},
            json=quote_payload,
        )
        assert q_res.status_code == 200, q_res.text
        assert "net_exchange_value_inr" in q_res.json()
        assert q_res.json()["paired_billing"] is not None

        fin_res = client.post(
            "/api/v1/exchange/transactions",
            headers={
                "Authorization": f"Bearer {tok_a}",
                "Idempotency-Key": f"e2e-cert-{uid}",
            },
            json={
                **quote_payload,
                "customer_display_name": "Asha Devi",
                "item_description": "Old 22K Bangle Exchange",
            },
        )
        assert fin_res.status_code == 201, fin_res.text
        fin_data = fin_res.json()
        assert fin_data["certificate"]["signature_b64"]
        assert fin_data["qr_verification"]["verification_token"]
