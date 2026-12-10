"""Phase 6.1 tests: PostgresConnectionPool lifecycle & gated live PostgreSQL integration suite."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
from uuid import uuid4

import pytest

from app.db.supabase import PostgresConnectionPool, SupabaseRepository

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "supabase_migrations"


class _FakeConn:
    def __init__(self):
        self.closed = False
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def test_migrations_001_to_006_exist_in_order():
    expected = [
        "001_initial_schema.sql",
        "002_karigar_and_ledger.sql",
        "003_extended_entities.sql",
        "004_karigar_phase2_hardening.sql",
        "005_customers_orders_billing_payments.sql",
        "006_postgres_parity_columns.sql",
    ]
    for name in expected:
        p = MIGRATIONS_DIR / name
        assert p.exists(), f"Missing migration {name}"
        assert p.stat().st_size > 100


def test_postgres_connection_pool_reuse_rollback_timeout_and_close():
    created: list[_FakeConn] = []

    def _factory():
        c = _FakeConn()
        created.append(c)
        return c

    pool = PostgresConnectionPool(_factory, max_size=2, timeout_seconds=0.05)

    # Acquire & release reuses the same connection and calls rollback()
    c1 = pool.acquire()
    pool.release(c1)
    assert c1.rollbacks == 1
    c2 = pool.acquire()
    assert c2 is c1
    assert len(created) == 1

    # Acquire second connection -> pool at max_size=2 -> 3rd acquire times out
    c3 = pool.acquire()
    assert len(created) == 2
    with pytest.raises(TimeoutError):
        pool.acquire()

    # Broken connection is closed and discarded, freeing slot
    pool.release(c3, broken=True)
    assert c3.closed is True
    c4 = pool.acquire()
    assert c4 is not c3
    pool.release(c4)
    pool.release(c2)

    # Close drains all idle connections and rejects new acquisitions
    pool.close()
    assert c2.closed is True
    assert c4.closed is True
    with pytest.raises(RuntimeError, match="closed"):
        pool.acquire()


def test_postgres_connection_pool_concurrent_stress_and_shutdown_while_checked_out():
    created: list[_FakeConn] = []

    def _factory():
        c = _FakeConn()
        created.append(c)
        return c

    pool = PostgresConnectionPool(_factory, max_size=3, timeout_seconds=2.0)

    def _worker(_idx: int):
        conn = pool.acquire()
        try:
            assert not conn.closed
        finally:
            pool.release(conn)

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(_worker, range(24)))

    assert len(created) <= 3

    # Shutdown while a connection is checked out -> release() closes it cleanly
    checked_out = pool.acquire()
    pool.close()
    assert checked_out.closed is False
    pool.release(checked_out)
    assert checked_out.closed is True


@pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"),
    reason="TEST_POSTGRES_URL not set; no live PostgreSQL/Docker server available in this environment.",
)
def test_live_postgres_migrations_and_repository_roundtrip():
    """Full live PostgreSQL verification (runs when TEST_POSTGRES_URL is provided)."""
    dsn = os.environ["TEST_POSTGRES_URL"]
    repo = SupabaseRepository(dsn=dsn, max_pool_size=4, pool_timeout=5.0)
    try:
        assert repo.ping() is True
        store_id = str(uuid4())
        cust_id = str(uuid4())
        with repo._connect() as conn:
            with conn.transaction():
                for fname in sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql")):
                    conn.execute((MIGRATIONS_DIR / fname).read_text(encoding="utf-8"))
                conn.execute(
                    """INSERT INTO stores (id, name, legal_name, city, state, is_demo)
                       VALUES (%s, 'PG Test Store', 'PG Test Legal', 'Bengaluru', 'Karnataka', FALSE)""",
                    (store_id,),
                )

        cust = repo.create_customer(
            {
                "id": cust_id,
                "store_id": store_id,
                "display_name": "PG Customer",
                "phone_masked": "******9999",
                "preferred_language": "en",
                "created_at": "2026-12-10T00:00:00+00:00",
                "updated_at": "2026-12-10T00:00:00+00:00",
            }
        )
        assert cust["display_name"] == "PG Customer"

        # Concurrent ledger appends using pg_advisory_xact_lock
        def _append(i: int):
            return repo.append_ledger_entry_atomic(
                store_id,
                lambda seq, prev: {
                    "id": str(uuid4()),
                    "store_id": store_id,
                    "sequence_no": seq,
                    "event_type": "PG_CONC",
                    "entity_type": "test",
                    "entity_id": str(i),
                    "actor_id": None,
                    "actor_role": "owner",
                    "description": f"PG concurrent {i}",
                    "canonical_payload": "{}",
                    "payload_sha256": "a" * 64,
                    "previous_hash": prev,
                    "record_hash": f"{seq:064x}",
                    "signature_b64": "sig",
                    "signing_key_id": "jp-ed25519-v1",
                    "created_at": "2026-12-10T00:00:00+00:00",
                },
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            entries = list(pool.map(_append, range(4)))
        assert sorted(e["sequence_no"] for e in entries) == [1, 2, 3, 4]
    finally:
        repo.close()
