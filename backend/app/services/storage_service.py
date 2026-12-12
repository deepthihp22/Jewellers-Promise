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
