"""Public QR Receipt Verification & Session Revocation Service (Module E)."""

from datetime import datetime, timezone
import json
from typing import Any, Dict, Optional

from app.core.crypto import SECURITY_MEANING_STATEMENT, get_key_manager, sha256_hex
from app.db import get_repository
from app.db.base import BaseRepository


class VerificationService:
    """Verifies hashed QR session tokens & Ed25519 certificates without exposing customer PII."""

    def __init__(self, repo: Optional[BaseRepository] = None):
        self._repo_override = repo

    def _repo(self) -> BaseRepository:
        return self._repo_override or get_repository()

    def verify_qr_token(self, raw_token: str) -> Dict[str, Any]:
        if not raw_token or len(raw_token.strip()) < 8:
            return {
                "status": "INVALID",
                "reason": "Malformed verification token.",
                "cryptographic_proof": {
                    "hash_matches": False,
                    "signature_valid": False,
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                },
            }

        repo = self._repo()
        token_hash = sha256_hex(raw_token.strip().encode("utf-8"))
        record = repo.get_verification_by_token_hash(token_hash)
        if not record:
            return {
                "status": "INVALID",
                "reason": "Verification token not found.",
                "cryptographic_proof": {
                    "hash_matches": False,
                    "signature_valid": False,
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                },
            }

        now_dt = datetime.now(timezone.utc)
        if record["session_status"] == "REVOKED":
            return {
                "status": "REVOKED",
                "certificate_code": record["certificate_code"],
                "store_name": record["store_name"],
                "transaction_code": record["transaction_code"],
                "revoked_at": record["revoked_at"],
                "reason": "This verification link has been revoked by the issuing store.",
                "cryptographic_proof": {
                    "hash_matches": False,
                    "signature_valid": False,
                    "signing_key_id": record["signing_key_id"],
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                },
            }

        expires_dt = datetime.fromisoformat(record["expires_at"])
        if record["session_status"] == "EXPIRED" or expires_dt < now_dt:
            return {
                "status": "EXPIRED",
                "certificate_code": record["certificate_code"],
                "store_name": record["store_name"],
                "transaction_code": record["transaction_code"],
                "expires_at": record["expires_at"],
                "reason": "This verification session has expired.",
                "cryptographic_proof": {
                    "hash_matches": False,
                    "signature_valid": False,
                    "signing_key_id": record["signing_key_id"],
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                },
            }

        try:
            payload_obj = json.loads(record["canonical_payload"])
        except Exception:
            payload_obj = {}

        crypto_check = get_key_manager().verify_payload(
            payload_obj,
            record["signature_b64"],
            record["signing_key_id"],
            expected_sha256=record["payload_sha256"],
        )

        if not crypto_check["valid"]:
            status_label = "MODIFIED" if not crypto_check["hash_matches"] else "INVALID"
            return {
                "status": status_label,
                "certificate_code": record["certificate_code"],
                "store_name": record["store_name"],
                "issued_at": record["issued_at"],
                "transaction_code": record["transaction_code"],
                "reason": crypto_check["reason"],
                "cryptographic_proof": {
                    "hash_matches": crypto_check["hash_matches"],
                    "signature_valid": crypto_check["signature_valid"],
                    "signing_key_id": record["signing_key_id"],
                    "key_status": crypto_check["key_status"],
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                },
            }

        repo.touch_transaction_session(record["session_id"], now_dt.isoformat())
        summary = payload_obj.get("summary") or {
            "net_settlement_inr": record["net_settlement_inr"],
        }

        return {
            "status": "VALID",
            "session_id": record["session_id"],
            "certificate_code": record["certificate_code"],
            "store_name": record["store_name"],
            "store_city": record["store_city"],
            "issued_at": record["issued_at"],
            "expires_at": record["expires_at"],
            "transaction_code": record["transaction_code"],
            "is_demo": record["is_demo"],
            "summary": summary,
            "cryptographic_proof": {
                "hash_matches": True,
                "signature_valid": True,
                "signing_key_id": record["signing_key_id"],
                "key_status": crypto_check["key_status"],
                "payload_sha256": record["payload_sha256"],
                "security_meaning": SECURITY_MEANING_STATEMENT,
            },
        }

    def revoke_session(self, store_id: str, session_id_or_token: str) -> Optional[Dict[str, Any]]:
        repo = self._repo()
        # Try direct session_id first, then sha256(raw_token)
        res = repo.revoke_transaction_session(store_id, session_id_or_token)
        if not res:
            token_hash = sha256_hex(session_id_or_token.strip().encode("utf-8"))
            res = repo.revoke_transaction_session(store_id, token_hash)
        return res
