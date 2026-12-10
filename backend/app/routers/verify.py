"""Public QR Receipt Verification & Store-Scoped Revocation router (/api/v1/verify/*)."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import AuthPrincipal, rate_limit_dependency, require_roles
from app.services.verification import VerificationService

router = APIRouter(prefix="/verify", tags=["QR Verification"])


@router.get(
    "/{token}",
    dependencies=[Depends(rate_limit_dependency(scope="public_verify", limit=60))],
)
def verify_receipt_token(token: str):
    """Public, rate-limited verification endpoint. Never exposes customer PII."""
    service = VerificationService()
    return service.verify_qr_token(token)


@router.post("/{session_id}/revoke")
def revoke_verification_session(
    session_id: str,
    principal: AuthPrincipal = Depends(require_roles("owner", "manager", "staff")),
):
    """Revoke a QR verification session scoped to the authenticated store."""
    service = VerificationService()
    revoked = service.revoke_session(principal.store_id, session_id)
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verification session not found for this store.",
        )
    return {"status": "REVOKED", "session_id": revoked["id"], "revoked_at": revoked["revoked_at"]}
