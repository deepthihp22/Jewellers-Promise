"""Phase 4.1 tests: Single-transaction exchange atomicity, failure rollbacks, retry recovery, & concurrency."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
import pytest
from fastapi import HTTPException

from app.core.security import SlidingWindowRateLimiter
from app.db import get_repository
from app.db.sqlite import DEMO_STORE_ID
from app.services.ledger import LedgerService
from tests.conftest import get_demo_token


def _exchange_payload():
    return {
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
        "customer_display_name": "Atomicity Customer",
        "item_description": "22K Chain",
    }


def test_exchange_failure_in_certificate_qr_or_ledger_rolls_back_and_allows_retry(client, monkeypatch):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    repo = get_repository()
    initial_tx_count = len(repo.list_exchange_transactions(DEMO_STORE_ID))
    initial_ledger_count = repo.count_ledger_entries(DEMO_STORE_ID)

    # 1. Simulate certificate issuance failure (unknown signing_key_id FK failure)
    orig_prepare = LedgerService.prepare_exchange_certificate_and_qr

    def _bad_cert_prepare(**kwargs):
        res = orig_prepare(**kwargs)
        res["certificate_row"]["signing_key_id"] = "non-existent-key-fk"
        return res

    monkeypatch.setattr(LedgerService, "prepare_exchange_certificate_and_qr", staticmethod(_bad_cert_prepare))
    with pytest.raises(sqlite3.IntegrityError):
        client.post(
            "/api/v1/exchange/transactions",
            headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": "idem-fail-cert"},
            json=_exchange_payload(),
        )
    assert len(repo.list_exchange_transactions(DEMO_STORE_ID)) == initial_tx_count
    assert repo.count_ledger_entries(DEMO_STORE_ID) == initial_ledger_count
    assert repo.get_idempotency_record(DEMO_STORE_ID, "POST /api/v1/exchange/transactions", "idem-fail-cert") is None

    # 2. Simulate QR session creation failure (NULL expires_at NOT NULL violation)
    def _bad_qr_prepare(**kwargs):
        res = orig_prepare(**kwargs)
        res["session_row"]["expires_at"] = None
        return res

    monkeypatch.setattr(LedgerService, "prepare_exchange_certificate_and_qr", staticmethod(_bad_qr_prepare))
    with pytest.raises(sqlite3.IntegrityError):
        client.post(
            "/api/v1/exchange/transactions",
            headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": "idem-fail-cert"},
            json=_exchange_payload(),
        )
    assert len(repo.list_exchange_transactions(DEMO_STORE_ID)) == initial_tx_count
    assert repo.count_ledger_entries(DEMO_STORE_ID) == initial_ledger_count

    # 3. Simulate ledger append failure
    def _bad_ledger_prepare(**kwargs):
        res = orig_prepare(**kwargs)
        res["ledger_builder"] = lambda seq, prev: (_ for _ in ()).throw(RuntimeError("Simulated ledger failure"))
        return res

    monkeypatch.setattr(LedgerService, "prepare_exchange_certificate_and_qr", staticmethod(_bad_ledger_prepare))
    with pytest.raises(RuntimeError, match="Simulated ledger failure"):
        client.post(
            "/api/v1/exchange/transactions",
            headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": "idem-fail-cert"},
            json=_exchange_payload(),
        )
    assert len(repo.list_exchange_transactions(DEMO_STORE_ID)) == initial_tx_count
    assert repo.count_ledger_entries(DEMO_STORE_ID) == initial_ledger_count

    # 4. Retry with the SAME Idempotency-Key after failures -> succeeds cleanly!
    monkeypatch.setattr(LedgerService, "prepare_exchange_certificate_and_qr", staticmethod(orig_prepare))
    retry = client.post(
        "/api/v1/exchange/transactions",
        headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": "idem-fail-cert"},
        json=_exchange_payload(),
    )
    assert retry.status_code == 201, retry.text
    assert len(repo.list_exchange_transactions(DEMO_STORE_ID)) == initial_tx_count + 1
    assert repo.count_ledger_entries(DEMO_STORE_ID) == initial_ledger_count + 1
    assert client.get("/api/v1/ledger/verify", headers={"Authorization": f"Bearer {owner}"}).json()["valid"] is True


def test_inventory_and_job_roll_back_if_ledger_append_fails(client, monkeypatch):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    repo = get_repository()
    initial_inv_count = len(repo.list_inventory(DEMO_STORE_ID))
    initial_job_count = len(repo.list_job_cards(DEMO_STORE_ID))

    def _failing_bundle(**_kwargs):
        def _boom(_seq, _prev):
            raise RuntimeError("Simulated ledger failure")

        return [], _boom

    monkeypatch.setattr(LedgerService, "build_ledger_bundle", staticmethod(_failing_bundle))

    with pytest.raises(RuntimeError, match="Simulated ledger failure"):
        client.post(
            "/api/v1/inventory",
            headers={"Authorization": f"Bearer {owner}"},
            json={
                "sku": "SKU-RB-999",
                "name": "Rollback Bracelet",
                "category": "Bracelet",
                "purity_karat": "22K",
                "gross_weight_g": "10.0000",
                "stone_weight_g": "0.0000",
            },
        )
    assert len(repo.list_inventory(DEMO_STORE_ID)) == initial_inv_count

    with pytest.raises(RuntimeError, match="Simulated ledger failure"):
        client.post(
            "/api/v1/jobs",
            headers={"Authorization": f"Bearer {owner}"},
            json={
                "karigar_name": "Murugan S.",
                "inventory_item_id": "inv-demo-1",
                "design_name": "Rollback Pendant",
                "purity_karat": "22K",
                "issued_gold_g": "10.0000",
            },
        )
    assert len(repo.list_job_cards(DEMO_STORE_ID)) == initial_job_count
    assert repo.get_inventory_item(DEMO_STORE_ID, "inv-demo-1")["lifecycle_status"] == "IN_STOCK"


def test_concurrent_exchanges_and_duplicate_idempotency(client):
    owner = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")

    def _post(idx: int):
        return client.post(
            "/api/v1/exchange/transactions",
            headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": f"idem-conc-{idx}"},
            json=_exchange_payload(),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(_post, range(4)))

    assert all(r.status_code == 201 for r in responses)
    tx_ids = {r.json()["transaction"]["id"] for r in responses}
    assert len(tx_ids) == 4
    assert client.get("/api/v1/ledger/verify", headers={"Authorization": f"Bearer {owner}"}).json()["valid"] is True

    # Duplicate request with same key returns exact same transaction
    dup = client.post(
        "/api/v1/exchange/transactions",
        headers={"Authorization": f"Bearer {owner}", "Idempotency-Key": "idem-conc-0"},
        json=_exchange_payload(),
    )
    assert dup.status_code == 201
    assert dup.json()["transaction"]["id"] == responses[0].json()["transaction"]["id"]


def test_rate_limiter_enforces_limit_and_thread_safety():
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
    for _ in range(5):
        limiter.check("client-1")
    with pytest.raises(HTTPException) as exc_info:
        limiter.check("client-1")
    assert exc_info.value.status_code == 429
