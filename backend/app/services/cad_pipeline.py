"""Real 3D CAD Conversion, Mesh Validation & Geometric Deviation Pipeline."""

from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from scipy.spatial import cKDTree
import trimesh

SUPPORTED_CAD_EXTENSIONS = {
    ".step",
    ".stp",
    ".igs",
    ".iges",
    ".stl",
    ".obj",
    ".glb",
    ".gltf",
    ".3dm",
}

UNIT_TO_MM: Dict[str, float] = {
    "mm": 1.0,
    "cm": 10.0,
    "in": 25.4,
}

# Approved jewellery alloy densities in g/cm^3 (used strictly when user configures alloy)
ALLOY_DENSITIES_G_CM3: Dict[str, float] = {
    "24K": 19.32,
    "22K": 17.70,
    "18K": 15.58,
    "14K": 13.07,
    "9K": 11.40,
    "SILVER_925": 10.36,
    "PLATINUM_950": 20.10,
}


def _load_rhino_3dm(file_path: Path) -> trimesh.Scene:
    import rhino3dm

    model = rhino3dm.File3dm.Read(str(file_path))
    if model is None:
        raise ValueError("Unable to parse 3DM file.")

    scene = trimesh.Scene()
    added = 0
    for idx, obj in enumerate(model.Objects):
        geom = obj.Geometry
        name = obj.Attributes.Name or f"component_{idx + 1}"
        meshes_to_add: List[trimesh.Trimesh] = []

        if isinstance(geom, rhino3dm.Mesh):
            verts = np.array([[v.X, v.Y, v.Z] for v in geom.Vertices], dtype=np.float64)
            faces = []
            for f in geom.Faces:
                faces.append([f[0], f[1], f[2]])
                if len(f) == 4 and f[2] != f[3]:
                    faces.append([f[0], f[2], f[3]])
            if len(verts) > 0 and len(faces) > 0:
                meshes_to_add.append(trimesh.Trimesh(vertices=verts, faces=np.array(faces, dtype=np.int64), process=False))
        elif isinstance(geom, rhino3dm.Brep):
            for face in geom.Faces:
                rm = face.GetMesh(rhino3dm.MeshType.Render)
                if rm is not None and len(rm.Vertices) > 0 and len(rm.Faces) > 0:
                    verts = np.array([[v.X, v.Y, v.Z] for v in rm.Vertices], dtype=np.float64)
                    faces = []
                    for f in rm.Faces:
                        faces.append([f[0], f[1], f[2]])
                        if len(f) == 4 and f[2] != f[3]:
                            faces.append([f[0], f[2], f[3]])
                    meshes_to_add.append(trimesh.Trimesh(vertices=verts, faces=np.array(faces, dtype=np.int64), process=False))

        for m_idx, m in enumerate(meshes_to_add):
            comp_name = name if m_idx == 0 else f"{name}_{m_idx + 1}"
            scene.add_geometry(m, node_name=comp_name, geom_name=comp_name)
            added += 1

    if added == 0:
        raise ValueError(
            "No renderable mesh or tessellated Brep found in 3DM file. Save the Rhino file with shaded/render meshes enabled."
        )
    return scene


def load_geometry(file_path: Path, ext: str) -> trimesh.Scene:
    ext_lower = ext.lower()
    if ext_lower not in SUPPORTED_CAD_EXTENSIONS:
        raise ValueError(f"Unsupported CAD format '{ext}'.")

    if ext_lower == ".3dm":
        return _load_rhino_3dm(file_path)

    loaded = trimesh.load(str(file_path), file_type=ext_lower.lstrip("."), force="scene")
    if isinstance(loaded, trimesh.Trimesh):
        scene = trimesh.Scene()
        scene.add_geometry(loaded, node_name=file_path.stem, geom_name=file_path.stem)
        return scene
    if isinstance(loaded, trimesh.Scene):
        if len(loaded.geometry) == 0:
            raise ValueError("Uploaded CAD file contains no 3D geometry.")
        return loaded
    raise ValueError("Uploaded file could not be parsed as 3D geometry.")


def _scene_to_merged_mesh(scene: trimesh.Scene) -> trimesh.Trimesh:
    meshes = [
        g for g in scene.dump(concatenate=False) if isinstance(g, trimesh.Trimesh) and len(g.vertices) > 0
    ]
    if not meshes:
        raise ValueError("No valid triangle meshes found in geometry.")
    if len(meshes) == 1:
        return meshes[0]
    return trimesh.util.concatenate(meshes)


def convert_cad_file_to_glb(
    original_path: Path,
    glb_path: Path,
    ext: str,
    unit_system: str = "mm",
) -> Dict[str, Any]:
    """Convert uploaded CAD/mesh file to browser-ready GLB and extract validated mesh metadata."""
    scale_mm = UNIT_TO_MM.get(unit_system.lower(), 1.0)
    scene = load_geometry(original_path, ext)
    if scale_mm != 1.0:
        scene = scene.copy()
        scene.apply_scale(scale_mm)

    merged = _scene_to_merged_mesh(scene)
    if len(merged.vertices) == 0 or len(merged.faces) == 0:
        raise ValueError("Mesh has zero vertices or faces.")

    # Validate triangle areas for degenerate faces
    areas = merged.area_faces
    degenerate_faces = int(np.sum(areas <= 1e-12)) if areas is not None else 0

    extents = merged.extents if merged.extents is not None else np.array([0.0, 0.0, 0.0])
    total_vertices = int(sum(len(g.vertices) for g in scene.geometry.values() if hasattr(g, "vertices")))
    total_faces = int(sum(len(g.faces) for g in scene.geometry.values() if hasattr(g, "faces")))

    is_watertight = bool(merged.is_watertight)
    is_winding_consistent = bool(merged.is_winding_consistent)
    # Volume is ONLY reported when the mesh is watertight and winding-consistent
    volume_cm3 = (
        round(float(abs(merged.volume)) / 1000.0, 4)
        if (is_watertight and is_winding_consistent and float(abs(merged.volume)) > 0)
        else None
    )
    surface_area_mm2 = round(float(merged.area), 3) if merged.area is not None else None
    source_units = getattr(scene, "units", None) or unit_system.lower()

    glb_path.parent.mkdir(parents=True, exist_ok=True)
    glb_bytes = scene.export(file_type="glb")
    glb_path.write_bytes(glb_bytes)

    return {
        "unit_system": unit_system.lower(),
        "source_units": str(source_units),
        "dimensions_mm": {
            "x": round(float(extents[0]), 3),
            "y": round(float(extents[1]), 3),
            "z": round(float(extents[2]), 3),
        },
        "volume_cm3": volume_cm3,
        "surface_area_mm2": surface_area_mm2,
        "is_watertight": is_watertight,
        "is_winding_consistent": is_winding_consistent,
        "degenerate_faces": degenerate_faces,
        "mesh_valid": bool(is_watertight and is_winding_consistent and degenerate_faces == 0),
        "vertex_count": total_vertices,
        "triangle_count": total_faces,
        "component_count": len(scene.geometry),
        "components": list(scene.geometry.keys())[:50],
        "unit_note": f"Interpreted source coordinates as {unit_system.lower()} and normalized to millimetres (mm).",
    }


def compare_cad_to_as_made(
    cad_glb_path: Path,
    as_made_glb_path: Path,
    heatmap_glb_path: Path,
    tolerance_mm: float,
) -> Tuple[Dict[str, Any], Path]:
    """Align As-Made scan to CAD Master, compute surface deviations, and export heatmap GLB."""
    cad_scene = trimesh.load(str(cad_glb_path), file_type="glb", force="scene")
    as_made_scene = trimesh.load(str(as_made_glb_path), file_type="glb", force="scene")

    cad_mesh = _scene_to_merged_mesh(cad_scene)
    as_made_mesh = _scene_to_merged_mesh(as_made_scene).copy()

    cad_center = cad_mesh.bounding_box.centroid
    as_center = as_made_mesh.bounding_box.centroid
    cad_centered = cad_mesh.copy()
    cad_centered.apply_translation(-cad_center)
    as_made_mesh.apply_translation(-as_center)

    cad_samples, _ = trimesh.sample.sample_surface(
        cad_centered, min(25000, max(4000, len(cad_centered.faces) * 2)), seed=42
    )
    cad_ref_points = (
        np.vstack([cad_centered.vertices, cad_samples]) if len(cad_centered.vertices) > 0 else cad_samples
    )
    tree = cKDTree(cad_ref_points)
    dists, _ = tree.query(as_made_mesh.vertices, workers=-1)
    base_rms = float(np.sqrt(np.mean(np.square(dists))))

    alignment_method = "Centroid Alignment"
    try:
        icp_count = min(2000, max(500, len(as_made_mesh.vertices)))
        src_pts, _ = trimesh.sample.sample_surface(as_made_mesh, icp_count, seed=42)
        dst_pts, _ = trimesh.sample.sample_surface(cad_centered, icp_count, seed=43)
        matrix, _transformed, _cost = trimesh.registration.icp(
            src_pts, dst_pts, initial=np.eye(4), threshold=1e-4, max_iterations=30, scale=False
        )
        icp_candidate = as_made_mesh.copy()
        icp_candidate.apply_transform(matrix)
        icp_dists, _ = tree.query(icp_candidate.vertices, workers=-1)
        icp_rms = float(np.sqrt(np.mean(np.square(icp_dists))))
        if icp_rms < base_rms - 1e-6:
            as_made_mesh = icp_candidate
            dists = icp_dists
            alignment_method = "Centroid + ICP Surface Registration"
    except Exception:
        pass

    min_dev = float(np.min(dists))
    max_dev = float(np.max(dists))
    mean_dev = float(np.mean(dists))
    rms_dev = float(np.sqrt(np.mean(np.square(dists))))
    within_pct = float(np.mean(dists <= tolerance_mm) * 100.0)

    colors = np.zeros((len(as_made_mesh.vertices), 4), dtype=np.uint8)
    tol = max(tolerance_mm, 1e-4)
    ratios = dists / tol
    for i, r in enumerate(ratios):
        if r <= 0.72:
            colors[i] = [45, 122, 88, 255]
        elif r <= 1.15:
            t = (r - 0.72) / 0.43
            colors[i] = [
                int(45 + t * (212 - 45)),
                int(122 + t * (136 - 122)),
                int(88 + t * (42 - 88)),
                255,
            ]
        else:
            t = min(1.0, (r - 1.15) / 0.85)
            colors[i] = [
                int(212 + t * (184 - 212)),
                int(136 + t * (50 - 136)),
                int(42 + t * (71 - 42)),
                255,
            ]

    as_made_mesh.visual = trimesh.visual.ColorVisuals(mesh=as_made_mesh, vertex_colors=colors)
    out_scene = trimesh.Scene()
    out_scene.add_geometry(as_made_mesh, node_name="deviation_heatmap", geom_name="deviation_heatmap")
    heatmap_glb_path.parent.mkdir(parents=True, exist_ok=True)
    heatmap_glb_path.write_bytes(out_scene.export(file_type="glb"))

    cad_vol = (
        round(float(abs(cad_centered.volume)) / 1000.0, 4)
        if (cad_centered.is_watertight and cad_centered.is_winding_consistent)
        else None
    )
    as_vol = (
        round(float(abs(as_made_mesh.volume)) / 1000.0, 4)
        if (as_made_mesh.is_watertight and as_made_mesh.is_winding_consistent)
        else None
    )

    deviation_summary = {
        "min_deviation_mm": round(min_dev, 4),
        "max_deviation_mm": round(max_dev, 4),
        "mean_abs_deviation_mm": round(mean_dev, 4),
        "rms_deviation_mm": round(rms_dev, 4),
        "within_tolerance_pct": round(within_pct, 2),
        "exceeds_tolerance_pct": round(100.0 - within_pct, 2),
        "tolerance_mm": round(tolerance_mm, 3),
        "cad_volume_cm3": cad_vol,
        "as_made_volume_cm3": as_vol,
        "alignment_method": alignment_method,
        "sampling_strategy": f"25k/dense uniform surface sample ({len(cad_samples)} reference points vs {len(as_made_mesh.vertices)} scan vertices)",
        "limitations": (
            "Surface deviation is measured via nearest-neighbor distance from As-Made vertices to sampled CAD surface "
            "after centroid/ICP registration. Internal cavities and uncalibrated scan scales affect accuracy."
        ),
    }
    return deviation_summary, heatmap_glb_path
