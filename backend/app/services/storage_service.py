"""Private evidence document storage helper (local + Supabase Storage)."""

from pathlib import Path
from typing import Optional, Tuple

import httpx

from app.core.config import get_settings


def store_private_evidence_file(
    store_id: str,
    doc_id: str,
    safe_filename: str,
    content: bytes,
    mime_type: str,
) -> Tuple[Path, str, str]:
    """Persist evidence bytes to local store folder and private Supabase Storage when configured."""
    settings = get_settings()
    docs_dir = settings.uploads_dir / store_id / "digital_twin" / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)
    local_path = docs_dir / f"{doc_id}_{safe_filename}"
    local_path.write_bytes(content)

    bucket = settings.supabase_storage_bucket or "jewelers-evidence"
    object_key = f"{store_id}/digital_twin/documents/{doc_id}_{safe_filename}"

    if settings.supabase_configured:
        url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{object_key}"
        headers = {
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "apikey": settings.supabase_service_role_key,
            "Content-Type": mime_type,
            "x-upsert": "true",
        }
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, content=content, headers=headers)
                if resp.status_code >= 400:
                    raise RuntimeError(f"Supabase Storage upload rejected ({resp.status_code}).")
        except httpx.HTTPError as exc:
            raise RuntimeError("Failed to upload evidence document to private storage.") from exc

    return local_path, bucket, object_key


def upload_private_object(object_key: str, content: bytes, mime_type: str = "application/octet-stream") -> None:
    """Upload bytes to private Supabase Storage when configured."""
    settings = get_settings()
    if not settings.supabase_configured:
        return
    bucket = settings.supabase_storage_bucket or "jewelers-evidence"
    url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{object_key}"
    headers = {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
        "Content-Type": mime_type,
        "x-upsert": "true",
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, content=content, headers=headers)
            if resp.status_code >= 400:
                raise RuntimeError(f"Supabase Storage upload rejected ({resp.status_code}).")
    except httpx.HTTPError as exc:
        raise RuntimeError("Failed to upload object to private storage.") from exc


def ensure_local_from_private_storage(local_path: Path, object_key: str) -> bool:
    """Return True if local_path exists or was restored from private Supabase Storage."""
    if local_path.exists():
        return True
    settings = get_settings()
    if not settings.supabase_configured or not object_key:
        return False
    bucket = settings.supabase_storage_bucket or "jewelers-evidence"
    url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/authenticated/{bucket}/{object_key}"
    headers = {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200 and resp.content:
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_bytes(resp.content)
                return True
    except httpx.HTTPError:
        return False
    return False


def fetch_private_evidence_bytes(storage_bucket: str, storage_path: str, local_path: str) -> Optional[bytes]:
    """Read evidence bytes from local storage or private Supabase Storage."""
    path = Path(local_path)
    if path.exists():
        return path.read_bytes()

    settings = get_settings()
    if settings.supabase_configured and storage_path:
        url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/authenticated/{storage_bucket}/{storage_path}"
        headers = {
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "apikey": settings.supabase_service_role_key,
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                return resp.content
    return None
