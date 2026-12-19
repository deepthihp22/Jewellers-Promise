"""Comprehensive tests for CAD Master vs As-Made geometry comparison and deviation heatmap (8 scenarios)."""

import tempfile
from pathlib import Path

import numpy as np
import pytest
import trimesh

from app.services.cad_pipeline import compare_cad_to_as_made, convert_cad_file_to_glb


def _export_and_convert(mesh: trimesh.Trimesh, d: Path, name: str) -> Path:
    stl = d / f"{name}.stl"
    glb = d / f"{name}.glb"
    mesh.export(stl)
    convert_cad_file_to_glb(stl, glb, ".stl", "mm")
    return glb


def _heatmap_colors(hm_glb: Path) -> np.ndarray:
    scene = trimesh.load(str(hm_glb), file_type="glb", force="scene")
    geom = next(iter(scene.geometry.values()))
    return np.asarray(geom.visual.vertex_colors)


def test_heatmap_all_8_comparison_scenarios():
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        cad = trimesh.creation.box(extents=[10.0, 8.0, 5.0])
        cad_glb = _export_and_convert(cad, d, "cad_master")

        # 1. Identical CAD Master and As-Made files -> 0.0000 mm uniform green heatmap
        same_glb = _export_and_convert(cad.copy(), d, "same")
        dev_same, hm_same = compare_cad_to_as_made(cad_glb, same_glb, d / "hm_same.glb", 0.35)
        assert dev_same["max_deviation_mm"] == 0.0
        assert dev_same["mean_abs_deviation_mm"] == 0.0
        assert dev_same["rms_deviation_mm"] == 0.0
        assert dev_same["within_tolerance_pct"] == 100.0
        colors_same = _heatmap_colors(hm_same)
        assert np.all(colors_same[:, :3] == np.array([34, 139, 94]))

        # 2. Slightly deviated As-Made geometry (within 0.35 mm tolerance)
        slight = trimesh.creation.box(extents=[10.2, 8.0, 5.0])
        slight_glb = _export_and_convert(slight, d, "slight")
        dev_slight, hm_slight = compare_cad_to_as_made(cad_glb, slight_glb, d / "hm_slight.glb", 0.35)
        assert 0.05 <= dev_slight["max_deviation_mm"] <= 0.35
        assert dev_slight["mean_abs_deviation_mm"] > 0.0
        assert dev_slight["rms_deviation_mm"] > 0.0
        assert _heatmap_colors(hm_slight).shape[0] == len(slight.vertices)

        # 3. Significantly deviated As-Made geometry (exceeds 0.35 mm tolerance -> red colors)
        big = trimesh.creation.box(extents=[11.4, 8.0, 5.0])
        big_glb = _export_and_convert(big, d, "big")
        dev_big, hm_big = compare_cad_to_as_made(cad_glb, big_glb, d / "hm_big.glb", 0.35)
        assert dev_big["max_deviation_mm"] > 0.5
        assert dev_big["exceeds_tolerance_pct"] > 0.0
        colors_big = _heatmap_colors(hm_big)
        assert np.any(colors_big[:, 0] > 210)  # orange/red band present

        # 4 & 5. Different vertex counts and triangle counts (subdivided mesh of same box)
        dense = cad.subdivide()
        assert len(dense.vertices) != len(cad.vertices)
        assert len(dense.faces) != len(cad.faces)
        dense_glb = _export_and_convert(dense, d, "dense")
        dev_dense, hm_dense = compare_cad_to_as_made(cad_glb, dense_glb, d / "hm_dense.glb", 0.35)
        assert dev_dense["max_deviation_mm"] < 0.25
        assert _heatmap_colors(hm_dense).shape[0] == len(dense.vertices)

        # 6. Different model orientation (rotated & translated asymmetric box)
        rot = cad.copy()
        rot.apply_transform(trimesh.transformations.rotation_matrix(np.radians(5.0), [0, 0, 1]))
        rot.apply_translation([15.0, -9.0, 6.0])
        rot_glb = _export_and_convert(rot, d, "rotated")
        dev_rot, hm_rot = compare_cad_to_as_made(cad_glb, rot_glb, d / "hm_rot.glb", 0.35)
        assert dev_rot["max_deviation_mm"] < 0.25
        assert hm_rot.exists() and hm_rot.stat().st_size > 0

        # 7. Non-watertight but surface-comparable meshes (open box with 1 removed face)
        open_cad = trimesh.Trimesh(vertices=cad.vertices.copy(), faces=cad.faces[:-1].copy(), process=False)
        open_scan = trimesh.Trimesh(vertices=slight.vertices.copy(), faces=slight.faces[:-1].copy(), process=False)
        # Keep raw open GLB directly (bypassing repair) to verify surface comparison works on open meshes
        open_cad_glb = d / "open_cad.glb"
        open_scan_glb = d / "open_scan.glb"
        trimesh.Scene(open_cad).export(open_cad_glb, file_type="glb")
        trimesh.Scene(open_scan).export(open_scan_glb, file_type="glb")
        dev_open, hm_open = compare_cad_to_as_made(open_cad_glb, open_scan_glb, d / "hm_open.glb", 0.35)
        assert dev_open["cad_volume_cm3"] is None
        assert dev_open["as_made_volume_cm3"] is None
        assert dev_open["max_deviation_mm"] > 0.0
        assert hm_open.exists() and hm_open.stat().st_size > 0

        # 8. Invalid or empty geometry raises cleanly
        empty_glb = d / "empty.glb"
        empty_glb.write_bytes(b"")
        with pytest.raises(Exception):
            compare_cad_to_as_made(cad_glb, empty_glb, d / "hm_empty.glb", 0.35)
