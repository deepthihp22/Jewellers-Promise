"""3D Digital Twin CAD Upload, Conversion & Three-Lock Comparison router (/api/v1/digital-twin/*)."""

from datetime import datetime, timezone
import gc
import json
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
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
from app.services.storage_service import (
    ensure_local_from_private_storage,
    fetch_private_evidence_bytes,
    store_private_evidence_file,
    upload_private_object,
)

router = APIRouter(prefix="/digital-twin", tags=["3D Digital Twin"])

MAX_CAD_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_EVIDENCE_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
ALLOWED_EVIDENCE_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
EVIDENCE_MIME_MAP = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def _resolve_alloy_code(
    alloy_code: Optional[str],
    expected_metal_type: Optional[str],
    expected_purity: Optional[str],
) -> Optional[str]:
    if alloy_code and alloy_code in ALLOY_DENSITIES_G_CM3:
        return alloy_code
    purity = (expected_purity or "").strip().upper()
    if expected_metal_type == "SILVER":
        return "SILVER_925"
    if expected_metal_type == "PLATINUM":
        return "PLATINUM_950"
    if expected_metal_type == "GOLD":
        if purity in ("24K", "999", "995"):
            return "24K"
        if purity in ("22K", "916"):
            return "22K"
        if purity in ("18K", "750"):
            return "18K"
        if purity in ("14K", "585"):
            return "14K"
        if purity in ("9K", "375"):
            return "9K"
    return purity if purity in ALLOY_DENSITIES_G_CM3 else None


def _process_cad_background(
    store_id: str,
    model_id: str,
    original_path_str: str,
    glb_path_str: str,
    ext: str,
    unit_system: str,
    content_type: str = "application/octet-stream",
) -> None:
    repo = get_repository()
    now = datetime.now(timezone.utc).isoformat()
    repo.update_cad_model(store_id, model_id, {"status": "PROCESSING", "updated_at": now})
    try:
        orig_path = Path(original_path_str)
        try:
            if orig_path.exists():
                upload_private_object(
                    f"{store_id}/digital_twin/{model_id}/original{ext}",
                    orig_path.read_bytes(),
                    content_type,
                )
        except Exception:
            pass
        meta = convert_cad_file_to_glb(
            orig_path,
            Path(glb_path_str),
            ext,
            unit_system=unit_system,
        )
        existing = repo.get_cad_model(store_id, model_id) or {}
        existing_meta = existing.get("metadata") or {}
        if existing_meta.get("file_sha256"):
            meta["file_sha256"] = existing_meta["file_sha256"]
        if existing_meta.get("idempotency_key"):
            meta["idempotency_key"] = existing_meta["idempotency_key"]
        try:
            glb_bytes = Path(glb_path_str).read_bytes()
            upload_private_object(
                f"{store_id}/digital_twin/{model_id}/model.glb",
                glb_bytes,
                "model/gltf-binary",
            )
        except Exception:
            pass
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
    except MemoryError:
        repo.update_cad_model(
            store_id,
            model_id,
            {
                "status": "FAILED",
                "error_message": "Insufficient server memory to process this CAD file. Try a lower-resolution export or increase backend RAM.",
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
    finally:
        gc.collect()


@router.post("/models/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_cad_model(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    role_kind: Literal["CAD_MASTER", "AS_MADE"] = Form("CAD_MASTER"),
    unit_system: Literal["mm", "cm", "in"] = Form("mm"),
    job_id: Optional[str] = Form(None),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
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

    file_hash = sha256_hex(content)
    idem_key = (idempotency_key or "").strip() or None
    if idem_key:
        for existing in repo.list_cad_models(principal.store_id, job_id=job_id, role_kind=role_kind):
            existing_meta = existing.get("metadata") or {}
            if (
                existing_meta.get("idempotency_key") == idem_key
                and existing_meta.get("file_sha256") == file_hash
            ):
                return existing

    settings = get_settings()
    model_id = str(uuid4())
    model_dir = settings.uploads_dir / principal.store_id / "digital_twin" / model_id
    model_dir.mkdir(parents=True, exist_ok=True)
    original_path = model_dir / f"original{ext}"
    glb_path = model_dir / "model.glb"
    original_path.write_bytes(content)

    now = datetime.now(timezone.utc).isoformat()
    meta_dict: Dict[str, Any] = {
        "unit_system": unit_system,
        "file_sha256": file_hash,
        "dimensions_mm": None,
        "volume_cm3": None,
        "surface_area_mm2": None,
        "vertex_count": None,
        "triangle_count": None,
    }
    if idem_key:
        meta_dict["idempotency_key"] = idem_key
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
        "metadata_json": json.dumps(meta_dict),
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
        file.content_type or "application/octet-stream",
    )
    return created


EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "assets" / "examples"
EXAMPLE_CAD_SPECS = {
    "CAD_MASTER": {
        "filename": "Example_Solitaire_Band_CAD_Master.stl",
        "file_path": EXAMPLES_DIR / "example_cad_master.stl",
        "label": "Example CAD Master",
    },
    "AS_MADE": {
        "filename": "Example_Solitaire_Band_As_Made.stl",
        "file_path": EXAMPLES_DIR / "example_as_made.stl",
        "label": "Example As-Made Scan",
    },
}
EXAMPLE_INSPECTION_DEFAULTS = {
    "tolerance_mm": 0.35,
    "expected_volume_cm3": 0.6864,
    "permitted_volume_deviation_pct": 5.0,
    "expected_metal_type": "GOLD",
    "expected_purity": "22K",
    "alloy_code": "22K",
    "measured_mass_g": 12.15,
}


@router.get("/examples")
def get_example_cad_info(
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
):
    """Describe preloaded example CAD Master and As-Made geometry files and preconfigured setup defaults."""
    assets = {}
    for role_kind, spec in EXAMPLE_CAD_SPECS.items():
        p = spec["file_path"]
        assets[role_kind] = {
            "role_kind": role_kind,
            "label": spec["label"],
            "filename": spec["filename"],
            "available": p.exists(),
            "file_size_bytes": p.stat().st_size if p.exists() else 0,
        }
    return {
        "assets": assets,
        "inspection_defaults": EXAMPLE_INSPECTION_DEFAULTS,
        "note": "Real watertight ring STL files with a controlled radial shoulder deviation for Shape Lock and heatmap inspection.",
    }


class LoadExamplesRequest(BaseModel):
    role_kind: Literal["BOTH", "CAD_MASTER", "AS_MADE"] = "BOTH"


@router.post("/examples/load", status_code=status.HTTP_201_CREATED)
def load_example_cad_models(
    body: LoadExamplesRequest,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
    repo: BaseRepository = Depends(get_repository),
):
    """Load real preloaded example CAD Master / As-Made STL files into this shop's registry idempotently."""
    target_roles = ["CAD_MASTER", "AS_MADE"] if body.role_kind == "BOTH" else [body.role_kind]
    existing = repo.list_cad_models(principal.store_id)
    settings = get_settings()
    loaded: Dict[str, Any] = {}

    for rk in target_roles:
        spec = EXAMPLE_CAD_SPECS[rk]
        src_path = spec["file_path"]
        if not src_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Example asset for {rk} is unavailable on the server.",
            )
        content = src_path.read_bytes()
        content_hash = sha256_hex(content)

        # Reuse existing example record for this shop if already loaded and READY
        match = next(
            (
                m
                for m in existing
                if m.get("role_kind") == rk
                and (m.get("metadata") or {}).get("is_example") is True
                and (m.get("metadata") or {}).get("file_sha256") == content_hash
                and m.get("status") == "READY"
            ),
            None,
        )
        if match:
            loaded[rk] = match
            continue

        model_id = str(uuid4())
        model_dir = settings.uploads_dir / principal.store_id / "digital_twin" / model_id
        model_dir.mkdir(parents=True, exist_ok=True)
        original_path = model_dir / "original.stl"
        glb_path = model_dir / "model.glb"
        original_path.write_bytes(content)

        meta = convert_cad_file_to_glb(original_path, glb_path, ".stl", unit_system="mm")
        meta["file_sha256"] = content_hash
        meta["is_example"] = True
        try:
            upload_private_object(
                f"{principal.store_id}/digital_twin/{model_id}/original.stl",
                content,
                "application/octet-stream",
            )
            upload_private_object(
                f"{principal.store_id}/digital_twin/{model_id}/model.glb",
                glb_path.read_bytes(),
                "model/gltf-binary",
            )
        except Exception:
            pass

        now = datetime.now(timezone.utc).isoformat()
        record = {
            "id": model_id,
            "store_id": principal.store_id,
            "job_id": None,
            "role_kind": rk,
            "original_filename": spec["filename"],
            "original_format": "STL",
            "original_path": str(original_path),
            "glb_path": str(glb_path),
            "file_size_bytes": len(content),
            "status": "READY",
            "error_message": None,
            "metadata_json": json.dumps(meta),
            "uploaded_by": principal.user_id,
            "created_at": now,
            "updated_at": now,
        }
        loaded[rk] = repo.create_cad_model(record)

    return {
        "models": loaded,
        "inspection_defaults": EXAMPLE_INSPECTION_DEFAULTS,
    }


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


@router.post("/models/{model_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_model_processing(
    model_id: str,
    background_tasks: BackgroundTasks,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
    repo: BaseRepository = Depends(get_repository),
):
    """Re-queue geometry processing for a failed or stuck model using its stored original file."""
    model = repo.get_cad_model(principal.store_id, model_id)
    if not model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CAD model not found in this store.")

    settings = get_settings()
    ext = f".{str(model.get('original_format') or 'stl').lower().lstrip('.')}"
    orig_path = Path(model.get("original_path") or "")
    glb_path = Path(
        model.get("glb_path")
        or (settings.uploads_dir / principal.store_id / "digital_twin" / model_id / "model.glb")
    )
    if not ensure_local_from_private_storage(
        orig_path, f"{principal.store_id}/digital_twin/{model_id}/original{ext}"
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original CAD file is not available in storage. Please re-upload the file.",
        )

    unit_sys = ((model.get("metadata") or {}).get("unit_system")) or "mm"
    updated = repo.update_cad_model(
        principal.store_id,
        model_id,
        {
            "status": "QUEUED",
            "error_message": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    background_tasks.add_task(
        _process_cad_background,
        principal.store_id,
        model_id,
        str(orig_path),
        str(glb_path),
        ext,
        unit_sys,
        "application/octet-stream",
    )
    return updated or model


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
    if not ensure_local_from_private_storage(path, f"{principal.store_id}/digital_twin/{model_id}/model.glb"):
        # Attempt on-demand re-conversion if original CAD exists locally or in Supabase Storage
        orig_path = Path(model.get("original_path") or "")
        ext = f".{str(model.get('original_format') or '').lower()}"
        unit_sys = ((model.get("metadata") or {}).get("unit_system")) or "mm"
        if ensure_local_from_private_storage(orig_path, f"{principal.store_id}/digital_twin/{model_id}/original{ext}"):
            try:
                convert_cad_file_to_glb(orig_path, path, ext, unit_system=unit_sys)
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Converted GLB file missing on storage.",
                ) from exc
        else:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Converted GLB file missing on storage.")
    return FileResponse(path, media_type="model/gltf-binary", filename=f"{model_id}.glb")


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_evidence_document(
    file: UploadFile = File(...),
    document_kind: Literal["MATERIAL_CERTIFICATE", "ASSAY_REPORT"] = Form(...),
    job_id: Optional[str] = Form(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
    repo: BaseRepository = Depends(get_repository),
):
    """Upload a Material Certificate or Assay Report to protected store-isolated storage."""
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Missing document filename.")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported evidence format '{ext}'. Allowed: PDF, PNG, JPG, JPEG.",
        )

    if job_id:
        job = repo.get_job_card(principal.store_id, job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced job card not found in this store.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Uploaded document is empty.")
    if len(content) > MAX_EVIDENCE_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Evidence document exceeds 15 MB limit.",
        )

    doc_id = str(uuid4())
    safe_name = Path(file.filename).name.replace("..", "_").replace("/", "_").replace("\\", "_")
    mime_type = file.content_type or EVIDENCE_MIME_MAP.get(ext, "application/octet-stream")
    digest = sha256_hex(content)

    try:
        local_path, bucket, object_key = store_private_evidence_file(
            principal.store_id, doc_id, safe_name, content, mime_type
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    now = datetime.now(timezone.utc).isoformat()
    record = {
        "id": doc_id,
        "store_id": principal.store_id,
        "job_id": job_id or None,
        "document_kind": document_kind,
        "original_filename": safe_name,
        "mime_type": mime_type,
        "file_size_bytes": len(content),
        "storage_bucket": bucket,
        "storage_path": object_key,
        "local_path": str(local_path),
        "sha256": digest,
        "verification_status": "UPLOADED",
        "verification_notes": "Stored in private shop evidence vault; awaiting Three-Lock verification.",
        "uploaded_by": principal.user_id,
        "created_at": now,
    }
    created = repo.create_digital_twin_document(record)
    return created


@router.get("/documents")
def list_evidence_documents(
    job_id: Optional[str] = Query(default=None),
    document_kind: Optional[Literal["MATERIAL_CERTIFICATE", "ASSAY_REPORT"]] = Query(default=None),
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    items = repo.list_digital_twin_documents(principal.store_id, job_id=job_id, document_kind=document_kind)
    return {"items": items, "total": len(items)}


@router.get("/documents/{doc_id}/download")
def download_evidence_document(
    doc_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar", "auditor")),
    repo: BaseRepository = Depends(get_repository),
):
    doc = repo.get_digital_twin_document(principal.store_id, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence document not found in this store.")
    content = fetch_private_evidence_bytes(
        doc.get("storage_bucket") or "",
        doc.get("storage_path") or "",
        doc.get("local_path") or "",
    )
    if content is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence file missing on storage.")
    return Response(
        content=content,
        media_type=doc.get("mime_type") or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{doc["original_filename"]}"'},
    )


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence_document(
    doc_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff", "karigar")),
    repo: BaseRepository = Depends(get_repository),
):
    """Remove a store-owned Material Certificate or Assay Report reference."""
    doc = repo.get_digital_twin_document(principal.store_id, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence document not found in this store.")
    repo.delete_digital_twin_document(principal.store_id, doc_id)
    local_p = Path(doc.get("local_path") or "")
    if local_p.exists():
        try:
            local_p.unlink()
        except OSError:
            pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class CompareRequest(BaseModel):
    cad_model_id: str
    as_made_model_id: Optional[str] = None
    job_id: Optional[str] = None
    tolerance_mm: float = Field(default=0.35, gt=0.01, le=5.0)
    alloy_code: Optional[Literal["24K", "22K", "18K", "14K", "9K", "SILVER_925", "PLATINUM_950"]] = None
    measured_mass_g: Optional[float] = Field(default=None, gt=0)
    expected_volume_cm3: Optional[float] = Field(default=None, gt=0)
    permitted_volume_deviation_pct: float = Field(default=5.0, gt=0, le=50.0)
    expected_metal_type: Optional[Literal["GOLD", "SILVER", "PLATINUM"]] = None
    expected_purity: Optional[str] = None
    material_certificate_id: Optional[str] = None
    assay_report_id: Optional[str] = None
    inspection_setup: bool = False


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

    material_cert = (
        repo.get_digital_twin_document(principal.store_id, body.material_certificate_id)
        if body.material_certificate_id
        else None
    )
    if body.material_certificate_id and not material_cert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material Certificate not found in this store.")

    assay_report = (
        repo.get_digital_twin_document(principal.store_id, body.assay_report_id)
        if body.assay_report_id
        else None
    )
    if body.assay_report_id and not assay_report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assay Report not found in this store.")

    inspection_id = str(uuid4())
    settings = get_settings()
    heatmap_path: Optional[Path] = None
    deviation: Optional[Dict[str, Any]] = None

    # 1. SHAPE LOCK
    if as_made_model:
        ensure_local_from_private_storage(
            Path(cad_model["glb_path"]),
            f"{principal.store_id}/digital_twin/{cad_model['id']}/model.glb",
        )
        ensure_local_from_private_storage(
            Path(as_made_model["glb_path"]),
            f"{principal.store_id}/digital_twin/{as_made_model['id']}/model.glb",
        )
        heatmap_out = (
            settings.uploads_dir / principal.store_id / "digital_twin" / "inspections" / f"{inspection_id}_heatmap.glb"
        )
        deviation, heatmap_path = compare_cad_to_as_made(
            Path(cad_model["glb_path"]),
            Path(as_made_model["glb_path"]),
            heatmap_out,
            body.tolerance_mm,
        )
        try:
            upload_private_object(
                f"{principal.store_id}/digital_twin/inspections/{inspection_id}_heatmap.glb",
                heatmap_path.read_bytes(),
                "model/gltf-binary",
            )
        except Exception:
            pass
        max_dev = deviation["max_deviation_mm"]
        cad_hash = (cad_model.get("metadata") or {}).get("file_sha256")
        scan_hash = (as_made_model.get("metadata") or {}).get("file_sha256")
        is_identical_file = bool(
            as_made_model["id"] == cad_model["id"]
            or (cad_hash and scan_hash and cad_hash == scan_hash)
        )
        identical_file_note = (
            " Exact file match verified (0.0000 mm uniform green heatmap generated)."
            if is_identical_file
            else ""
        )
        shape_status = "PASS" if max_dev <= body.tolerance_mm else "FAIL"
        shape_lock = {
            "lock_name": "Shape Lock",
            "status": shape_status,
            "result_label": (
                "Exact Match (Zero Deviation)"
                if is_identical_file and shape_status == "PASS"
                else "Within Tolerance"
                if shape_status == "PASS"
                else "Exceeds Tolerance"
            ),
            "measured_value": f"{max_dev:.4f} mm max (RMS {deviation['rms_deviation_mm']:.4f} mm · Mean {deviation['mean_abs_deviation_mm']:.4f} mm)",
            "expected_value": f"<= {body.tolerance_mm:.2f} mm",
            "explanation": (
                f"CAD Master ({cad_model['original_filename']}) vs As-Made ({as_made_model['original_filename']}): "
                f"{deviation['within_tolerance_pct']:.1f}% of vertices within ±{body.tolerance_mm:.2f} mm ({deviation['alignment_method']}).{identical_file_note}"
            ),
        }
    else:
        shape_lock = {
            "lock_name": "Shape Lock",
            "status": "AWAITING_DATA" if body.inspection_setup else "AWAITING_REFERENCE_MODEL",
            "result_label": "Awaiting Data" if body.inspection_setup else "Awaiting Reference Model",
            "measured_value": "Awaiting As-Made Scan",
            "expected_value": f"<= {body.tolerance_mm:.2f} mm",
            "explanation": "Both Approved CAD Master and As-Made 3D model are required. Upload an As-Made scan to run deviation analysis.",
        }

    # 2. VOLUME LOCK (validates watertightness, winding consistency, degenerate faces)
    meta = cad_model.get("metadata") or {}
    is_watertight = bool(meta.get("is_watertight"))
    is_winding = bool(meta.get("is_winding_consistent"))
    degenerate_faces = int(meta.get("degenerate_faces") or 0)
    cad_vol_cm3 = meta.get("volume_cm3")

    if not is_watertight or not is_winding or degenerate_faces > 0 or cad_vol_cm3 is None:
        diag = meta.get("mesh_diagnostics") or ""
        est_vol = meta.get("estimated_volume_cm3")
        vol_method = meta.get("volume_method") or "UNAVAILABLE"
        est_note = (
            f" Approximate non-certified {vol_method} volume: {est_vol:.4f} cm³ ({est_vol * 1000:.1f} mm³)."
            if est_vol is not None
            else ""
        )
        volume_lock = {
            "lock_name": "Volume Lock",
            "status": "INVALID_MESH",
            "result_label": "Estimated Only (Open Mesh)" if est_vol is not None else "Non-Watertight / Open Mesh",
            "measured_value": (
                f"~{est_vol:.4f} cm³ ({vol_method} · Uncertified)"
                if est_vol is not None
                else "Enclosed volume unreliable"
            ),
            "expected_value": "Watertight manifold mesh",
            "explanation": (
                f"Watertight: {is_watertight}, Winding consistent: {is_winding}, "
                f"Degenerate faces: {degenerate_faces}. Enclosed volume cannot be certified.{est_note}"
                + (f" {diag}" if diag else "")
            ),
        }
    elif body.expected_volume_cm3 is not None:
        vol_method = meta.get("volume_method") or ("REPAIRED" if meta.get("repaired") else "EXACT")
        vol_diff_cm3 = float(cad_vol_cm3) - float(body.expected_volume_cm3)
        vol_diff_pct = (abs(vol_diff_cm3) / float(body.expected_volume_cm3)) * 100.0
        vol_status = "PASS" if vol_diff_pct <= body.permitted_volume_deviation_pct else "FAIL"
        volume_lock = {
            "lock_name": "Volume Lock",
            "status": vol_status,
            "result_label": f"Within Volume Band ({vol_method})" if vol_status == "PASS" else f"Volume Deviation Exceeded ({vol_method})",
            "measured_value": f"{cad_vol_cm3:.4f} cm³ ({cad_vol_cm3 * 1000:.1f} mm³) · {vol_method} · {vol_diff_pct:.2f}% diff",
            "expected_value": f"{body.expected_volume_cm3:.4f} cm³ (±{body.permitted_volume_deviation_pct:.1f}%)",
            "explanation": (
                f"Watertight manifold mesh ({vol_method}). Actual {cad_vol_cm3:.4f} cm³ vs expected {body.expected_volume_cm3:.4f} cm³ "
                f"({vol_diff_cm3:+.4f} cm³ / {vol_diff_pct:.2f}% vs ±{body.permitted_volume_deviation_pct:.1f}% permitted)."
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
    elif body.inspection_setup:
        volume_lock = {
            "lock_name": "Volume Lock",
            "status": "AWAITING_DATA",
            "result_label": "Awaiting Expected Volume",
            "measured_value": f"{cad_vol_cm3:.4f} cm³ ({cad_vol_cm3 * 1000:.1f} mm³)",
            "expected_value": f"Expected volume (±{body.permitted_volume_deviation_pct:.1f}%)",
            "explanation": "Mesh is watertight and valid, but no expected volume specification was provided.",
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
    eff_alloy = _resolve_alloy_code(
        body.alloy_code,
        body.expected_metal_type,
        body.expected_purity or (job.get("purity_karat") if job else None),
    )
    eff_measured_mass = body.measured_mass_g
    if eff_measured_mass is None and job and job.get("returned_piece_g") is not None:
        eff_measured_mass = float(job["returned_piece_g"])

    has_evidence_docs = bool(material_cert or assay_report)
    if body.inspection_setup and not has_evidence_docs:
        evidence_missing_reason = (
            "CAD geometry and entered metal/purity alone cannot verify physical composition. "
            "Upload a Material Certificate or Assay Report to verify Metal Lock."
        )
        metal_lock = {
            "lock_name": "Metal Lock",
            "status": "AWAITING_DATA",
            "result_label": "Awaiting Evidence",
            "measured_value": "Awaiting Certificate / Assay",
            "expected_value": f"{body.expected_metal_type or 'Metal'} {body.expected_purity or eff_alloy or ''}".strip() or "Material Certificate + Assay Report",
            "explanation": evidence_missing_reason,
        }
    elif cad_vol_cm3 is not None and eff_alloy in ALLOY_DENSITIES_G_CM3 and eff_measured_mass is not None:
        density = ALLOY_DENSITIES_G_CM3[eff_alloy]
        expected_mass_g = cad_vol_cm3 * density
        discrepancy_g = eff_measured_mass - expected_mass_g
        pct_discrepancy = (abs(discrepancy_g) / expected_mass_g) * 100.0 if expected_mass_g > 0 else 0.0
        metal_status = "PASS" if pct_discrepancy <= 2.0 else "WARNING" if pct_discrepancy <= 5.0 else "FAIL"
        evidence_names = [d["original_filename"] for d in (material_cert, assay_report) if d]
        evidence_note = f" Evidence: {', '.join(evidence_names)}." if evidence_names else ""
        metal_lock = {
            "lock_name": "Metal Lock",
            "status": metal_status,
            "result_label": f"{eff_alloy} ({density:.2f} g/cm³)",
            "measured_value": f"{eff_measured_mass:.3f} g vs {expected_mass_g:.3f} g exp ({pct_discrepancy:.2f}%)",
            "expected_value": f"{expected_mass_g:.3f} g (±2%)",
            "explanation": (
                f"Expected mass = {cad_vol_cm3:.4f} cm³ × {density:.2f} g/cm³ = {expected_mass_g:.3f} g. "
                f"Discrepancy: {discrepancy_g:+.3f} g ({pct_discrepancy:.2f}%).{evidence_note}"
            ),
        }
    else:
        metal_lock = {
            "lock_name": "Metal Lock",
            "status": "AWAITING_DATA",
            "result_label": "Awaiting Data",
            "measured_value": "Awaiting Data",
            "expected_value": "Valid volume + alloy + measured mass + evidence",
            "explanation": (
                "Requires watertight volume, expected metal/purity, uploaded certificate/assay evidence, and measured mass (g)."
                if body.inspection_setup
                else "Requires watertight volume, selected alloy density, and trusted measured mass (g)."
            ),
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

    setup_config = {
        "expected_volume_cm3": body.expected_volume_cm3,
        "permitted_volume_deviation_pct": body.permitted_volume_deviation_pct,
        "expected_metal_type": body.expected_metal_type,
        "expected_purity": body.expected_purity,
        "material_certificate_id": body.material_certificate_id,
        "assay_report_id": body.assay_report_id,
        "inspection_setup": body.inspection_setup,
    }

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
        "setup_config_json": json.dumps(setup_config),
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
    if not ensure_local_from_private_storage(
        path, f"{principal.store_id}/digital_twin/inspections/{inspection_id}_heatmap.glb"
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Heatmap file missing on storage.")
    return FileResponse(path, media_type="model/gltf-binary", filename=f"{inspection_id}_heatmap.glb")
