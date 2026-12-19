"""Real 3D CAD Conversion, Mesh Validation & Geometric Deviation Pipeline."""

import gc
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components as csgraph_connected_components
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


def _count_connected_components(mesh: trimesh.Trimesh) -> int:
    """Count connected vertex components using scipy sparse graph (low memory vs mesh.split())."""
    n_verts = len(mesh.vertices)
    if n_verts == 0 or len(mesh.faces) == 0:
        return 0
    try:
        edges = mesh.edges_unique
        if len(edges) == 0:
            return n_verts
        data = np.ones(len(edges), dtype=np.int8)
        adj = csr_matrix((data, (edges[:, 0], edges[:, 1])), shape=(n_verts, n_verts))
        n_comp, _ = csgraph_connected_components(adj, directed=False)
        return int(n_comp)
    except Exception:
        return 1


def _count_edge_topology(mesh: trimesh.Trimesh) -> Tuple[int, int]:
    """Count open boundary edges (count==1) and non-manifold edges (count>2) in one pass."""
    if len(mesh.faces) == 0:
        return 0, 0
    # Use uint64 packing when vertex count fits in 32 bits for much lower memory than np.unique(axis=0)
    n_verts = len(mesh.vertices)
    edges = np.sort(mesh.edges, axis=1)
    if n_verts < (1 << 31):
        packed = (edges[:, 0].astype(np.uint64) << np.uint64(32)) | edges[:, 1].astype(np.uint64)
        _, counts = np.unique(packed, return_counts=True)
    else:
        _, counts = np.unique(edges, axis=0, return_counts=True)
    boundary = int(np.sum(counts == 1))
    non_manifold = int(np.sum(counts > 2))
    return boundary, non_manifold


def _validate_and_repair_mesh(mesh: trimesh.Trimesh, mutate_in_place: bool = False) -> Tuple[trimesh.Trimesh, Dict[str, Any]]:
    """Inspect mesh topology, attempt conservative repair if needed, and re-verify watertightness."""
    raw_areas = mesh.area_faces
    raw_degenerate = int(np.sum(raw_areas <= 1e-12)) if raw_areas is not None else 0
    raw_watertight = bool(mesh.is_watertight)
    raw_winding = bool(mesh.is_winding_consistent)
    raw_boundary, raw_non_manifold = _count_edge_topology(mesh)
    components = _count_connected_components(mesh)

    if raw_watertight and raw_winding and raw_degenerate == 0 and float(abs(mesh.volume)) > 0:
        return mesh, {
            "is_watertight": True,
            "is_winding_consistent": True,
            "degenerate_faces": 0,
            "boundary_edges": 0,
            "non_manifold_edges": 0,
            "connected_components": components,
            "repaired": False,
            "repair_attempted": False,
            "repair_actions": [],
            "mesh_diagnostics": "Mesh is watertight and winding-consistent without repair.",
        }

    # Attempt conservative non-destructive repair
    repaired = mesh if mutate_in_place else mesh.copy()
    actions: List[str] = []
    try:
        before_verts = len(repaired.vertices)
        repaired.merge_vertices()
        if len(repaired.vertices) < before_verts:
            actions.append(f"merged {before_verts - len(repaired.vertices)} duplicate/seam vertices")
    except Exception:
        pass

    try:
        if repaired.area_faces is not None:
            valid_mask = repaired.area_faces > 1e-12
            if not np.all(valid_mask):
                removed = int(np.sum(~valid_mask))
                repaired.update_faces(valid_mask)
                actions.append(f"removed {removed} degenerate faces")
        unique_mask = repaired.unique_faces()
        if not np.all(unique_mask):
            removed_dup = int(np.sum(~unique_mask))
            repaired.update_faces(unique_mask)
            actions.append(f"removed {removed_dup} duplicate faces")
        repaired.remove_unreferenced_vertices()
    except Exception:
        pass

    try:
        if not repaired.is_watertight:
            trimesh.repair.fill_holes(repaired)
            actions.append("attempted boundary hole filling")
    except Exception as exc:
        actions.append(f"boundary hole filling failed: {type(exc).__name__}")

    try:
        trimesh.repair.fix_winding(repaired)
        trimesh.repair.fix_normals(repaired)
        actions.append("recalculated face winding and normals")
    except Exception as exc:
        actions.append(f"winding/normal recalculation failed: {type(exc).__name__}")

    post_areas = repaired.area_faces
    post_degenerate = int(np.sum(post_areas <= 1e-12)) if post_areas is not None else 0
    post_watertight = bool(repaired.is_watertight)
    post_winding = bool(repaired.is_winding_consistent)
    post_boundary, post_non_manifold = _count_edge_topology(repaired)
    post_valid = bool(
        post_watertight
        and post_winding
        and post_degenerate == 0
        and len(repaired.faces) > 0
        and float(abs(repaired.volume)) > 0
    )

    if post_valid:
        diag = f"Mesh repaired successfully ({', '.join(actions)}). Watertightness verified post-repair."
        return repaired, {
            "is_watertight": True,
            "is_winding_consistent": True,
            "degenerate_faces": 0,
            "boundary_edges": post_boundary,
            "non_manifold_edges": post_non_manifold,
            "connected_components": components,
            "repaired": True,
            "repair_attempted": True,
            "repair_actions": actions,
            "mesh_diagnostics": diag,
        }

    diag = (
        f"Mesh remains non-watertight/invalid after conservative repair (boundary edges: {post_boundary}, "
        f"non-manifold edges: {post_non_manifold}, watertight: {post_watertight}, "
        f"winding consistent: {post_winding}, degenerate faces: {post_degenerate}, components: {components}). "
        "Close open surface loops or resolve non-manifold/shared edges in CAD before volume certification."
    )
    return mesh, {
        "is_watertight": raw_watertight,
        "is_winding_consistent": raw_winding,
        "degenerate_faces": raw_degenerate,
        "boundary_edges": post_boundary,
        "non_manifold_edges": post_non_manifold,
        "connected_components": components,
        "repaired": False,
        "repair_attempted": True,
        "repair_actions": actions,
        "mesh_diagnostics": diag,
    }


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

    single_geom = len(scene.geometry) == 1
    merged_raw = _scene_to_merged_mesh(scene)
    if len(merged_raw.vertices) == 0 or len(merged_raw.faces) == 0:
        raise ValueError("Mesh has zero vertices or faces.")

    # Export GLB before mutating/repairing if we mutate in place, to keep peak RAM low
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    with glb_path.open("wb") as f:
        scene.export(file_obj=f, file_type="glb")

    total_vertices = int(sum(len(g.vertices) for g in scene.geometry.values() if hasattr(g, "vertices")))
    total_faces = int(sum(len(g.faces) for g in scene.geometry.values() if hasattr(g, "faces")))
    component_count = len(scene.geometry)
    component_names = list(scene.geometry.keys())[:50]
    source_units = getattr(scene, "units", None) or unit_system.lower()

    if single_geom:
        del scene
        gc.collect()

    merged, topo = _validate_and_repair_mesh(merged_raw, mutate_in_place=single_geom)
    degenerate_faces = int(topo["degenerate_faces"])

    extents = merged.extents if merged.extents is not None else np.array([0.0, 0.0, 0.0])

    is_watertight = bool(topo["is_watertight"])
    is_winding_consistent = bool(topo["is_winding_consistent"])
    repaired = bool(topo["repaired"])

    # Volume calculation hierarchy:
    # 1. EXACT: watertight, winding-consistent, 0 degenerate faces without repair
    # 2. REPAIRED: watertight, winding-consistent, 0 degenerate faces after conservative repair
    # 3. ESTIMATED: signed/voxel approximation for open meshes (clearly flagged as non-certified)
    # 4. UNAVAILABLE: geometry too small/degenerate to estimate
    volume_cm3 = None
    estimated_volume_cm3 = None
    volume_method = "UNAVAILABLE"
    volume_confidence = "NONE"

    if is_watertight and is_winding_consistent and degenerate_faces == 0:
        raw_vol_mm3 = float(abs(merged.volume))
        if raw_vol_mm3 > 0:
            volume_cm3 = round(raw_vol_mm3 / 1000.0, 4)
            volume_method = "REPAIRED" if repaired else "EXACT"
            volume_confidence = "HIGH" if not repaired else "MEDIUM"
    else:
        # Attempt conservative geometric/voxel volume estimation for open meshes
        # ONLY for display/diagnostic reference — NEVER presented as certified volume_cm3.
        try:
            max_extent = float(np.max(extents))
            if max_extent > 0 and len(merged.faces) <= 150_000:
                pitch = max(max_extent / 48.0, 0.2)
                vox = merged.voxelized(pitch=pitch)
                vox_filled = vox.fill()
                est_mm3 = float(vox_filled.volume)
                if est_mm3 > 0 and np.isfinite(est_mm3):
                    estimated_volume_cm3 = round(est_mm3 / 1000.0, 4)
                    volume_method = "ESTIMATED"
                    volume_confidence = "LOW"
        except Exception:
            pass
        if estimated_volume_cm3 is None:
            try:
                signed_mm3 = float(abs(merged.volume))
                if signed_mm3 > 0 and np.isfinite(signed_mm3):
                    estimated_volume_cm3 = round(signed_mm3 / 1000.0, 4)
                    volume_method = "ESTIMATED"
                    volume_confidence = "LOW"
            except Exception:
                pass

    surface_area_mm2 = round(float(merged.area), 3) if merged.area is not None else None

    return {
        "unit_system": unit_system.lower(),
        "source_units": str(source_units),
        "dimensions_mm": {
            "x": round(float(extents[0]), 3),
            "y": round(float(extents[1]), 3),
            "z": round(float(extents[2]), 3),
        },
        "volume_cm3": volume_cm3,
        "estimated_volume_cm3": estimated_volume_cm3,
        "volume_method": volume_method,
        "volume_confidence": volume_confidence,
        "surface_area_mm2": surface_area_mm2,
        "is_watertight": is_watertight,
        "is_winding_consistent": is_winding_consistent,
        "degenerate_faces": degenerate_faces,
        "boundary_edges": topo["boundary_edges"],
        "non_manifold_edges": topo["non_manifold_edges"],
        "connected_components": topo["connected_components"],
        "repaired": topo["repaired"],
        "repair_attempted": topo["repair_attempted"],
        "repair_actions": topo["repair_actions"],
        "mesh_diagnostics": topo["mesh_diagnostics"],
        "mesh_valid": bool(is_watertight and is_winding_consistent and degenerate_faces == 0),
        "vertex_count": total_vertices,
        "triangle_count": total_faces,
        "component_count": component_count,
        "components": component_names,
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
    if len(cad_mesh.vertices) == 0 or len(cad_mesh.faces) == 0:
        raise ValueError("CAD Master mesh contains no valid geometry for surface comparison.")
    if len(as_made_mesh.vertices) == 0 or len(as_made_mesh.faces) == 0:
        raise ValueError("As-Made mesh contains no valid geometry for surface comparison.")

    cad_center = cad_mesh.bounding_box.centroid
    as_center = as_made_mesh.bounding_box.centroid
    cad_centered = cad_mesh.copy()
    cad_centered.apply_translation(-cad_center)
    as_made_mesh.apply_translation(-as_center)

    cad_samples, _ = trimesh.sample.sample_surface(
        cad_centered, min(25000, max(12000, len(cad_centered.faces) * 2)), seed=42
    )
    cad_ref_points = (
        np.vstack([cad_centered.vertices, cad_samples]) if len(cad_centered.vertices) > 0 else cad_samples
    )
    tree = cKDTree(cad_ref_points)
    dists, _ = tree.query(as_made_mesh.vertices, workers=-1)
    base_rms = float(np.sqrt(np.mean(np.square(dists))))

    alignment_method = "Centroid Alignment"
    try:
        icp_count = min(2000, max(1500, len(as_made_mesh.vertices)))
        src_pts, _ = trimesh.sample.sample_surface(as_made_mesh, icp_count, seed=42)
        dst_pts, _ = trimesh.sample.sample_surface(cad_centered, icp_count, seed=43)
        matrix, _transformed, _cost = trimesh.registration.icp(
            src_pts, dst_pts, initial=np.eye(4), threshold=1e-5, max_iterations=80, scale=False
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

    tol = max(float(tolerance_mm), 1e-4)
    ratios = np.nan_to_num(dists / tol, nan=0.0, posinf=2.0, neginf=0.0)
    colors = np.empty((len(as_made_mesh.vertices), 4), dtype=np.uint8)
    colors[:, 3] = 255

    low_mask = ratios <= 0.5
    mid_mask = (~low_mask) & (ratios <= 1.0)
    high_mask = ~(low_mask | mid_mask)

    if np.any(low_mask):
        t = ratios[low_mask] / 0.5
        colors[low_mask, 0] = (34 + t * (190 - 34)).astype(np.uint8)
        colors[low_mask, 1] = (139 + t * (210 - 139)).astype(np.uint8)
        colors[low_mask, 2] = (94 + t * (75 - 94)).astype(np.uint8)
    if np.any(mid_mask):
        t = (ratios[mid_mask] - 0.5) / 0.5
        colors[mid_mask, 0] = (190 + t * (249 - 190)).astype(np.uint8)
        colors[mid_mask, 1] = (210 + t * (115 - 210)).astype(np.uint8)
        colors[mid_mask, 2] = (75 + t * (22 - 75)).astype(np.uint8)
    if np.any(high_mask):
        t = np.minimum(1.0, (ratios[high_mask] - 1.0) / 0.5)
        colors[high_mask, 0] = (249 + t * (220 - 249)).astype(np.uint8)
        colors[high_mask, 1] = (115 + t * (38 - 115)).astype(np.uint8)
        colors[high_mask, 2] = (22 + t * (38 - 22)).astype(np.uint8)

    sample_count = len(cad_samples)
    del cad_samples, cad_ref_points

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
        "sampling_strategy": f"25k/dense uniform surface sample ({sample_count} reference points vs {len(as_made_mesh.vertices)} scan vertices)",
        "limitations": (
            "Surface deviation is measured via nearest-neighbor distance from As-Made vertices to sampled CAD surface "
            "after centroid/ICP registration. Internal cavities and uncalibrated scan scales affect accuracy."
        ),
    }
    return deviation_summary, heatmap_glb_path
