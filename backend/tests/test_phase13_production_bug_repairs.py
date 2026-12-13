"""Regression tests for production auth, upload idempotency, non-manifold mesh diagnostics, and heatmap."""

import io
import time
import tempfile
from pathlib import Path
from uuid import uuid4

import numpy as np
import trimesh
from fastapi.testclient import TestClient

from app.core.security import _get_signing_secret, issue_shop_access_token
from app.main import create_app
from app.services.cad_pipeline import compare_cad_to_as_made, convert_cad_file_to_glb


def _register_test_shop(client: TestClient, label: str = "Phase13") -> str:
    uid = uuid4().hex[:9]
    mobile = f"9{str(int(uid[:6], 16)).zfill(9)[:9]}"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "shop_name": f"{label} Studio",
            "owner_name": f"{label} Owner",
            "mobile_number": mobile,
            "password": "StrongPassword!2026",
            "city": "Mysuru",
            "state": "Karnataka",
        },
    )
    assert reg.status_code == 201, reg.text
    return reg.json()["access_token"]


def test_auth_lifecycle_missing_expired_invalid_signature_and_logout():
    app = create_app()
    with TestClient(app) as client:
        # Missing token
        r_missing = client.get("/api/v1/auth/me")
        assert r_missing.status_code == 401

        # Valid register + /auth/me
        tok = _register_test_shop(client, "Auth")
        r_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert r_me.status_code == 200
        assert r_me.json()["auth_mode"] == "SHOP_AUTH_JWT"

        # Invalid signature (tampered last char)
        bad_sig = tok[:-2] + ("AA" if tok[-2:] != "AA" else "BB")
        r_bad = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_sig}"})
        assert r_bad.status_code == 401
        assert "signature" in r_bad.json()["detail"].lower()

        # Expired token
        expired_tok = issue_shop_access_token(
            user_id="expired-user",
            email="exp@test.local",
            full_name="Expired",
            store_id="store-exp",
            role="owner",
            ttl_seconds=-10,
        )
        r_exp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"})
        assert r_exp.status_code == 401
        assert "expired" in r_exp.json()["detail"].lower()

        # Logout succeeds
        r_out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {tok}"})
        assert r_out.status_code == 200
        assert r_out.json()["status"] == "signed_out"


def test_cad_upload_idempotency_prevents_duplicate_assets():
    app = create_app()
    with TestClient(app) as client:
        tok = _register_test_shop(client, "Idem")
        buf = io.BytesIO()
        trimesh.creation.box(extents=[10.0, 10.0, 5.0]).export(buf, file_type="stl")
        stl_bytes = buf.getvalue()

        idem_key = f"cad-upload-{uuid4().hex}"
        r1 = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": idem_key},
            files={"file": ("ring.stl", stl_bytes, "application/octet-stream")},
            data={"role_kind": "AS_MADE", "unit_system": "mm"},
        )
        assert r1.status_code == 202
        model_id_1 = r1.json()["id"]

        # Retry with the exact same Idempotency-Key and file
        r2 = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": idem_key},
            files={"file": ("ring.stl", stl_bytes, "application/octet-stream")},
            data={"role_kind": "AS_MADE", "unit_system": "mm"},
        )
        assert r2.status_code == 202
        assert r2.json()["id"] == model_id_1

        # Registry only has 1 AS_MADE record
        listed = client.get(
            "/api/v1/digital-twin/models?role_kind=AS_MADE",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1


def test_non_manifold_edges_reported_and_shape_lock_independent():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        # Build a mesh with a non-manifold edge (3 triangles sharing edge (0, 1))
        verts = np.array(
            [
                [0.0, 0.0, 0.0],
                [10.0, 0.0, 0.0],
                [0.0, 10.0, 0.0],
                [0.0, 0.0, 10.0],
                [0.0, -10.0, 0.0],
            ]
        )
        faces = np.array([[0, 1, 2], [0, 1, 3], [0, 1, 4]])
        nm = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
        nm_stl = d / "non_manifold.stl"
        nm.export(nm_stl)
        meta = convert_cad_file_to_glb(nm_stl, d / "non_manifold.glb", ".stl", "mm")
        assert meta["is_watertight"] is False
        assert meta["non_manifold_edges"] >= 1
        assert meta["volume_cm3"] is None
        assert "non-manifold edges" in meta["mesh_diagnostics"].lower()

        # Shape Lock comparison still works independently on non-manifold geometry
        dev, hm = compare_cad_to_as_made(d / "non_manifold.glb", d / "non_manifold.glb", d / "hm.glb", 0.35)
        assert dev["max_deviation_mm"] == 0.0
        assert hm.exists()


def test_vectorized_heatmap_detects_missing_and_excess_deviations():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        cad = trimesh.creation.icosphere(subdivisions=2, radius=6.0)
        cad.export(d / "cad.stl")
        convert_cad_file_to_glb(d / "cad.stl", d / "cad.glb", ".stl", "mm")

        # Missing material (-0.6 mm inward) + excess material (+0.7 mm outward)
        verts = cad.vertices.copy()
        d0 = verts[0] / np.linalg.norm(verts[0])
        d1 = verts[1] / np.linalg.norm(verts[1])
        verts[0] = verts[0] + d0 * 0.7
        verts[1] = verts[1] - d1 * 0.6
        mod = trimesh.Trimesh(vertices=verts, faces=cad.faces.copy())
        mod.export(d / "mod.stl")
        convert_cad_file_to_glb(d / "mod.stl", d / "mod.glb", ".stl", "mm")

        dev, hm = compare_cad_to_as_made(d / "cad.glb", d / "mod.glb", d / "hm.glb", 0.35)
        assert dev["max_deviation_mm"] >= 0.55
        assert dev["within_tolerance_pct"] < 100.0
        assert hm.exists()
