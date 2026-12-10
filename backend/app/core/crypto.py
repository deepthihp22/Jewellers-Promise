"""Ed25519 Digital Gold Twin cryptographic signing, key rotation, and verification."""

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from app.core.config import get_settings


SECURITY_MEANING_STATEMENT = (
    "A valid digital signature verifies the integrity of signed data and the signing key's identity. "
    "It does not independently prove the physical authenticity or purity of gold. "
    "SHA-256 alone is not a digital signature."
)


def _canonical_json_default(obj: Any) -> str:
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def canonical_json_bytes(payload: Dict[str, Any]) -> bytes:
    """Serialize payload deterministically to canonical UTF-8 JSON bytes."""
    serialized = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=_canonical_json_default,
    )
    return serialized.encode("utf-8")


def sha256_hex(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest."""
    return hashlib.sha256(data).hexdigest()


@dataclass
class KeyRecord:
    key_id: str
    algorithm: str
    public_key_b64: str
    status: str  # ACTIVE | ROTATED | REVOKED
    created_at: str
    rotated_at: Optional[str] = None


class SigningKeyManager:
    """Manages server-side Ed25519 signing keys with versioning and safe rotation."""

    def __init__(self, key_dir: Optional[Path] = None):
        settings = get_settings()
        self._key_dir = key_dir or (settings.data_dir / "keys")
        self._key_dir.mkdir(parents=True, exist_ok=True)
        self._registry_file = self._key_dir / "keys_metadata.json"
        self._private_keys: Dict[str, Ed25519PrivateKey] = {}
        self._records: Dict[str, KeyRecord] = {}
        self._active_key_id: str = settings.signing_key_id
        self._load_or_initialize(settings.ed25519_private_key_b64, settings.signing_key_id)

    def _load_or_initialize(self, env_private_b64: str, default_key_id: str) -> None:
        if self._registry_file.exists():
            raw = json.loads(self._registry_file.read_text(encoding="utf-8"))
            for item in raw.get("keys", []):
                rec = KeyRecord(**item)
                self._records[rec.key_id] = rec
                if rec.status == "ACTIVE":
                    self._active_key_id = rec.key_id
            for key_id in list(self._records.keys()):
                priv_path = self._key_dir / f"{key_id}.priv"
                if priv_path.exists():
                    seed = base64.b64decode(priv_path.read_text(encoding="utf-8").strip())
                    self._private_keys[key_id] = Ed25519PrivateKey.from_private_bytes(seed)

        if env_private_b64:
            seed = base64.b64decode(env_private_b64.strip())
            priv = Ed25519PrivateKey.from_private_bytes(seed)
            pub_b64 = self._pub_b64(priv.public_key())
            self._private_keys[default_key_id] = priv
            if default_key_id not in self._records:
                self._records[default_key_id] = KeyRecord(
                    key_id=default_key_id,
                    algorithm="Ed25519",
                    public_key_b64=pub_b64,
                    status="ACTIVE",
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            self._active_key_id = default_key_id
            self._persist_registry()
            return

        if not self._records or self._active_key_id not in self._private_keys:
            self._generate_and_store_key(default_key_id)

    @staticmethod
    def _pub_b64(pub: Ed25519PublicKey) -> str:
        raw = pub.public_bytes(encoding=Encoding.Raw, format=PublicFormat.Raw)
        return base64.b64encode(raw).decode("ascii")

    def _generate_and_store_key(self, key_id: str) -> KeyRecord:
        priv = Ed25519PrivateKey.generate()
        seed = priv.private_bytes(
            encoding=Encoding.Raw,
            format=PrivateFormat.Raw,
            encryption_algorithm=NoEncryption(),
        )
        priv_path = self._key_dir / f"{key_id}.priv"
        priv_path.write_text(base64.b64encode(seed).decode("ascii"), encoding="utf-8")
        self._private_keys[key_id] = priv
        rec = KeyRecord(
            key_id=key_id,
            algorithm="Ed25519",
            public_key_b64=self._pub_b64(priv.public_key()),
            status="ACTIVE",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._records[key_id] = rec
        self._active_key_id = key_id
        self._persist_registry()
        return rec

    def _persist_registry(self) -> None:
        payload = {
            "active_key_id": self._active_key_id,
            "keys": [vars(r) for r in self._records.values()],
        }
        self._registry_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def rotate_key(self, new_key_id: Optional[str] = None) -> KeyRecord:
        """Rotate signing key safely: mark previous ACTIVE as ROTATED, keep public key for verification."""
        now = datetime.now(timezone.utc).isoformat()
        for rec in self._records.values():
            if rec.status == "ACTIVE":
                rec.status = "ROTATED"
                rec.rotated_at = now
        next_num = len(self._records) + 1
        target_id = new_key_id or f"jp-ed25519-v{next_num}"
        if target_id in self._records:
            target_id = f"{target_id}-{int(datetime.now(timezone.utc).timestamp())}"
        return self._generate_and_store_key(target_id)

    def revoke_key(self, key_id: str) -> KeyRecord:
        if key_id not in self._records:
            raise KeyError(f"Unknown signing key: {key_id}")
        self._records[key_id].status = "REVOKED"
        self._persist_registry()
        return self._records[key_id]

    @property
    def active_key_id(self) -> str:
        return self._active_key_id

    def list_public_keys(self) -> list[dict]:
        return [vars(r) for r in self._records.values()]

    def get_public_key_record(self, key_id: str) -> Optional[KeyRecord]:
        return self._records.get(key_id)

    def sign_canonical_payload(self, payload: Dict[str, Any]) -> Dict[str, str]:
        """Hash canonical JSON with SHA-256 and sign canonical bytes using active Ed25519 key."""
        key_id = self._active_key_id
        priv = self._private_keys.get(key_id)
        if not priv:
            raise RuntimeError(f"Active private key '{key_id}' is unavailable on server.")
        canonical = canonical_json_bytes(payload)
        digest_hex = sha256_hex(canonical)
        signature = priv.sign(canonical)
        return {
            "payload_sha256": digest_hex,
            "signature_b64": base64.b64encode(signature).decode("ascii"),
            "signing_key_id": key_id,
            "algorithm": "Ed25519",
        }

    def verify_payload(
        self,
        payload: Dict[str, Any],
        signature_b64: str,
        signing_key_id: str,
        expected_sha256: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify SHA-256 digest and Ed25519 signature against stored public key metadata."""
        canonical = canonical_json_bytes(payload)
        computed_sha256 = sha256_hex(canonical)
        hash_matches = True if expected_sha256 is None else (computed_sha256 == expected_sha256)

        rec = self._records.get(signing_key_id)
        if not rec:
            return {
                "valid": False,
                "hash_matches": hash_matches,
                "signature_valid": False,
                "key_status": "UNKNOWN",
                "computed_sha256": computed_sha256,
                "reason": f"Signing key '{signing_key_id}' not found in key registry.",
                "security_meaning": SECURITY_MEANING_STATEMENT,
            }

        if rec.status == "REVOKED":
            return {
                "valid": False,
                "hash_matches": hash_matches,
                "signature_valid": False,
                "key_status": rec.status,
                "computed_sha256": computed_sha256,
                "reason": f"Signing key '{signing_key_id}' has been REVOKED.",
                "security_meaning": SECURITY_MEANING_STATEMENT,
            }

        try:
            pub_bytes = base64.b64decode(rec.public_key_b64)
            pub = Ed25519PublicKey.from_public_bytes(pub_bytes)
            sig_bytes = base64.b64decode(signature_b64)
            pub.verify(sig_bytes, canonical)
            sig_valid = True
        except (InvalidSignature, ValueError):
            sig_valid = False

        overall_valid = bool(sig_valid and hash_matches)
        reason = (
            "Canonical payload hash and Ed25519 signature verified."
            if overall_valid
            else (
                "Payload SHA-256 mismatch — certificate data has been modified."
                if not hash_matches
                else "Ed25519 signature verification failed — payload or signature was tampered."
            )
        )
        return {
            "valid": overall_valid,
            "hash_matches": hash_matches,
            "signature_valid": sig_valid,
            "key_status": rec.status,
            "public_key_b64": rec.public_key_b64,
            "computed_sha256": computed_sha256,
            "reason": reason,
            "security_meaning": SECURITY_MEANING_STATEMENT,
        }


_key_manager: Optional[SigningKeyManager] = None


def get_key_manager() -> SigningKeyManager:
    global _key_manager
    if _key_manager is None:
        _key_manager = SigningKeyManager()
    return _key_manager
