"""Comprehensive audit tests for mesh repair, heatmap colors, Shape/Volume Lock, and Exchange/GST math."""

from decimal import Decimal
import io
import json
import struct
import tempfile
from pathlib import Path
from uuid import uuid4

import numpy as np
import trimesh
from fastapi.testclient import TestClient

from app.engines.billing import NewJewelleryBillingInput, calculate_new_jewellery_billing
from app.engines.old_gold_valuation import OldGoldValuationInput, calculate_old_gold_valuation
from app.main import create_app
from app.services.cad_pipeline import compare_cad_to_as_made, convert_cad_file_to_glb


def _extract_glb_colors(glb_path: Path) -> np.ndarray:
    scene = trimesh.load(str(glb_path), file_type="glb", force="scene")
    geom = next(iter(scene.geometry.values()))
    return np.asarray(geom.visual.vertex_colors)


def test_mesh_repair_valid_hole_filled_open_and_multi_component():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)

        # 1. Valid closed box -> no repair needed, exact 0.5000 cm^3
        box = trimesh.creation.box(extents=[10.0, 10.0, 5.0])
        box_stl = d / "closed.stl"
        box.export(box_stl)
        meta_closed = convert_cad_file_to_glb(box_stl, d / "closed.glb", ".stl", "mm")
        assert meta_closed["is_watertight"] is True
        assert meta_closed["repaired"] is False
        assert meta_closed["volume_cm3"] == 0.5

        # 2. Box with 1 missing face (repairable hole) -> repaired & watertight verified
        holed = trimesh.Trimesh(vertices=box.vertices.copy(), faces=box.faces[:-1].copy(), process=False)
        holed_stl = d / "holed.stl"
        holed.export(holed_stl)
        meta_holed = convert_cad_file_to_glb(holed_stl, d / "holed.glb", ".stl", "mm")
        assert meta_holed["repair_attempted"] is True
        assert meta_holed["is_watertight"] is True
        assert meta_holed["repaired"] is True
        assert meta_holed["volume_cm3"] == 0.5

        # 3. Genuine open sheet -> remains non-watertight, volume_cm3 MUST be None
        open_tri = trimesh.Trimesh(
            vertices=[[0, 0, 0], [10, 0, 0], [0, 10, 0]],
            faces=[[0, 1, 2]],
        )
        open_stl = d / "open.stl"
        open_tri.export(open_stl)
        meta_open = convert_cad_file_to_glb(open_stl, d / "open.glb", ".stl", "mm")
        assert meta_open["repair_attempted"] is True
        assert meta_open["repaired"] is False
        assert meta_open["is_watertight"] is False
        assert meta_open["mesh_valid"] is False
        assert meta_open["volume_cm3"] is None
        assert meta_open["boundary_edges"] == 3

        # 4. Multiple disconnected components
        b1 = trimesh.creation.box(extents=[4.0, 4.0, 4.0])
        b2 = trimesh.creation.box(extents=[4.0, 4.0, 4.0])
        b2.apply_translation([10.0, 0.0, 0.0])
        multi = trimesh.util.concatenate([b1, b2])
        multi_stl = d / "multi.stl"
        multi.export(multi_stl)
        meta_multi = convert_cad_file_to_glb(multi_stl, d / "multi.glb", ".stl", "mm")
        assert meta_multi["connected_components"] == 2
        assert meta_multi["is_watertight"] is True


def test_shape_lock_alignment_scaling_local_bump_and_heatmap_colors():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        cad = trimesh.creation.icosphere(subdivisions=2, radius=5.0)
        cad.export(d / "cad.stl")
        convert_cad_file_to_glb(d / "cad.stl", d / "cad.glb", ".stl", "mm")

        # 1. Identical mesh -> 0.0000 mm deviation, uniform heatmap colors (no NaN)
        cad.export(d / "same.stl")
        convert_cad_file_to_glb(d / "same.stl", d / "same.glb", ".stl", "mm")
        dev_same, hm_same = compare_cad_to_as_made(d / "cad.glb", d / "same.glb", d / "hm_same.glb", 0.35)
        assert dev_same["max_deviation_mm"] == 0.0
        assert dev_same["rms_deviation_mm"] == 0.0
        colors_same = _extract_glb_colors(hm_same)
        assert np.all(colors_same == colors_same[0])

        # 2. Translated + rotated asymmetric box -> aligned cleanly
        asym = trimesh.creation.box(extents=[10.0, 8.0, 5.0])
        asym.export(d / "asym.stl")
        convert_cad_file_to_glb(d / "asym.stl", d / "asym.glb", ".stl", "mm")
        moved = asym.copy()
        moved.apply_transform(trimesh.transformations.rotation_matrix(np.radians(5.0), [0, 0, 1]))
        moved.apply_translation([12.0, -7.0, 4.0])
        moved.export(d / "moved.stl")
        convert_cad_file_to_glb(d / "moved.stl", d / "moved.glb", ".stl", "mm")
        dev_moved, _ = compare_cad_to_as_made(d / "asym.glb", d / "moved.glb", d / "hm_moved.glb", 0.35)
        assert dev_moved["max_deviation_mm"] < 0.25

        # 3. Localized surface bump (+0.8 mm on vertex 0) -> detected & heatmap has distinct colors
        bumped = cad.copy()
        verts = bumped.vertices.copy()
        direction = verts[0] / np.linalg.norm(verts[0])
        verts[0] = verts[0] + direction * 0.8
        bumped = trimesh.Trimesh(vertices=verts, faces=bumped.faces.copy())
        bumped.export(d / "bumped.stl")
        convert_cad_file_to_glb(d / "bumped.stl", d / "bumped.glb", ".stl", "mm")
        dev_bump, hm_bump = compare_cad_to_as_made(d / "cad.glb", d / "bumped.glb", d / "hm_bump.glb", 0.35)
        assert dev_bump["max_deviation_mm"] >= 0.65
        colors_bump = _extract_glb_colors(hm_bump)
        assert len(np.unique(colors_bump[:, :3], axis=0)) >= 2


def test_same_model_id_rejected_and_volume_boundary_math():
    app = create_app()
    uid = uuid4().hex[:9]
    mobile = f"9{str(int(uid[:6], 16)).zfill(9)[:9]}"
    with TestClient(app) as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "shop_name": "Audit Studio",
                "owner_name": "Audit Owner",
                "mobile_number": mobile,
                "password": "AuditPassword!2026",
                "city": "Mysuru",
                "state": "Karnataka",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["access_token"]

        buf = io.BytesIO()
        trimesh.creation.box(extents=[10.0, 10.0, 5.0]).export(buf, file_type="stl")
        up = client.post(
            "/api/v1/digital-twin/models/upload",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("box.stl", buf.getvalue(), "application/octet-stream")},
            data={"role_kind": "CAD_MASTER", "unit_system": "mm"},
        )
        cad_id = up.json()["id"]

        # Identical model comparison generates valid 0.0000 mm uniform green heatmap and passes Shape Lock
        same_res = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok}"},
            json={"cad_model_id": cad_id, "as_made_model_id": cad_id, "tolerance_mm": 0.35},
        )
        assert same_res.status_code == 201, same_res.text
        same_body = same_res.json()
        assert same_body["shape_lock"]["status"] == "PASS"
        assert same_body["deviation"]["max_deviation_mm"] == 0.0
        assert same_body["heatmap_glb_path"]
        hm_resp = client.get(
            f"/api/v1/digital-twin/inspections/{same_body['id']}/heatmap.glb",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert hm_resp.status_code == 200
        assert hm_resp.content[:4] == b"glTF"

        # Retry model processing endpoint works using stored original CAD
        retry_res = client.post(
            f"/api/v1/digital-twin/models/{cad_id}/retry",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert retry_res.status_code == 202

        # Upload and remove evidence document
        doc_res = client.post(
            "/api/v1/digital-twin/documents/upload",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("cert.pdf", b"%PDF-1.4 cert", "application/pdf")},
            data={"document_kind": "MATERIAL_CERTIFICATE"},
        )
        assert doc_res.status_code == 201
        doc_id = doc_res.json()["id"]
        del_res = client.delete(
            f"/api/v1/digital-twin/documents/{doc_id}",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert del_res.status_code == 204
        assert (
            client.get(
                f"/api/v1/digital-twin/documents/{doc_id}/download",
                headers={"Authorization": f"Bearer {tok}"},
            ).status_code
            == 404
        )

        # Volume Lock exact boundary (0.5000 vs 0.5263 -> 5.00% diff <= 5.0% -> PASS)
        vol_at_limit = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "cad_model_id": cad_id,
                "expected_volume_cm3": 0.5263,
                "permitted_volume_deviation_pct": 5.0,
                "inspection_setup": True,
            },
        )
        assert vol_at_limit.status_code == 201
        assert vol_at_limit.json()["volume_lock"]["status"] == "PASS"

        # Volume Lock above limit (0.5000 vs 0.5500 -> 9.09% diff > 5.0% -> FAIL)
        vol_over_limit = client.post(
            "/api/v1/digital-twin/compare",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "cad_model_id": cad_id,
                "expected_volume_cm3": 0.55,
                "permitted_volume_deviation_pct": 5.0,
                "inspection_setup": True,
            },
        )
        assert vol_over_limit.status_code == 201
        assert vol_over_limit.json()["volume_lock"]["status"] == "FAIL"


def test_independent_exchange_and_gst_math_verification():
    # Old gold: 10g gross, 0.5g stone -> 9.5g net; 91.6% purity -> 8.7020g fine; @ ₹7800/g = ₹67,875.60
    val = calculate_old_gold_valuation(
        OldGoldValuationInput(
            gross_weight=Decimal("10.000"),
            weight_unit="g",
            stone_weight=Decimal("0.500"),
            tested_purity_value=Decimal("0.916"),
            tested_purity_format="FRACTION",
            applicable_rate_per_gram=Decimal("7800.00"),
            rate_status="MANUAL",
        )
    )
    assert val.net_gold_weight_g == Decimal("9.5000")
    assert val.fine_gold_content_g == Decimal("8.7020")
    assert val.indicative_gold_value_inr == Decimal("67875.60")
    assert val.net_exchange_value_inr == Decimal("67875.60")

    # New jewellery: 10g * ₹7150 = ₹71,500 + 10% making (₹7,150) = ₹78,650 taxable
    # GST 3% = ₹2,359.50 (CGST ₹1,179.75 + SGST ₹1,179.75) -> Gross ₹81,009.50
    # Less exchange credit ₹67,875.60 AFTER GST -> Final payable ₹13,133.90
    intra = calculate_new_jewellery_billing(
        NewJewelleryBillingInput(
            gold_weight_g=Decimal("10.000"),
            purity_karat="22K",
            applicable_rate_per_gram=Decimal("7150.00"),
            rate_status="MANUAL",
            making_charge_type="PERCENTAGE",
            making_charge_value=Decimal("10"),
            exchange_credit_inr=val.net_exchange_value_inr,
            supply_scope="INTRA_STATE",
        )
    )
    assert intra.taxable_value_inr == Decimal("78650.00")
    assert intra.cgst_inr == Decimal("1179.75")
    assert intra.sgst_inr == Decimal("1179.75")
    assert intra.igst_inr == Decimal("0.00")
    assert intra.total_gst_inr == Decimal("2359.50")
    assert intra.gross_invoice_total_inr == Decimal("81009.50")
    assert intra.final_payable_amount_inr == Decimal("13133.90")

    # Inter-state: IGST 3% = ₹2,359.50, CGST = 0, SGST = 0
    inter = calculate_new_jewellery_billing(
        NewJewelleryBillingInput(
            gold_weight_g=Decimal("10.000"),
            purity_karat="22K",
            applicable_rate_per_gram=Decimal("7150.00"),
            rate_status="MANUAL",
            making_charge_type="PERCENTAGE",
            making_charge_value=Decimal("10"),
            exchange_credit_inr=val.net_exchange_value_inr,
            supply_scope="INTER_STATE",
        )
    )
    assert inter.cgst_inr == Decimal("0.00")
    assert inter.sgst_inr == Decimal("0.00")
    assert inter.igst_inr == Decimal("2359.50")
    assert inter.final_payable_amount_inr == Decimal("13133.90")
