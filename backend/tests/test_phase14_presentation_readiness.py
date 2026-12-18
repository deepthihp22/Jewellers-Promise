"""Focused tests for Final Presentation Readiness: volume hierarchy, example CAD pair, and heatmap."""

import tempfile
from pathlib import Path
from uuid import uuid4

import numpy as np
import trimesh
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.cad_pipeline import convert_cad_file_to_glb


def _register_shop(client: TestClient, name: str, suffix: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "shop_name": name,
            "owner_name": f"Owner {name}",
            "mobile_number": f"9{suffix}",
            "password": "ReadyPassword!2026",
            "city": "Mysuru",
            "state": "Karnataka",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def test_volume_hierarchy_exact_repaired_and_estimated():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        box = trimesh.creation.box(extents=[10.0, 10.0, 5.0])
        exact_stl = d / "exact.stl"
        box.export(exact_stl)
        meta_exact = convert_cad_file_to_glb(exact_stl, d / "exact.glb", ".stl", "mm")
        assert meta_exact["volume_method"] == "EXACT"
        assert meta_exact["volume_confidence"] == "HIGH"
        assert meta_exact["volume_cm3"] == 0.5

        holed = trimesh.Trimesh(vertices=box.vertices.copy(), faces=box.faces[:-1].copy(), process=False)
        holed_stl = d / "holed.stl"
        holed.export(holed_stl)
        meta_rep = convert_cad_file_to_glb(holed_stl, d / "holed.glb", ".stl", "mm")
        assert meta_rep["volume_method"] == "REPAIRED"
        assert meta_rep["volume_confidence"] == "MEDIUM"
        assert meta_rep["volume_cm3"] == 0.5

        # Genuine open shell cannot be certified; volume_cm3 stays None and ESTIMATED is populated
        open_tri = trimesh.Trimesh(
            vertices=[[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]],
            faces=[[0, 1, 2], [0, 2, 3]],
        )
        open_stl = d / "open.stl"
        open_tri.export(open_stl)
        meta_open = convert_cad_file_to_glb(open_stl, d / "open.glb", ".stl", "mm")
        assert meta_open["is_watertight"] is False
        assert meta_open["volume_cm3"] is None
        assert meta_open["volume_method"] == "ESTIMATED"
        assert meta_open["volume_confidence"] == "LOW"
        assert meta_open["estimated_volume_cm3"] is not None
        assert meta_open["estimated_volume_cm3"] > 0


def test_example_cad_pair_multi_shop_isolation_and_real_heatmap():
    app = create_app()
    uid = uuid4().hex[:9]
    suffix_a = str(int(uid[:6], 16)).zfill(9)[:9]
    suffix_b = str(int(uid[3:], 16)).zfill(9)[:9]

    with TestClient(app) as client:
        tok_a = _register_shop(client, "Showcase Shop A", suffix_a)
        tok_b = _register_shop(client, "Showcase Shop B", suffix_b)

        # Info endpoint available to authenticated shops
        info = client.get("/api/v1/digital-twin/examples", headers={"Authorization": f"Bearer {tok_a}"})
        assert info.status_code == 200
        assert info.json()["assets"]["CAD_MASTER"]["available"] is True
        assert info.json()["assets"]["AS_MADE"]["available"] is True

        # Load pair for Shop A (idempotent on second call)
        load_a1 = client.post(
            "/api/v1/digital-twin/examples/load",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"role_kind": "BOTH"},
        )
        assert load_a1.status_code == 201, load_a1.text
        cad_a = load_a1.json()["models"]["CAD_MASTER"]
        as_a = load_a1.json()["models"]["AS_MADE"]
        assert cad_a["metadata"]["is_example"] is True
        assert as_a["metadata"]["is_example"] is True
        assert cad_a["metadata"]["volume_method"] == "EXACT"
        assert cad_a["metadata"]["volume_cm3"] > 0

        load_a2 = client.post(
            "/api/v1/digital-twin/examples/load",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"role_kind": "BOTH"},
        )
        assert load_a2.json()["models"]["CAD_MASTER"]["id"] == cad_a["id"]

        # Load independently for Shop B — distinct tenant-isolated records
        load_b = client.post(
            "/api/v1/digital-twin/examples/load",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"role_kind": "CAD_MASTER"},
        )
        assert load_b.status_code == 201
        cad_b = load_b.json()["models"]["CAD_MASTER"]
        assert cad_b["id"] != cad_a["id"]

        # Cross-shop access blocked
        assert (
            client.get(
                f"/api/v1/digital-twin/models/{cad_a['id']}/glb",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )

        # Real comparison of example pair produces measurable deviation and multi-color heatmap
        defaults = load_a1.json()["inspection_defaults"]
        cmp_res = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "cad_model_id": cad_a["id"],
                "as_made_model_id": as_a["id"],
                "tolerance_mm": defaults["tolerance_mm"],
                "expected_volume_cm3": defaults["expected_volume_cm3"],
                "permitted_volume_deviation_pct": defaults["permitted_volume_deviation_pct"],
                "expected_metal_type": defaults["expected_metal_type"],
                "expected_purity": defaults["expected_purity"],
                "measured_mass_g": defaults["measured_mass_g"],
                "inspection_setup": True,
            },
        )
        assert cmp_res.status_code == 201, cmp_res.text
        insp = cmp_res.json()
        assert insp["deviation"]["max_deviation_mm"] > 0.35
        assert insp["shape_lock"]["status"] == "FAIL"
        assert insp["volume_lock"]["status"] == "PASS"
        assert insp["metal_lock"]["status"] == "AWAITING_DATA"
        assert insp["overall_status"] == "FAIL"

        hm_res = client.get(
            f"/api/v1/digital-twin/inspections/{insp['id']}/heatmap.glb",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert hm_res.status_code == 200
        assert hm_res.content[:4] == b"glTF"

        # Verify heatmap actually has multiple distinct vertex colors from real deviation
        import io
        scene = trimesh.load(io.BytesIO(hm_res.content), file_type="glb", force="scene")
        geom = next(iter(scene.geometry.values()))
        colors = np.asarray(geom.visual.vertex_colors)
        assert len(np.unique(colors[:, :3], axis=0)) >= 3
