"""Phase 2 tests: Fine-gold reconciliation engine, atomic job cards, dual-party PIN, & append-only triggers."""

from decimal import Decimal
import sqlite3
import pytest

from app.db import get_repository
from app.db.sqlite import DEMO_KARIGAR_ID, DEMO_STORE_ID
from app.engines.fine_gold_reconciliation import (
    FineGoldReconciliationInput,
    reconcile_fine_gold,
)
from tests.conftest import get_demo_token


# ============================================================================
# 1. Pure Fine-Gold Reconciliation Engine Tests
# ============================================================================


def test_reconcile_exact_and_decimal_precision():
    """22K (0.9160) exact balance with Decimal precision (no float drift)."""
    res = reconcile_fine_gold(
        FineGoldReconciliationInput(
            issued_gross_weight_g=Decimal("20.0000"),
            issued_purity=Decimal("0.9160"),
            returned_gross_weight_g=Decimal("18.0000"),
            returned_purity=Decimal("0.9160"),
            recovered_scrap_weight_g=Decimal("1.5000"),
            recovered_scrap_purity=Decimal("0.9160"),
            documented_process_loss_g=Decimal("0.5000"),
            allowed_wastage_g=Decimal("0.5000"),
            gold_rate_per_gram_inr=Decimal("8650.00"),
            tolerance_g=Decimal("0.0500"),
        )
    )
    assert res.issued_fine_gold_g == Decimal("18.3200")
    assert res.returned_fine_gold_g == Decimal("16.4880")
    assert res.recovered_scrap_fine_gold_g == Decimal("1.3740")
    assert res.valid_documented_fine_gold_loss_g == Decimal("0.4580")
    assert res.accounted_fine_gold_g == Decimal("18.3200")
    assert res.unexplained_variance_g == Decimal("0.0000")
    assert res.abs_unexplained_variance_mg == 0
    assert res.inr_impact == Decimal("0.00")
    assert res.reconciliation_status == "RECONCILED_EXACT"
    assert res.investigation_flag is False
    assert res.investigation_finding is None


def test_reconcile_within_tolerance_variance():
    res = reconcile_fine_gold(
        FineGoldReconciliationInput(
            issued_gross_weight_g=Decimal("10.0000"),
            issued_purity=Decimal("0.9160"),  # 9.1600g fine
            returned_gross_weight_g=Decimal("9.9600"),
            returned_purity=Decimal("0.9160"),  # 9.1234g fine
            allowed_wastage_g=Decimal("0.0000"),
            gold_rate_per_gram_inr=Decimal("8000.00"),
            tolerance_g=Decimal("0.0500"),
        )
    )
    assert res.unexplained_variance_g == Decimal("0.0366")
    assert res.abs_unexplained_variance_mg == 37
    assert res.reconciliation_status == "RECONCILED_WITHIN_TOLERANCE"
    assert res.investigation_flag is False


def test_reconcile_within_wastage_allowance():
    res = reconcile_fine_gold(
        FineGoldReconciliationInput(
            issued_gross_weight_g=Decimal("20.0000"),
            issued_purity=Decimal("0.9160"),  # 18.3200g fine
            returned_gross_weight_g=Decimal("19.5500"),
            returned_purity=Decimal("0.9160"),  # 17.9078g fine
            allowed_wastage_g=Decimal("0.5000"),  # 0.4580g fine
            gold_rate_per_gram_inr=Decimal("8500.00"),
            tolerance_g=Decimal("0.0500"),
        )
    )
    assert res.unexplained_variance_g == Decimal("0.4122")
    assert res.allowed_wastage_fine_gold_g == Decimal("0.4580")
    assert res.excess_shortage_fine_gold_g == Decimal("0.0000")
    assert res.reconciliation_status == "RECONCILED_WITHIN_WASTAGE"
    assert res.investigation_flag is False


def test_reconcile_excessive_wastage_shortage_flags_investigation():
    res = reconcile_fine_gold(
        FineGoldReconciliationInput(
            issued_gross_weight_g=Decimal("20.0000"),
            issued_purity=Decimal("0.9160"),  # 18.3200g fine
            returned_gross_weight_g=Decimal("17.1000"),
            returned_purity=Decimal("0.9160"),  # 15.6636g fine
            recovered_scrap_weight_g=Decimal("1.3000"),
            recovered_scrap_purity=Decimal("0.9160"),  # 1.1908g fine
            documented_process_loss_g=Decimal("0.2000"),  # 0.1832g fine
            allowed_wastage_g=Decimal("0.5000"),  # 0.4580g fine
            gold_rate_per_gram_inr=Decimal("8650.00"),
            tolerance_g=Decimal("0.0500"),
        )
    )
    assert res.unexplained_variance_g == Decimal("1.2824")
    assert res.variance_direction == "SHORTAGE"
    assert res.excess_shortage_fine_gold_g == Decimal("0.8244")
    assert res.reconciliation_status == "INVESTIGATION_SHORTAGE"
    assert res.investigation_flag is True
    assert res.investigation_finding is not None
    assert res.investigation_finding.code == "KARIGAR_FINE_GOLD_SHORTAGE"
    assert "review" in res.neutral_explanation.lower()


def test_reconcile_negative_variance_surplus_not_masked_by_wastage():
    """Surplus (negative variance) must remain signed and not be offset by allowed wastage."""
    res = reconcile_fine_gold(
        FineGoldReconciliationInput(
            issued_gross_weight_g=Decimal("10.0000"),
            issued_purity=Decimal("0.9160"),  # 9.1600g fine
            returned_gross_weight_g=Decimal("10.2000"),
            returned_purity=Decimal("0.9160"),  # 9.3432g fine
            allowed_wastage_g=Decimal("0.5000"),
            gold_rate_per_gram_inr=Decimal("8000.00"),
            tolerance_g=Decimal("0.0500"),
        )
    )
    assert res.unexplained_variance_g == Decimal("-0.1832")
    assert res.variance_direction == "SURPLUS"
    assert res.inr_impact == Decimal("-1465.60")
    assert res.reconciliation_status == "INVESTIGATION_SURPLUS"
    assert res.investigation_flag is True
    assert res.investigation_finding is not None
    assert res.investigation_finding.code == "KARIGAR_FINE_GOLD_SURPLUS"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"issued_purity": Decimal("91.6")},  # percentage instead of fraction
        {"issued_purity": Decimal("0")},
        {"returned_purity": Decimal("1.05")},
        {"issued_gross_weight_g": Decimal("-5")},
        {"returned_gross_weight_g": Decimal("-1")},
        {"gold_rate_per_gram_inr": Decimal("0")},
        {"gold_rate_per_gram_inr": Decimal("-100")},
    ],
)
def test_reconcile_rejects_invalid_inputs(kwargs):
    base = {
        "issued_gross_weight_g": Decimal("10.0000"),
        "issued_purity": Decimal("0.9160"),
        "returned_gross_weight_g": Decimal("9.5000"),
        "returned_purity": Decimal("0.9160"),
        "gold_rate_per_gram_inr": Decimal("8500.00"),
    }
    base.update(kwargs)
    with pytest.raises(ValueError):
        reconcile_fine_gold(FineGoldReconciliationInput(**base))


# ============================================================================
# 2. API, Dual-Party PIN, RBAC, Store Isolation & Lifecycle Tests
# ============================================================================


def _create_sample_job(client, owner_token: str, inventory_item_id=None, karigar_user_id=DEMO_KARIGAR_ID):
    resp = client.post(
        "/api/v1/jobs",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "karigar_name": "Murugan S.",
            "karigar_user_id": karigar_user_id,
            "inventory_item_id": inventory_item_id,
            "design_name": "Temple Necklace 22K",
            "purity_karat": "22K",
            "quantity": 1,
            "issued_gold_g": "20.0000",
            "expected_min_g": "18.2000",
            "expected_max_g": "18.8000",
            "wastage_allowance_g": "0.5000",
            "labour_rate_inr": "1500.00",
            "due_date": "2026-12-20",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_dual_party_independent_pin_confirmation_and_lockout(client):
    owner_token = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    karigar_token = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")

    job = _create_sample_job(client, owner_token, inventory_item_id="inv-demo-1")
    job_id = job["id"]
    assert job["status"] == "AWAITING_CONFIRMATION"

    # Inventory reserved atomically
    inv_resp = client.get(
        "/api/v1/inventory?status=AT_KARIGAR",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert any(i["id"] == "inv-demo-1" for i in inv_resp.json()["items"])

    # 1. Invalid PIN rejected, then 5th attempt triggers lockout
    for i in range(4):
        bad = client.post(
            f"/api/v1/jobs/{job_id}/confirmations",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"pin": "9999"},
        )
        assert bad.status_code == 401
    locked = client.post(
        f"/api/v1/jobs/{job_id}/confirmations",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"pin": "9999"},
    )
    assert locked.status_code == 429

    # Even valid PIN is blocked while locked
    blocked = client.post(
        f"/api/v1/jobs/{job_id}/confirmations",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"pin": "1234"},
    )
    assert blocked.status_code == 429

    # Use a fresh manager user with their own PIN to test independent confirmation
    mgr_token = get_demo_token(client, role="manager", email="manager@jewellerspromise.demo")
    set_pin = client.post(
        "/api/v1/auth/pin",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={"pin": "2468"},
    )
    assert set_pin.status_code == 204

    # 2. Jeweller alone cannot complete dual confirmation
    c1 = client.post(
        f"/api/v1/jobs/{job_id}/confirmations",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={"pin": "2468"},
    )
    assert c1.status_code == 200
    assert c1.json()["status"] == "AWAITING_CONFIRMATION"
    assert len(c1.json()["confirmations"]) == 1
    assert "pin_hash" not in c1.json()["confirmations"][0]
    assert "pin_salt" not in c1.json()["confirmations"][0]

    # Duplicate jeweller confirmation rejected (replay prevention)
    dup = client.post(
        f"/api/v1/jobs/{job_id}/confirmations",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={"pin": "2468"},
    )
    assert dup.status_code == 409

    # 3. Karigar alone on a second job cannot complete dual confirmation
    job2 = _create_sample_job(client, owner_token)
    c2 = client.post(
        f"/api/v1/jobs/{job2['id']}/confirmations",
        headers={"Authorization": f"Bearer {karigar_token}"},
        json={"pin": "5678"},
    )
    assert c2.status_code == 200
    assert c2.json()["status"] == "AWAITING_CONFIRMATION"

    # 4. Karigar completes dual confirmation on job1 -> ISSUED + ISSUE material event
    c_final = client.post(
        f"/api/v1/jobs/{job_id}/confirmations",
        headers={"Authorization": f"Bearer {karigar_token}"},
        json={"pin": "5678"},
    )
    assert c_final.status_code == 200
    data = c_final.json()
    assert data["status"] == "ISSUED"
    assert len(data["confirmations"]) == 2
    assert any(m["event_kind"] == "ISSUE" for m in data["material_events"])

    # Double issuance rejected
    dbl_issue = client.post(
        f"/api/v1/jobs/{job_id}/confirmations",
        headers={"Authorization": f"Bearer {karigar_token}"},
        json={"pin": "5678"},
    )
    assert dbl_issue.status_code == 409


def test_full_lifecycle_return_reconcile_settle_and_invalid_transitions(client):
    owner_token = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    karigar_token = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")

    job = _create_sample_job(client, owner_token, inventory_item_id="inv-demo-3")
    job_id = job["id"]

    # Invalid transitions before ISSUED
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/return",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"returned_piece_g": "18.0"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/settle",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"resolution": "SETTLED"},
        ).status_code
        == 409
    )

    # Dual-party confirm -> ISSUED
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/handover-confirm",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"pin": "1234"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/handover-confirm",
            headers={"Authorization": f"Bearer {karigar_token}"},
            json={"pin": "5678"},
        ).json()["status"]
        == "ISSUED"
    )

    # Cannot reconcile before return
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/reconcile",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={},
        ).status_code
        == 409
    )

    # Intermediate handover -> IN_PROGRESS
    inter = client.post(
        f"/api/v1/jobs/{job_id}/intermediate-handover",
        headers={"Authorization": f"Bearer {karigar_token}"},
        json={"stage_name": "Polishing Bench"},
    )
    assert inter.status_code == 200
    assert inter.json()["status"] == "IN_PROGRESS"

    # Record return -> RETURNED
    ret = client.post(
        f"/api/v1/jobs/{job_id}/return",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "returned_piece_g": "18.1000",
            "returned_purity_fraction": "0.9160",
            "recovered_scrap_g": "1.5000",
            "recovered_scrap_purity_fraction": "0.9160",
            "documented_process_loss_g": "0.2000",
        },
    )
    assert ret.status_code == 200
    assert ret.json()["status"] == "RETURNED"

    # Duplicate return rejected
    dup_ret = client.post(
        f"/api/v1/jobs/{job_id}/return",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"returned_piece_g": "18.1000"},
    )
    assert dup_ret.status_code == 409

    # Cannot settle before reconciliation
    assert (
        client.post(
            f"/api/v1/jobs/{job_id}/settle",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"resolution": "SETTLED"},
        ).status_code
        == 409
    )

    # Reconcile -> RECONCILIATION
    rec = client.post(
        f"/api/v1/jobs/{job_id}/reconcile",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"gold_rate_per_gram_inr": "8650.00"},
    )
    assert rec.status_code == 200
    rec_data = rec.json()
    assert rec_data["status"] == "RECONCILIATION"
    assert rec_data["reconciliation"]["reconciliation_status"] == "RECONCILED_WITHIN_WASTAGE"

    # Settle -> SETTLED + inventory returned to IN_STOCK
    settled = client.post(
        f"/api/v1/jobs/{job_id}/settle",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"resolution": "SETTLED", "note": "Verified & settled"},
    )
    assert settled.status_code == 200
    assert settled.json()["status"] == "SETTLED"

    inv_item = client.get(
        "/api/v1/inventory?status=IN_STOCK",
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()["items"]
    assert any(i["id"] == "inv-demo-3" for i in inv_item)

    # Double settlement rejected
    dbl_settle = client.post(
        f"/api/v1/jobs/{job_id}/settle",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"resolution": "SETTLED"},
    )
    assert dbl_settle.status_code == 409


def test_cross_store_isolation(client):
    owner_token = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    other_store_token = get_demo_token(
        client,
        role="owner",
        store_id="99999999-9999-4999-8999-999999999999",
        email="other@store.demo",
    )
    job = _create_sample_job(client, owner_token)
    resp = client.get(
        f"/api/v1/jobs/{job['id']}",
        headers={"Authorization": f"Bearer {other_store_token}"},
    )
    assert resp.status_code == 404


# ============================================================================
# 3. Append-Only Triggers & Atomic Rollback Tests
# ============================================================================


def test_append_only_triggers_and_atomic_rollbacks(client, db_path):
    owner_token = get_demo_token(client, role="owner", email="meena@jewellerspromise.demo")
    karigar_token = get_demo_token(client, role="karigar", email="murugan@jewellerspromise.demo")
    job = _create_sample_job(client, owner_token)
    job_id = job["id"]

    # Confirm both so we also have material_events
    client.post(
        f"/api/v1/jobs/{job_id}/handover-confirm",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"pin": "1234"},
    )
    client.post(
        f"/api/v1/jobs/{job_id}/handover-confirm",
        headers={"Authorization": f"Bearer {karigar_token}"},
        json={"pin": "5678"},
    )

    # Append-only UPDATE & DELETE rejected on job_card_events and material_events
    conn = sqlite3.connect(str(db_path))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE job_card_events SET note = 'tampered' WHERE job_card_id = ?", (job_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM job_card_events WHERE job_card_id = ?", (job_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE material_events SET fine_gold_g = '0' WHERE job_card_id = ?", (job_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM material_events WHERE job_card_id = ?", (job_id,))
    finally:
        conn.close()

    # Atomic rollback test 1: job_card_events failure rolls back job creation & inventory reservation
    repo = get_repository()
    with pytest.raises(sqlite3.IntegrityError):
        repo.create_job_card_atomic(
            job={
                "id": "job-rollback-1",
                "store_id": DEMO_STORE_ID,
                "job_code": "JOB-RB-1",
                "karigar_user_id": DEMO_KARIGAR_ID,
                "karigar_name": "Murugan S.",
                "inventory_item_id": "inv-demo-1",
                "design_name": "Rollback Ring",
                "purity_karat": "22K",
                "issued_purity_fraction": "0.9160",
                "quantity": 1,
                "issued_gold_g": "10.0000",
                "issued_fine_gold_g": "9.1600",
                "expected_min_g": "9.0000",
                "expected_max_g": "9.5000",
                "wastage_allowance_g": "0.1000",
                "labour_rate_inr": "500.00",
                "gold_rate_per_gram_inr": None,
                "tolerance_g": "0.0500",
                "status": "AWAITING_CONFIRMATION",
                "due_date": "2026-12-20",
                "is_demo": 0,
                "created_at": "2026-12-10T00:00:00Z",
                "updated_at": "2026-12-10T00:00:00Z",
            },
            event={
                "id": "evt-rollback-1",
                "store_id": DEMO_STORE_ID,
                "job_card_id": "job-rollback-1",
                "event_type": "JOB_CREATED",
                "from_status": None,
                "to_status": None,  # NOT NULL violation!
                "actor_id": "u1",
                "actor_role": "owner",
                "payload_json": "{}",
                "note": "fail",
                "created_at": "2026-12-10T00:00:00Z",
            },
            reserve_inventory={
                "inventory_item_id": "inv-demo-1",
                "changed_by": "u1",
                "changed_at": "2026-12-10T00:00:00Z",
            },
        )
    assert repo.get_job_card(DEMO_STORE_ID, "job-rollback-1") is None
    assert repo.get_inventory_item(DEMO_STORE_ID, "inv-demo-1")["lifecycle_status"] == "IN_STOCK"

    # Atomic rollback test 2: material_events failure rolls back job return status update
    with pytest.raises(sqlite3.IntegrityError):
        repo.record_job_return_atomic(
            DEMO_STORE_ID,
            job_id,
            updates={
                "returned_piece_g": "18.0000",
                "returned_purity_fraction": "0.9160",
                "recovered_scrap_g": "0.0000",
                "recovered_scrap_purity_fraction": "0.9160",
                "documented_process_loss_g": "0.0000",
                "status": "RETURNED",
                "return_confirmed_at": "2026-12-10T01:00:00Z",
                "updated_at": "2026-12-10T01:00:00Z",
            },
            event={
                "id": "evt-ret-rb",
                "store_id": DEMO_STORE_ID,
                "job_card_id": job_id,
                "event_type": "RETURN_RECORDED",
                "from_status": "ISSUED",
                "to_status": "RETURNED",
                "actor_id": "u1",
                "actor_role": "owner",
                "payload_json": "{}",
                "note": "rb",
                "created_at": "2026-12-10T01:00:00Z",
            },
            material_events=[
                {
                    "id": "mat-rb-1",
                    "store_id": DEMO_STORE_ID,
                    "job_card_id": job_id,
                    "event_kind": "INVALID_KIND",  # CHECK constraint violation!
                    "alloy_weight_g": "18.0000",
                    "purity_fraction": "0.9160",
                    "fine_gold_g": "16.4880",
                    "measurement_source": "MANUAL",
                    "evidence_asset_id": None,
                    "actor_id": "u1",
                    "note": "fail",
                    "created_at": "2026-12-10T01:00:00Z",
                }
            ],
        )
    assert repo.get_job_card(DEMO_STORE_ID, job_id)["status"] == "ISSUED"
