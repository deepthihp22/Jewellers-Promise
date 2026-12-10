"""Phase 3 tests: SHA-256 hash-chained ledger, Ed25519 certificates, QR verification, expiry & revocation."""

from datetime import datetime, timedelta, timezone
import sqlite3
import pytest

from tests.conftest import get_demo_token


def _create_exchange_with_qr(client, token: str, idem_key: str = "idem-p3-001"):
    resp = client.post(
        "/api/v1/exchange/transactions",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
        json={
            "gross_weight": "10.0000",
            "weight_unit": "g",
            "stone_weight": "0.4000",
            "other_non_gold_weight": "0.0000",
            "tested_purity_value": "0.916",
            "tested_purity_format": "FRACTION",
            "hallmark_claimed_karat": "22K",
            "applicable_rate_per_gram": "7850.00",
            "rate_status": "DEMO",
            "deductions": [
                {
                    "label": "Melting loss",
                    "deduction_type": "MELTING",
                    "percentage_of_gold_value": "2.00",
                    "disclosed_to_customer": True,
                    "reason": "Standard crucible melting allowance",
                }
            ],
            "customer_display_name": "Anita R.",
            "item_description": "22K Rope Chain",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_exchange_certificate_qr_verify_and_ledger_chain(client):
    token = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    data = _create_exchange_with_qr(client, token)

    cert = data["certificate"]
    qr = data["qr_verification"]
    assert cert["certificate_code"].startswith("CERT-")
    assert len(cert["payload_sha256"]) == 64
    assert qr["verification_token"]

    # Public QR verification returns VALID and NO customer PII
    pub = client.get(f"/api/v1/verify/{qr['verification_token']}")
    assert pub.status_code == 200, pub.text
    v = pub.json()
    assert v["status"] == "VALID"
    assert v["certificate_code"] == cert["certificate_code"]
    assert v["cryptographic_proof"]["hash_matches"] is True
    assert v["cryptographic_proof"]["signature_valid"] is True
    assert "customer_display_name" not in v
    assert "phone" not in str(v).lower()

    # Ledger verify passes and checkpoint creation succeeds
    verify_resp = client.get("/api/v1/ledger/verify", headers={"Authorization": f"Bearer {token}"})
    assert verify_resp.status_code == 200
    assert verify_resp.json()["valid"] is True
    assert verify_resp.json()["total_records"] >= 1

    cp = client.post("/api/v1/ledger/checkpoints", headers={"Authorization": f"Bearer {token}"})
    assert cp.status_code == 201, cp.text
    assert cp.json()["sequence_no"] >= 1


def test_karigar_workflow_emits_ledger_events_and_append_only_enforced(client, db_path):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    karigar = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")

    job = client.post(
        "/api/v1/jobs",
        headers={"Authorization": f"Bearer {owner}"},
        json={
            "karigar_name": "Murugan S.",
            "karigar_user_id": "22222222-2222-4222-8222-222222222222",
            "design_name": "Bangle 22K",
            "purity_karat": "22K",
            "issued_gold_g": "15.0000",
        },
    ).json()
    client.post(
        f"/api/v1/jobs/{job['id']}/confirmations",
        headers={"Authorization": f"Bearer {owner}"},
        json={"pin": "1234"},
    )
    client.post(
        f"/api/v1/jobs/{job['id']}/confirmations",
        headers={"Authorization": f"Bearer {karigar}"},
        json={"pin": "5678"},
    )

    records = client.get("/api/v1/ledger/records", headers={"Authorization": f"Bearer {owner}"}).json()
    assert records["total"] >= 3
    assert client.get("/api/v1/ledger/verify", headers={"Authorization": f"Bearer {owner}"}).json()["valid"] is True

    # Append-only triggers on ledger_entries reject UPDATE and DELETE
    conn = sqlite3.connect(str(db_path))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE ledger_entries SET description = 'tampered' WHERE sequence_no = 1")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM ledger_entries WHERE sequence_no = 1")
    finally:
        conn.close()


def test_tampered_certificate_expired_and_revoked_tokens_and_cross_store_revoke(client, db_path):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    other_owner = get_demo_token(
        client,
        role="owner",
        store_id="99999999-9999-4999-8999-999999999999",
        email="other@store.demo",
    )
    data = _create_exchange_with_qr(client, owner, idem_key="idem-p3-002")
    raw_token = data["qr_verification"]["verification_token"]
    session_id = data["qr_verification"]["session_id"]

    # Cross-store revocation rejected (404)
    cross_rev = client.post(
        f"/api/v1/verify/{session_id}/revoke",
        headers={"Authorization": f"Bearer {other_owner}"},
    )
    assert cross_rev.status_code == 404

    # Tamper certificate payload in DB -> MODIFIED
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "UPDATE certificates SET canonical_payload = ? WHERE certificate_code = ?",
            ('{"tampered": true}', data["certificate"]["certificate_code"]),
        )
        conn.commit()
    finally:
        conn.close()

    tampered = client.get(f"/api/v1/verify/{raw_token}").json()
    assert tampered["status"] == "MODIFIED"
    assert tampered["cryptographic_proof"]["hash_matches"] is False

    # Expired token -> EXPIRED
    data2 = _create_exchange_with_qr(client, owner, idem_key="idem-p3-003")
    raw_token2 = data2["qr_verification"]["verification_token"]
    sess2 = data2["qr_verification"]["session_id"]
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("UPDATE transaction_sessions SET expires_at = ? WHERE id = ?", (past, sess2))
        conn.commit()
    finally:
        conn.close()
    assert client.get(f"/api/v1/verify/{raw_token2}").json()["status"] == "EXPIRED"

    # Revoke token -> REVOKED
    data3 = _create_exchange_with_qr(client, owner, idem_key="idem-p3-004")
    raw_token3 = data3["qr_verification"]["verification_token"]
    sess3 = data3["qr_verification"]["session_id"]
    rev = client.post(
        f"/api/v1/verify/{sess3}/revoke",
        headers={"Authorization": f"Bearer {owner}"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "REVOKED"
    assert client.get(f"/api/v1/verify/{raw_token3}").json()["status"] == "REVOKED"
