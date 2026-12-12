"""Phase 9 tests: Shopkeeper Registration/Login, Cross-Shop Isolation & Real 3D CAD Pipeline."""

import io
import time

from uuid import uuid4

from fastapi.testclient import TestClient
import trimesh

from app.main import create_app


def _make_stl_bytes(scale: float = 10.0) -> bytes:
    mesh = trimesh.creation.box(extents=[scale, scale, scale * 0.5])
    buf = io.BytesIO()
    mesh.export(buf, file_type="stl")
    return buf.getvalue()


def test_shopkeeper_registration_login_and_cross_shop_isolation():
    app = create_app()
    with TestClient(app) as client:
        m1 = f"9{uuid4().int % 10**9:09d}"
        m2 = f"8{uuid4().int % 10**9:09d}"
        # 1. Register Shop A
        r1 = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "Kaveri Bullion House",
                "owner_name": "Raghavendra Rao",
                "mobile_number": f"+91 {m1}",
                "password": "StrongPassword!2026",
                "city": "Mysuru",
                "state": "Karnataka",
            },
        )
        assert r1.status_code == 201, r1.text
        shop_a = r1.json()
        shop_a_code = shop_a["shop_code"]
        assert shop_a_code.startswith("SHOP-")
        assert shop_a["principal"]["auth_mode"] == "SHOP_AUTH_JWT"

        # 2. Login via mobile number (without +91)
        l_mob = client.post(
            "/api/v1/auth/login",
            json={"identifier": m1, "password": "StrongPassword!2026"},
        )
        assert l_mob.status_code == 200
        tok_a = l_mob.json()["access_token"]

        # 3. Login via Shop ID
        l_code = client.post(
            "/api/v1/auth/login",
            json={"identifier": shop_a_code, "password": "StrongPassword!2026"},
        )
        assert l_code.status_code == 200

        # 4. Reject invalid password
        bad = client.post(
            "/api/v1/auth/login",
            json={"identifier": shop_a_code, "password": "WrongPassword123"},
        )
        assert bad.status_code == 401

        # 5. Register Shop B and verify shop-level isolation
        r2 = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "Nandi Gold Atelier",
                "owner_name": "Deepa Shetty",
                "mobile_number": m2,
                "password": "AnotherPassword!2026",
                "city": "Bengaluru",
                "state": "Karnataka",
            },
        )
        assert r2.status_code == 201, r2.text
        tok_b = r2.json()["access_token"]

        # Shop A creates a customer; Shop B cannot see it
        cust_res = client.post(
            "/api/v1/customers",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"display_name": "Sita Devi", "phone": "9900112233", "preferred_language": "kn"},
        )
        assert cust_res.status_code == 201
        cust_id = cust_res.json()["id"]

        list_b = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {tok_b}"})
        assert list_b.status_code == 200
        assert all(c["id"] != cust_id for c in list_b.json()["items"])


def test_real_cad_upload_conversion_comparison_and_isolation():
    app = create_app()
    with TestClient(app) as client:
        m_a = f"9{uuid4().int % 10**9:09d}"
        m_b = f"8{uuid4().int % 10**9:09d}"
        reg_a = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "CAD Studio A",
                "owner_name": "Owner A",
                "mobile_number": m_a,
                "password": "CadPassword!2026",
                "city": "Mysuru",
                "state": "Karnataka",
            },
        )
        assert reg_a.status_code == 201, reg_a.text
        tok_a = reg_a.json()["access_token"]

        reg_b = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "CAD Studio B",
                "owner_name": "Owner B",
                "mobile_number": m_b,
                "password": "CadPassword!2026",
                "city": "Bengaluru",
                "state": "Karnataka",
            },
        )
        assert reg_b.status_code == 201, reg_b.text
        tok_b = reg_b.json()["access_token"]

        # Unsupported format rejected
        bad_up = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("malware.exe", b"not-a-cad-file", "application/octet-stream")},
            data={"role_kind": "CAD_MASTER"},
        )
        assert bad_up.status_code == 422

        # Upload genuine STL CAD Master
        stl_cad = _make_stl_bytes(scale=10.0)
        up_cad = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("ring_master.stl", stl_cad, "application/octet-stream")},
            data={"role_kind": "CAD_MASTER"},
        )
        assert up_cad.status_code == 202, up_cad.text
        cad_id = up_cad.json()["id"]

        # Wait for background conversion (TestClient runs BackgroundTasks synchronously, poll just in case)
        cad_meta = None
        for _ in range(10):
            g = client.get(
                f"/api/v1/digital-twin/models/{cad_id}",
                headers={"Authorization": f"Bearer {tok_a}"},
            )
            assert g.status_code == 200
            if g.json()["status"] == "READY":
                cad_meta = g.json()
                break
            time.sleep(0.1)
        assert cad_meta is not None
        assert cad_meta["metadata"]["vertex_count"] > 0
        assert cad_meta["metadata"]["dimensions_mm"]["x"] == 10.0

        # Download converted GLB
        glb_res = client.get(
            f"/api/v1/digital-twin/models/{cad_id}/glb",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert glb_res.status_code == 200
        assert glb_res.content[:4] == b"glTF"

        # Shop B cannot access Shop A's model
        iso_res = client.get(
            f"/api/v1/digital-twin/models/{cad_id}/glb",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert iso_res.status_code == 404

        # Compare without As-Made scan -> Shape Lock must be AWAITING_REFERENCE_MODEL, Volume Lock PASS, Metal Lock AWAITING_DATA
        cmp_await = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"cad_model_id": cad_id, "tolerance_mm": 0.35},
        )
        assert cmp_await.status_code == 201, cmp_await.text
        assert cmp_await.json()["shape_lock"]["status"] == "AWAITING_REFERENCE_MODEL"
        assert cmp_await.json()["volume_lock"]["status"] == "PASS"
        assert cmp_await.json()["metal_lock"]["status"] == "AWAITING_DATA"

        # Upload non-watertight STL (open mesh) -> Volume Lock must be INVALID_MESH
        open_mesh = trimesh.Trimesh(
            vertices=[[0, 0, 0], [10, 0, 0], [0, 10, 0]],
            faces=[[0, 1, 2]],
        )
        open_buf = io.BytesIO()
        open_mesh.export(open_buf, file_type="stl")
        up_open = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("open_triangle.stl", open_buf.getvalue(), "application/octet-stream")},
            data={"role_kind": "CAD_MASTER", "unit_system": "mm"},
        )
        assert up_open.status_code == 202
        open_id = up_open.json()["id"]
        cmp_open = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"cad_model_id": open_id, "tolerance_mm": 0.35},
        )
        assert cmp_open.status_code == 201
        assert cmp_open.json()["volume_lock"]["status"] == "INVALID_MESH"

        # Upload slightly larger As-Made scan (10.6 mm) and run real comparison + Metal Lock
        stl_scan = _make_stl_bytes(scale=10.6)
        up_scan = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("ring_scan.stl", stl_scan, "application/octet-stream")},
            data={"role_kind": "AS_MADE"},
        )
        assert up_scan.status_code == 202
        scan_id = up_scan.json()["id"]

        # Box 10x10x5 mm = 0.5 cm^3; 22K density = 17.70 g/cm^3 -> expected mass = 8.85 g
        cmp_real = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "cad_model_id": cad_id,
                "as_made_model_id": scan_id,
                "tolerance_mm": 0.35,
                "alloy_code": "22K",
                "measured_mass_g": 8.90,
            },
        )
        assert cmp_real.status_code == 201, cmp_real.text
        insp = cmp_real.json()
        assert insp["deviation"] is not None
        assert insp["deviation"]["max_deviation_mm"] >= 0.25
        assert insp["shape_lock"]["status"] in ("PASS", "FAIL")
        assert insp["metal_lock"]["status"] == "PASS"

        hm_res = client.get(
            f"/api/v1/digital-twin/inspections/{insp['id']}/heatmap.glb",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert hm_res.status_code == 200
        assert hm_res.content[:4] == b"glTF"
