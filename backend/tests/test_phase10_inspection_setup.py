"""Focused tests for Three-Lock Inspection Setup, Evidence Upload, and Shop Isolation."""

import io
import time
from uuid import uuid4

import trimesh
from fastapi.testclient import TestClient

from app.main import create_app


def _make_stl_bytes(scale: float = 10.0) -> bytes:
    mesh = trimesh.creation.box(extents=[scale, scale, 5.0])
    buf = io.BytesIO()
    mesh.export(buf, file_type="stl")
    return buf.getvalue()


def _register_shop(client: TestClient, name: str, suffix: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "shop_name": name,
            "owner_name": f"Owner {name}",
            "mobile_number": f"9{suffix}",
            "password": "InspectPassword!2026",
            "city": "Mysuru",
            "state": "Karnataka",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def _wait_for_ready(client: TestClient, token: str, model_id: str) -> dict:
    for _ in range(15):
        res = client.get(
            f"/api/v1/digital-twin/models/{model_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        if res.json()["status"] == "READY":
            return res.json()
        time.sleep(0.05)
    raise AssertionError("CAD model did not reach READY state")


def test_inspection_setup_evidence_isolation_and_three_lock_rules():
    app = create_app()
    uid = uuid4().hex[:9]
    suffix_a = str(int(uid[:6], 16)).zfill(9)[:9]
    suffix_b = str(int(uid[3:], 16)).zfill(9)[:9]

    with TestClient(app) as client:
        tok_a = _register_shop(client, "Setup Studio A", suffix_a)
        tok_b = _register_shop(client, "Setup Studio B", suffix_b)

        # 1. Upload CAD Master (10x10x5 mm = 0.5000 cm^3) & As-Made (10.2x10.2x5 mm)
        up_cad = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("master.stl", _make_stl_bytes(10.0), "application/octet-stream")},
            data={"role_kind": "CAD_MASTER", "unit_system": "mm"},
        )
        assert up_cad.status_code == 202
        cad_id = up_cad.json()["id"]
        _wait_for_ready(client, tok_a, cad_id)

        up_scan = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("as_made.stl", _make_stl_bytes(10.05), "application/octet-stream")},
            data={"role_kind": "AS_MADE", "unit_system": "mm"},
        )
        assert up_scan.status_code == 202
        scan_id = up_scan.json()["id"]
        _wait_for_ready(client, tok_a, scan_id)

        # 2. Missing expected volume, As-Made, and evidence -> all three locks AWAITING_DATA
        awaiting = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "cad_model_id": cad_id,
                "tolerance_mm": 0.35,
                "expected_metal_type": "GOLD",
                "expected_purity": "22K",
                "inspection_setup": True,
            },
        )
        assert awaiting.status_code == 201, awaiting.text
        body_await = awaiting.json()
        assert body_await["shape_lock"]["status"] == "AWAITING_DATA"
        assert body_await["volume_lock"]["status"] == "AWAITING_DATA"
        assert body_await["metal_lock"]["status"] == "AWAITING_DATA"

        # 3. Unsupported evidence format rejected
        bad_doc = client.post(
            "/api/v1/digital-twin/documents/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("script.sh", b"#!/bin/sh", "text/plain")},
            data={"document_kind": "MATERIAL_CERTIFICATE"},
        )
        assert bad_doc.status_code == 422

        # 4. Upload Material Certificate & Assay Report
        cert_res = client.post(
            "/api/v1/digital-twin/documents/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("alloy_cert.pdf", b"%PDF-1.4 sample cert", "application/pdf")},
            data={"document_kind": "MATERIAL_CERTIFICATE"},
        )
        assert cert_res.status_code == 201, cert_res.text
        cert_id = cert_res.json()["id"]

        assay_res = client.post(
            "/api/v1/digital-twin/documents/upload",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("assay_report.png", b"\x89PNG\r\n\x1a\nassay", "image/png")},
            data={"document_kind": "ASSAY_REPORT"},
        )
        assert assay_res.status_code == 201, assay_res.text
        assay_id = assay_res.json()["id"]

        # 5. Cross-shop isolation on documents
        dl_a = client.get(
            f"/api/v1/digital-twin/documents/{cert_id}/download",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert dl_a.status_code == 200
        dl_b = client.get(
            f"/api/v1/digital-twin/documents/{cert_id}/download",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert dl_b.status_code == 404

        # Shop B cannot reference Shop A's certificate in compare
        up_cad_b = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok_b}"},
            files={"file": ("b.stl", _make_stl_bytes(10.0), "application/octet-stream")},
            data={"role_kind": "CAD_MASTER", "unit_system": "mm"},
        )
        cad_b_id = up_cad_b.json()["id"]
        _wait_for_ready(client, tok_b, cad_b_id)
        cross_cmp = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={
                "cad_model_id": cad_b_id,
                "material_certificate_id": cert_id,
                "inspection_setup": True,
            },
        )
        assert cross_cmp.status_code == 404

        # 6. Full Inspection Setup run with valid evidence, expected volume, and measured mass
        full_cmp = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "cad_model_id": cad_id,
                "as_made_model_id": scan_id,
                "tolerance_mm": 0.35,
                "expected_volume_cm3": 0.50,
                "permitted_volume_deviation_pct": 5.0,
                "expected_metal_type": "GOLD",
                "expected_purity": "22K",
                "measured_mass_g": 8.85,
                "material_certificate_id": cert_id,
                "assay_report_id": assay_id,
                "inspection_setup": True,
            },
        )
        assert full_cmp.status_code == 201, full_cmp.text
        insp = full_cmp.json()
        assert insp["shape_lock"]["status"] == "PASS"
        assert insp["volume_lock"]["status"] == "PASS"
        assert insp["metal_lock"]["status"] == "PASS"
        assert insp["setup_config"]["material_certificate_id"] == cert_id
        assert insp["setup_config"]["assay_report_id"] == assay_id

        # 7. Volume deviation exceeded -> FAIL
        vol_fail = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "cad_model_id": cad_id,
                "as_made_model_id": scan_id,
                "tolerance_mm": 0.35,
                "expected_volume_cm3": 1.00,
                "permitted_volume_deviation_pct": 5.0,
                "expected_metal_type": "GOLD",
                "expected_purity": "22K",
                "measured_mass_g": 8.85,
                "material_certificate_id": cert_id,
                "inspection_setup": True,
            },
        )
        assert vol_fail.status_code == 201
        assert vol_fail.json()["volume_lock"]["status"] == "FAIL"
