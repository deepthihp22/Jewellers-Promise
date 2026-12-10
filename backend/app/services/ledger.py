"""Persistent SHA-256 hash-chained & Ed25519-signed Digital Ledger Service (Module D)."""

from datetime import datetime, timedelta, timezone
import json
import secrets
from typing import Any, Callable, Dict, List, Optional, Tuple
from uuid import uuid4

from app.core.config import get_settings
from app.core.crypto import (
    SECURITY_MEANING_STATEMENT,
    canonical_json_bytes,
    get_key_manager,
    sha256_hex,
)
from app.db import get_repository
from app.db.base import BaseRepository

LEDGER_DISCLAIMER = (
    "Hash chaining and Ed25519 signatures detect unauthorized modifications; "
    "this is a tamper-evident audit ledger, not a distributed blockchain."
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _chain_record_payload(
    *,
    store_id: str,
    sequence_no: int,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload_sha256: str,
    previous_hash: str,
    created_at: str,
) -> Dict[str, Any]:
    return {
        "store_id": store_id,
        "sequence_no": sequence_no,
        "event_type": event_type,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "payload_sha256": payload_sha256,
        "previous_hash": previous_hash,
        "created_at": created_at,
    }


class LedgerService:
    """Server-side tamper-evident SHA-256 + Ed25519 ledger and certificate service."""

    def __init__(self, repo: Optional[BaseRepository] = None):
        self._repo_override = repo

    def _repo(self) -> BaseRepository:
        return self._repo_override or get_repository()

    def _sync_keys(self, repo: BaseRepository) -> None:
        for krec in get_key_manager().list_public_keys():
            repo.upsert_signing_key_metadata(krec)

    @staticmethod
    def build_ledger_bundle(
        *,
        store_id: str,
        event_type: str,
        entity_type: str,
        entity_id: str,
        actor_id: Optional[str],
        actor_role: Optional[str],
        description: str,
        payload: Dict[str, Any],
    ) -> Tuple[List[Dict[str, Any]], Callable[[int, str], Dict[str, Any]]]:
        """Prepare signing key metadata + atomic ledger entry builder for single-transaction commits."""
        key_mgr = get_key_manager()
        signing_keys = key_mgr.list_public_keys()
        canonical_bytes = canonical_json_bytes(payload)
        canonical_str = canonical_bytes.decode("utf-8")
        payload_sha = sha256_hex(canonical_bytes)
        now = _now_iso()

        def _build(seq_no: int, prev_hash: str) -> Dict[str, Any]:
            chain_obj = _chain_record_payload(
                store_id=store_id,
                sequence_no=seq_no,
                event_type=event_type,
                entity_type=entity_type,
                entity_id=entity_id,
                payload_sha256=payload_sha,
                previous_hash=prev_hash,
                created_at=now,
            )
            signed = key_mgr.sign_canonical_payload(chain_obj)
            return {
                "id": str(uuid4()),
                "store_id": store_id,
                "sequence_no": seq_no,
                "event_type": event_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "actor_id": actor_id,
                "actor_role": actor_role,
                "description": description,
                "canonical_payload": canonical_str,
                "payload_sha256": payload_sha,
                "previous_hash": prev_hash,
                "record_hash": signed["payload_sha256"],
                "signature_b64": signed["signature_b64"],
                "signing_key_id": signed["signing_key_id"],
                "created_at": now,
            }

        return signing_keys, _build

    @staticmethod
    def prepare_exchange_certificate_and_qr(
        *,
        store_id: str,
        transaction_id: str,
        transaction_code: str,
        net_settlement_inr: str,
        summary: Dict[str, Any],
        actor_id: Optional[str],
    ) -> Dict[str, Any]:
        """Prepare signed Ed25519 certificate, hashed QR session, and ledger bundle without DB writes."""
        settings = get_settings()
        key_mgr = get_key_manager()
        signing_keys = key_mgr.list_public_keys()

        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        cert_code = f"CERT-{now[2:4]}{now[5:7]}-{str(uuid4())[:6].upper()}"

        cert_payload: Dict[str, Any] = {
            "certificate_code": cert_code,
            "store_id": store_id,
            "transaction_id": transaction_id,
            "transaction_code": transaction_code,
            "net_settlement_inr": net_settlement_inr,
            "summary": summary,
            "issued_at": now,
        }
        signed = key_mgr.sign_canonical_payload(cert_payload)
        cert_id = str(uuid4())
        certificate_row = {
            "id": cert_id,
            "certificate_code": cert_code,
            "store_id": store_id,
            "transaction_id": transaction_id,
            "version": 1,
            "canonical_payload": canonical_json_bytes(cert_payload).decode("utf-8"),
            "payload_sha256": signed["payload_sha256"],
            "signature_b64": signed["signature_b64"],
            "signing_key_id": signed["signing_key_id"],
            "issued_at": now,
        }

        raw_token = secrets.token_urlsafe(32)
        token_hash = sha256_hex(raw_token.encode("utf-8"))
        expires_at = (now_dt + timedelta(minutes=settings.qr_session_ttl_minutes)).isoformat()
        session_id = str(uuid4())
        session_row = {
            "id": session_id,
            "store_id": store_id,
            "transaction_id": transaction_id,
            "token_hash": token_hash,
            "status": "ACTIVE",
            "expires_at": expires_at,
            "revoked_at": None,
            "last_accessed_at": None,
            "created_by": actor_id,
            "created_at": now,
        }

        _, ledger_builder = LedgerService.build_ledger_bundle(
            store_id=store_id,
            event_type="EXCHANGE_CERTIFICATE_ISSUED",
            entity_type="transaction",
            entity_id=transaction_id,
            actor_id=actor_id,
            actor_role="system",
            description=f"Issued Ed25519 certificate {cert_code} for {transaction_code}",
            payload={
                "certificate_code": cert_code,
                "payload_sha256": signed["payload_sha256"],
                "signing_key_id": signed["signing_key_id"],
            },
        )

        return {
            "signing_keys": signing_keys,
            "certificate_row": certificate_row,
            "session_row": session_row,
            "ledger_builder": ledger_builder,
            "certificate": {
                "id": cert_id,
                "certificate_code": cert_code,
                "payload_sha256": signed["payload_sha256"],
                "signature_b64": signed["signature_b64"],
                "signing_key_id": signed["signing_key_id"],
                "issued_at": now,
            },
            "qr_verification": {
                "session_id": session_id,
                "verification_token": raw_token,
                "verification_url": f"http://localhost:3000/verify/{raw_token}",
                "expires_at": expires_at,
            },
        }

    def append_event(
        self,
        store_id: str,
        event_type: str,
        entity_type: str,
        entity_id: str,
        actor_id: Optional[str],
        actor_role: Optional[str],
        description: str,
        payload: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        repo = self._repo()
        key_mgr = get_key_manager()
        self._sync_keys(repo)

        canonical_bytes = canonical_json_bytes(payload)
        canonical_str = canonical_bytes.decode("utf-8")
        payload_sha = sha256_hex(canonical_bytes)
        now = _now_iso()

        def _build(seq_no: int, prev_hash: str) -> Dict[str, Any]:
            chain_obj = _chain_record_payload(
                store_id=store_id,
                sequence_no=seq_no,
                event_type=event_type,
                entity_type=entity_type,
                entity_id=entity_id,
                payload_sha256=payload_sha,
                previous_hash=prev_hash,
                created_at=now,
            )
            signed = key_mgr.sign_canonical_payload(chain_obj)
            return {
                "id": str(uuid4()),
                "store_id": store_id,
                "sequence_no": seq_no,
                "event_type": event_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "actor_id": actor_id,
                "actor_role": actor_role,
                "description": description,
                "canonical_payload": canonical_str,
                "payload_sha256": payload_sha,
                "previous_hash": prev_hash,
                "record_hash": signed["payload_sha256"],
                "signature_b64": signed["signature_b64"],
                "signing_key_id": signed["signing_key_id"],
                "created_at": now,
            }

        return repo.append_ledger_entry_atomic(store_id, _build)

    def verify_chain(self, store_id: str) -> Dict[str, Any]:
        repo = self._repo()
        key_mgr = get_key_manager()
        total = repo.count_ledger_entries(store_id)
        entries = repo.list_ledger_entries(store_id, limit=max(total, 1), offset=0)
        checkpoints = repo.list_ledger_checkpoints(store_id)
        latest_cp = checkpoints[0] if checkpoints else None

        if not entries:
            return {
                "valid": True,
                "total_records": 0,
                "broken_sequence": None,
                "reason": "No ledger records present yet.",
                "latest_checkpoint": latest_cp,
                "disclaimer": LEDGER_DISCLAIMER,
                "security_meaning": SECURITY_MEANING_STATEMENT,
            }

        expected_prev = "0" * 64
        for idx, entry in enumerate(entries, start=1):
            seq = int(entry["sequence_no"])
            if seq != idx:
                return {
                    "valid": False,
                    "total_records": len(entries),
                    "broken_sequence": seq,
                    "reason": f"Sequence gap detected: expected {idx}, found {seq}.",
                    "latest_checkpoint": latest_cp,
                    "disclaimer": LEDGER_DISCLAIMER,
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                }
            if entry["previous_hash"] != expected_prev:
                return {
                    "valid": False,
                    "total_records": len(entries),
                    "broken_sequence": seq,
                    "reason": f"Hash chain broken at sequence {seq}: previous_hash mismatch.",
                    "latest_checkpoint": latest_cp,
                    "disclaimer": LEDGER_DISCLAIMER,
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                }
            computed_payload_sha = sha256_hex(entry["canonical_payload"].encode("utf-8"))
            if computed_payload_sha != entry["payload_sha256"]:
                return {
                    "valid": False,
                    "total_records": len(entries),
                    "broken_sequence": seq,
                    "reason": f"Payload SHA-256 mismatch at sequence {seq}.",
                    "latest_checkpoint": latest_cp,
                    "disclaimer": LEDGER_DISCLAIMER,
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                }

            chain_obj = _chain_record_payload(
                store_id=entry["store_id"],
                sequence_no=seq,
                event_type=entry["event_type"],
                entity_type=entry["entity_type"],
                entity_id=entry["entity_id"],
                payload_sha256=entry["payload_sha256"],
                previous_hash=entry["previous_hash"],
                created_at=entry["created_at"],
            )
            check = key_mgr.verify_payload(
                chain_obj,
                entry["signature_b64"],
                entry["signing_key_id"],
                expected_sha256=entry["record_hash"],
            )
            if not check["valid"]:
                return {
                    "valid": False,
                    "total_records": len(entries),
                    "broken_sequence": seq,
                    "reason": f"Signature/hash failure at sequence {seq}: {check['reason']}",
                    "latest_checkpoint": latest_cp,
                    "disclaimer": LEDGER_DISCLAIMER,
                    "security_meaning": SECURITY_MEANING_STATEMENT,
                }
            expected_prev = entry["record_hash"]

        return {
            "valid": True,
            "total_records": len(entries),
            "broken_sequence": None,
            "reason": "All records verified.",
            "latest_checkpoint": latest_cp,
            "disclaimer": LEDGER_DISCLAIMER,
            "security_meaning": SECURITY_MEANING_STATEMENT,
        }

    def create_checkpoint(self, store_id: str) -> Dict[str, Any]:
        repo = self._repo()
        verification = self.verify_chain(store_id)
        if not verification["valid"]:
            raise ValueError(
                f"Cannot create checkpoint on invalid ledger chain (broken at sequence {verification['broken_sequence']})."
            )
        total = repo.count_ledger_entries(store_id)
        entries = repo.list_ledger_entries(store_id, limit=1, offset=max(total - 1, 0))
        if not entries:
            raise ValueError("Cannot create checkpoint on an empty ledger.")
        head = entries[-1]
        now = _now_iso()
        cp_payload = {
            "store_id": store_id,
            "sequence_no": head["sequence_no"],
            "record_hash": head["record_hash"],
            "checkpoint_at": now,
        }
        signed = get_key_manager().sign_canonical_payload(cp_payload)
        checkpoint = {
            "id": str(uuid4()),
            "store_id": store_id,
            "sequence_no": head["sequence_no"],
            "record_hash": head["record_hash"],
            "signature_b64": signed["signature_b64"],
            "signing_key_id": signed["signing_key_id"],
            "created_at": now,
        }
        return repo.create_ledger_checkpoint(checkpoint)

    def issue_exchange_certificate_and_qr(
        self,
        store_id: str,
        transaction_id: str,
        canonical_payload: Dict[str, Any],
        actor_id: Optional[str],
    ) -> Dict[str, Any]:
        repo = self._repo()
        settings = get_settings()
        key_mgr = get_key_manager()
        self._sync_keys(repo)

        tx = repo.get_exchange_transaction(store_id, transaction_id)
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        cert_code = f"CERT-{now[2:4]}{now[5:7]}-{str(uuid4())[:6].upper()}"

        summary: Dict[str, Any] = {}
        if tx and tx.get("breakdowns"):
            old_bd = next(
                (b for b in tx["breakdowns"] if b.get("breakdown_kind") == "OLD_GOLD_VALUATION"),
                tx["breakdowns"][0],
            )
            summary = {
                "gross_weight_g": old_bd.get("gross_weight_g"),
                "net_gold_weight_g": old_bd.get("net_gold_weight_g"),
                "tested_purity_fraction": old_bd.get("tested_purity_fraction"),
                "fine_gold_content_g": old_bd.get("fine_gold_content_g"),
                "deductions_total_inr": old_bd.get("deductions_total_inr"),
                "net_settlement_inr": tx.get("net_settlement_inr"),
            }

        # Non-PII canonical certificate payload
        cert_payload: Dict[str, Any] = {
            "certificate_code": cert_code,
            "store_id": store_id,
            "transaction_id": transaction_id,
            "transaction_code": (tx or {}).get("transaction_code") or canonical_payload.get("transaction_code"),
            "net_settlement_inr": (tx or {}).get("net_settlement_inr") or canonical_payload.get("net_settlement_inr"),
            "summary": summary,
            "issued_at": now,
        }
        signed = key_mgr.sign_canonical_payload(cert_payload)
        cert_id = str(uuid4())
        certificate_row = {
            "id": cert_id,
            "certificate_code": cert_code,
            "store_id": store_id,
            "transaction_id": transaction_id,
            "version": 1,
            "canonical_payload": canonical_json_bytes(cert_payload).decode("utf-8"),
            "payload_sha256": signed["payload_sha256"],
            "signature_b64": signed["signature_b64"],
            "signing_key_id": signed["signing_key_id"],
            "issued_at": now,
        }

        raw_token = secrets.token_urlsafe(32)
        token_hash = sha256_hex(raw_token.encode("utf-8"))
        expires_at = (now_dt + timedelta(minutes=settings.qr_session_ttl_minutes)).isoformat()
        session_id = str(uuid4())
        session_row = {
            "id": session_id,
            "store_id": store_id,
            "transaction_id": transaction_id,
            "token_hash": token_hash,
            "status": "ACTIVE",
            "expires_at": expires_at,
            "revoked_at": None,
            "last_accessed_at": None,
            "created_by": actor_id,
            "created_at": now,
        }
        repo.save_certificate_and_session(certificate_row, session_row)

        ledger_entry = self.append_event(
            store_id=store_id,
            event_type="EXCHANGE_CERTIFICATE_ISSUED",
            entity_type="transaction",
            entity_id=transaction_id,
            actor_id=actor_id,
            actor_role="system",
            description=f"Issued Ed25519 certificate {cert_code} for {cert_payload.get('transaction_code')}",
            payload={
                "certificate_code": cert_code,
                "payload_sha256": signed["payload_sha256"],
                "signing_key_id": signed["signing_key_id"],
            },
        )

        return {
            "certificate": {
                "id": cert_id,
                "certificate_code": cert_code,
                "payload_sha256": signed["payload_sha256"],
                "signature_b64": signed["signature_b64"],
                "signing_key_id": signed["signing_key_id"],
                "issued_at": now,
            },
            "qr_verification": {
                "session_id": session_id,
                "verification_token": raw_token,
                "verification_url": f"http://localhost:3000/verify/{raw_token}",
                "expires_at": expires_at,
            },
            "ledger_entry": ledger_entry,
        }
