"""3D Digital Twin CAD Upload, Conversion & Three-Lock Comparison router (/api/v1/digital-twin/*)."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.crypto import canonical_json_bytes, sha256_hex
from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.db.base import BaseRepository
from app.services.cad_pipeline import (
    ALLOY_DENSITIES_G_CM3,
    SUPPORTED_CAD_EXTENSIONS,
    compare_cad_to_as_made,
    convert_cad_file_to_glb,
)
from app.services.ledger import LedgerService
from app.services.ledger_stub import Phase1LedgerStub, get_ledger_service

router = APIRouter(prefix="/digital-twin", tags=["3D Digital Twin"])

MAX_CAD_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB


def _process_cad_background(
    store_id: str,
    model_id: str,
    original_path_str: str,
    glb_path_str: str,
    ext: str,
    unit_system: str,
) -> None:
    repo = get_repository()
    now = datetime.now(timezone.utc).isoformat()
    repo.update_cad_model(store_id, model_id, {"status": "PROCESSING", "updated_at": now})
    try:
        meta = convert_cad_file_to_glb(
            Path(original_path_str),
            Path(glb_path_str),
            ext,
            unit_system=unit_system,
        )
        repo.update_cad_model(
            store_id,
            model_id,
            {
                "status": "READY",
                "glb_path": glb_path_str,
                "error_message": None,
                "metadata_json": json.dumps(meta),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
    except Exception as exc:
        repo.update_cad_model(
            store_id,
            model_id,
            {
                "status": "FAILED",
                "error_message": str(exc)[:500],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )


@router.post("/models/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_cad_model(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    role_kind: Literal["CAD_MASTER", "AS_MADE"] = Form("CAD_MASTER"),
    unit_system: Literal["mm", "cm", "in"] = Form("mm"),
    job_id: Optional[str] = Form(None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
    repo: BaseRepository = Depends(get_repository),
):
    """Upload a 3D CAD or As-Made scan file, validate it, and convert it to GLB in background."""
    filename = Path(file.filename or "model").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_CAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported CAD/3D format '{ext or 'unknown'}'. "
                f"Supported: {', '.join(sorted(SUPPORTED_CAD_EXTENSIONS))}"
            ),
        )

    if job_id:
        job = repo.get_job_card(principal.store_id, job_id)
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced job card not found in this store.",
            )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Uploaded file is empty.")
    if len(content) > MAX_CAD_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="CAD file exceeds 50 MB upload limit.",
        )

    settings = get_settings()
    model_id = str(uuid4())
    model_dir = settings.uploads_dir / principal.store_id / "digital_twin" / model_id
    model_dir.mkdir(parents=True, exist_ok=True)
    original_path = model_dir / f"original{ext}"
    glb_path = model_dir / "model.glb"
    original_path.write_bytes(content)

    now = datetime.now(timezone.utc).isoformat()
    record = {
        "id": model_id,
        "store_id": principal.store_id,
        "job_id": job_id or None,
        "role_kind": role_kind,
        "original_filename": filename,
        "original_format": ext.lstrip(".").upper(),
        "original_path": str(original_path),
        "glb_path": None,
        "file_size_bytes": len(content),
        "status": "QUEUED",
        "error_message": None,
        "metadata_json": json.dumps(
            {
                "unit_system": unit_system,
                "dimensions_mm": None,
                "volume_cm3": None,
                "surface_area_mm2": None,
                "vertex_count": None,
                "triangle_count": None,
            }
        ),
        "uploaded_by": principal.user_id,
        "created_at": now,
        "updated_at": now,
    }
    created = repo.create_cad_model(record)

    if not isinstance(get_ledger_service(), Phase1LedgerStub):
        LedgerService(repo).append_event(
            store_id=principal.store_id,
            event_type="CAD_MODEL_UPLOADED",
            entity_type="cad_model",
            entity_id=model_id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"Uploaded {role_kind} file {filename} ({len(content)} bytes, unit={unit_system})",
            payload={"model_id": model_id, "role_kind": role_kind, "filename": filename, "unit_system": unit_system},
        )

    background_tasks.add_task(
        _process_cad_background,
        principal.store_id,
        model_id,
        str(original_path),
        str(glb_path),
        ext,
        unit_system,
    )
    return created


@router.get("/models")
def list_models(
    job_id: Optional[str] = Query(default=None),
    role_kind: Optional[Literal["CAD_MASTER", "AS_MADE"]] = Query(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_cad_models(principal.store_id, job_id=job_id, role_kind=role_kind)
    return {"items": items, "total": len(items)}


@router.get("/models/{model_id}")
def get_model(
    model_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    model = repo.get_cad_model(principal.store_id, model_id)
    if not model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CAD model not found in this store.")
    return model


@router.get("/models/{model_id}/glb")
def download_model_glb(
    model_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    model = repo.get_cad_model(principal.store_id, model_id)
    if not model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CAD model not found in this store.")
    if model["status"] != "READY" or not model.get("glb_path"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Converted GLB model is not ready yet.")
    path = Path(model["glb_path"])
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Converted GLB file missing on storage.")
    return FileResponse(path, media_type="model/gltf-binary", filename=f"{model_id}.glb")


class CompareRequest(BaseModel):
    cad_model_id: str
    as_made_model_id: Optional[str] = None
    job_id: Optional[str] = None
    tolerance_mm: float = Field(default=0.35, gt=0.01, le=5.0)
    alloy_code: Optional[Literal["24K", "22K", "18K", "14K", "9K", "SILVER_925", "PLATINUM_950"]] = None
    measured_mass_g: Optional[float] = Field(default=None, gt=0)


@router.post("/compare", status_code=status.HTTP_201_CREATED)
def run_comparison(
    body: CompareRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
    repo: BaseRepository = Depends(get_repository),
):
    """Run real CAD-to-As-Made geometric comparison and authoritative Three-Lock evaluation."""
    cad_model = repo.get_cad_model(principal.store_id, body.cad_model_id)
    if not cad_model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CAD Master model not found in this store.")
    if cad_model["status"] != "READY" or not cad_model.get("glb_path"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="CAD Master model is not ready.")

    job = repo.get_job_card(principal.store_id, body.job_id) if body.job_id else None
    if body.job_id and not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job card not found in this store.")

    as_made_model = (
        repo.get_cad_model(principal.store_id, body.as_made_model_id) if body.as_made_model_id else None
    )
    if body.as_made_model_id and not as_made_model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="As-Made scan not found in this store.")
    if as_made_model and (as_made_model["status"] != "READY" or not as_made_model.get("glb_path")):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="As-Made scan is not ready.")

    inspection_id = str(uuid4())
    settings = get_settings()
    heatmap_path: Optional[Path] = None
    deviation: Optional[Dict[str, Any]] = None

    # 1. SHAPE LOCK
    if as_made_model:
        heatmap_out = (
            settings.uploads_dir / principal.store_id / "digital_twin" / "inspections" / f"{inspection_id}_heatmap.glb"
        )
        deviation, heatmap_path = compare_cad_to_as_made(
            Path(cad_model["glb_path"]),
            Path(as_made_model["glb_path"]),
            heatmap_out,
            body.tolerance_mm,
        )
        max_dev = deviation["max_deviation_mm"]
        shape_status = "PASS" if max_dev <= body.tolerance_mm else "FAIL"
        shape_lock = {
            "lock_name": "Shape Lock",
            "status": shape_status,
            "result_label": "Within Tolerance" if shape_status == "PASS" else "Exceeds Tolerance",
            "measured_value": f"{max_dev:.4f} mm max (RMS {deviation['rms_deviation_mm']:.4f} mm)",
            "expected_value": f"<= {body.tolerance_mm:.2f} mm",
            "explanation": f"{deviation['within_tolerance_pct']:.1f}% of surface vertices within ±{body.tolerance_mm:.2f} mm ({deviation['alignment_method']}).",
        }
    else:
        shape_lock = {
            "lock_name": "Shape Lock",
            "status": "AWAITING_REFERENCE_MODEL",
            "result_label": "Awaiting Reference Model",
            "measured_value": "Awaiting As-Made Scan",
            "expected_value": f"<= {body.tolerance_mm:.2f} mm",
            "explanation": "Deviation analysis unavailable. Upload an As-Made 3D scan.",
        }

    # 2. VOLUME LOCK (validates watertightness, winding consistency, degenerate faces)
    meta = cad_model.get("metadata") or {}
    is_watertight = bool(meta.get("is_watertight"))
    is_winding = bool(meta.get("is_winding_consistent"))
    degenerate_faces = int(meta.get("degenerate_faces") or 0)
    cad_vol_cm3 = meta.get("volume_cm3")

    if not is_watertight or not is_winding or degenerate_faces > 0 or cad_vol_cm3 is None:
        volume_lock = {
            "lock_name": "Volume Lock",
            "status": "INVALID_MESH",
            "result_label": "Non-Watertight / Open Mesh",
            "measured_value": "Enclosed volume unreliable",
            "expected_value": "Watertight manifold mesh",
            "explanation": (
                f"Watertight: {is_watertight}, Winding consistent: {is_winding}, "
                f"Degenerate faces: {degenerate_faces}. Enclosed volume cannot be certified."
            ),
        }
    elif job and job.get("returned_piece_g") is not None:
        ret_g = float(job["returned_piece_g"])
        exp_min = float(job["expected_min_g"])
        exp_max = float(job["expected_max_g"])
        vol_status = "PASS" if exp_min <= ret_g <= exp_max else "WARNING"
        volume_lock = {
            "lock_name": "Volume Lock",
            "status": vol_status,
            "result_label": "Valid Watertight Mesh",
            "measured_value": f"{cad_vol_cm3:.4f} cm³ ({cad_vol_cm3 * 1000:.1f} mm³)",
            "expected_value": f"{exp_min:.2f}–{exp_max:.2f} g band",
            "explanation": f"Watertight manifold mesh ({meta.get('triangle_count', 0)} triangles) paired with job return weight.",
        }
    else:
        volume_lock = {
            "lock_name": "Volume Lock",
            "status": "PASS",
            "result_label": "Valid Watertight Mesh",
            "measured_value": f"{cad_vol_cm3:.4f} cm³ ({cad_vol_cm3 * 1000:.1f} mm³)",
            "expected_value": "Watertight manifold",
            "explanation": f"Mesh is watertight and winding-consistent ({meta.get('vertex_count', 0)} vertices, {meta.get('triangle_count', 0)} triangles).",
        }

    # 3. METAL LOCK: Expected mass = Valid volume (cm^3) * Material density (g/cm^3)
    eff_alloy = body.alloy_code or (job.get("purity_karat") if job else None)
    eff_measured_mass = body.measured_mass_g
    if eff_measured_mass is None and job and job.get("returned_piece_g") is not None:
        eff_measured_mass = float(job["returned_piece_g"])

    if cad_vol_cm3 is not None and eff_alloy in ALLOY_DENSITIES_G_CM3 and eff_measured_mass is not None:
        density = ALLOY_DENSITIES_G_CM3[eff_alloy]
        expected_mass_g = cad_vol_cm3 * density
        discrepancy_g = eff_measured_mass - expected_mass_g
        pct_discrepancy = (abs(discrepancy_g) / expected_mass_g) * 100.0 if expected_mass_g > 0 else 0.0
        metal_status = "PASS" if pct_discrepancy <= 2.0 else "WARNING" if pct_discrepancy <= 5.0 else "FAIL"
        metal_lock = {
            "lock_name": "Metal Lock",
            "status": metal_status,
            "result_label": f"{eff_alloy} ({density:.2f} g/cm³)",
            "measured_value": f"{eff_measured_mass:.3f} g vs {expected_mass_g:.3f} g exp ({pct_discrepancy:.2f}%)",
            "expected_value": f"{expected_mass_g:.3f} g (±2%)",
            "explanation": (
                f"Expected mass = {cad_vol_cm3:.4f} cm³ × {density:.2f} g/cm³ = {expected_mass_g:.3f} g. "
                f"Discrepancy: {discrepancy_g:+.3f} g ({pct_discrepancy:.2f}%)."
            ),
        }
    else:
        metal_lock = {
            "lock_name": "Metal Lock",
            "status": "AWAITING_DATA",
            "result_label": "Awaiting Data",
            "measured_value": "Awaiting Data",
            "expected_value": "Valid volume + alloy + measured mass",
            "explanation": "Requires watertight volume, selected alloy density, and trusted measured mass (g).",
        }

    statuses = [shape_lock["status"], volume_lock["status"], metal_lock["status"]]
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "INVALID_MESH" in statuses:
        overall = "INVALID_MESH"
    elif "WARNING" in statuses:
        overall = "WARNING"
    elif "AWAITING_REFERENCE_MODEL" in statuses or "AWAITING_DATA" in statuses:
        overall = "AWAITING_DATA"
    else:
        overall = "PASS"

    now = datetime.now(timezone.utc).isoformat()
    report_hash = sha256_hex(
        canonical_json_bytes(
            {
                "cad_model_id": cad_model["id"],
                "as_made_model_id": as_made_model["id"] if as_made_model else None,
                "overall": overall,
                "deviation": deviation,
                "now": now,
            }
        )
    )

    row = {
        "id": inspection_id,
        "store_id": principal.store_id,
        "job_id": body.job_id,
        "cad_model_id": cad_model["id"],
        "as_made_model_id": as_made_model["id"] if as_made_model else None,
        "tolerance_mm": str(body.tolerance_mm),
        "deviation_json": json.dumps(deviation) if deviation else None,
        "shape_lock_json": json.dumps(shape_lock),
        "volume_lock_json": json.dumps(volume_lock),
        "metal_lock_json": json.dumps(metal_lock),
        "overall_status": overall,
        "heatmap_glb_path": str(heatmap_path) if heatmap_path else None,
        "report_hash": report_hash,
        "created_by": principal.user_id,
        "created_at": now,
    }
    created = repo.create_digital_twin_inspection(row)

    if not isinstance(get_ledger_service(), Phase1LedgerStub):
        LedgerService(repo).append_event(
            store_id=principal.store_id,
            event_type="DIGITAL_TWIN_INSPECTION",
            entity_type="digital_twin_inspection",
            entity_id=inspection_id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            description=f"3D Digital Twin inspection ({overall}) for CAD {cad_model['original_filename']}",
            payload={"inspection_id": inspection_id, "overall_status": overall, "report_hash": report_hash},
        )

    return created


@router.get("/inspections")
def list_inspections(
    job_id: Optional[str] = Query(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_digital_twin_inspections(principal.store_id, job_id=job_id)
    return {"items": items, "total": len(items)}


@router.get("/inspections/{inspection_id}/heatmap.glb")
def download_heatmap_glb(
    inspection_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    insp = repo.get_digital_twin_inspection(principal.store_id, inspection_id)
    if not insp or not insp.get("heatmap_glb_path"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Heatmap GLB not found for this inspection.")
    path = Path(insp["heatmap_glb_path"])
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Heatmap file missing on storage.")
    return FileResponse(path, media_type="model/gltf-binary", filename=f"{inspection_id}_heatmap.glb")
