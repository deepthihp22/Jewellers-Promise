"""Ledger & Certificate service protocol + Phase 1 stub (no fake signatures or tokens)."""

from typing import Any, Dict, Optional, Protocol


LEDGER_STUB_REASON = "Ledger hash-chain, Ed25519 certificate signing, and QR verification tokens are scheduled for Phase 3."


class LedgerServiceProtocol(Protocol):
    """Interface implemented by the Phase 3 ledger & verification services."""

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
        ...

    def issue_exchange_certificate_and_qr(
        self,
        store_id: str,
        transaction_id: str,
        canonical_payload: Dict[str, Any],
        actor_id: Optional[str],
    ) -> Dict[str, Any]:
        ...


class Phase1LedgerStub:
    """Phase 1 stub returning null for ledger/certificate/QR fields with explicit reason."""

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
        return None

    def issue_exchange_certificate_and_qr(
        self,
        store_id: str,
        transaction_id: str,
        canonical_payload: Dict[str, Any],
        actor_id: Optional[str],
    ) -> Dict[str, Any]:
        return {
            "certificate": None,
            "qr_verification": None,
            "ledger_entry": None,
            "stub_reason": LEDGER_STUB_REASON,
        }


_ledger_service: LedgerServiceProtocol = Phase1LedgerStub()


def get_ledger_service() -> LedgerServiceProtocol:
    return _ledger_service


def set_ledger_service(service: LedgerServiceProtocol) -> None:
    global _ledger_service
    _ledger_service = service
