"""Deterministic Business Intelligence & Reconciliation Engine (No LLM, Decimal-only, Read-only)."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
from uuid import NAMESPACE_DNS, uuid5

from pydantic import BaseModel, Field

from app.db.base import BaseRepository
from app.engines.huid import validate_huid_syntax, validate_lifecycle_transition
from app.engines.old_gold_valuation import quantize_money, quantize_weight
from app.services.ledger import LedgerService

FindingCategory = Literal[
    "GOLD_DISCREPANCY",
    "INVENTORY_ANOMALY",
    "KARIGAR_RECONCILIATION",
    "PAYMENT_RECONCILIATION",
    "LEDGER_CONSISTENCY",
]
FindingSeverity = Literal["LOW", "MEDIUM", "HIGH"]

DEFAULT_MAX_RECORDS = 1000


def make_finding_id(
    store_id: str,
    detection_rule: str,
    affected_record_type: str,
    affected_record_id: str,
) -> str:
    """Generate a stable, deterministic finding ID for a given store, rule, and record."""
    return str(
        uuid5(
            NAMESPACE_DNS,
            f"tolatwin:{store_id}:{detection_rule}:{affected_record_type}:{affected_record_id}",
        )
    )


class AnalyticsFinding(BaseModel):
    finding_id: str
    store_id: str
    category: FindingCategory
    severity: FindingSeverity
    affected_record_type: str
    affected_record_id: str
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    difference: Optional[str] = None
    explanation: str
    evidence_references: List[str] = Field(default_factory=list)
    detection_rule: str
    rule_version: str = "1.0"
    detected_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    suggested_action: str


def _make_finding(
    *,
    store_id: str,
    category: FindingCategory,
    severity: FindingSeverity,
    affected_record_type: str,
    affected_record_id: str,
    expected_value: Optional[str],
    actual_value: Optional[str],
    difference: Optional[str],
    explanation: str,
    evidence_references: List[str],
    detection_rule: str,
    suggested_action: str,
) -> AnalyticsFinding:
    return AnalyticsFinding(
        finding_id=make_finding_id(store_id, detection_rule, affected_record_type, affected_record_id),
        store_id=store_id,
        category=category,
        severity=severity,
        affected_record_type=affected_record_type,
        affected_record_id=affected_record_id,
        expected_value=expected_value,
        actual_value=actual_value,
        difference=difference,
        explanation=explanation,
        evidence_references=[ref for ref in evidence_references if ref],
        detection_rule=detection_rule,
        suggested_action=suggested_action,
    )


def _deduplicate_findings(findings: List[AnalyticsFinding]) -> List[AnalyticsFinding]:
    seen: set[str] = set()
    unique: List[AnalyticsFinding] = []
    for f in findings:
        if f.finding_id not in seen:
            seen.add(f.finding_id)
            unique.append(f)
    return unique


def _dec(val: Any, default: str = "0") -> Decimal:
    if val is None or val == "":
        return Decimal(default)
    return Decimal(str(val))


def _in_date_range(created_at: Optional[str], since: Optional[str], until: Optional[str]) -> bool:
    if not created_at:
        return True
    date_part = created_at[:10]
    if since and date_part < since[:10]:
        return False
    if until and date_part > until[:10]:
        return False
    return True


@dataclass
class StoreAnalyticsSnapshot:
    """Single-pass, bounded store snapshot preventing redundant repository queries."""

    store_id: str
    jobs: List[Dict[str, Any]]
    inventory: List[Dict[str, Any]]
    invoices: List[Dict[str, Any]]
    orders: List[Dict[str, Any]]
    transactions: List[Dict[str, Any]]
    ledger_entries: List[Dict[str, Any]]
    truncated: bool = False


def load_store_snapshot(
    repo: BaseRepository,
    store_id: str,
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
    max_records: int = DEFAULT_MAX_RECORDS,
) -> StoreAnalyticsSnapshot:
    jobs_all = [
        j for j in repo.list_job_cards(store_id) if _in_date_range(j.get("created_at"), since, until)
    ]
    inv_all = [
        i for i in repo.list_inventory(store_id) if _in_date_range(i.get("created_at"), since, until)
    ]
    invoices_all = [
        iv for iv in repo.list_invoices(store_id) if _in_date_range(iv.get("created_at"), since, until)
    ]
    orders_all = [
        o for o in repo.list_orders(store_id) if _in_date_range(o.get("created_at"), since, until)
    ]
    txs_all = [
        t
        for t in repo.list_exchange_transactions(store_id)
        if _in_date_range(t.get("created_at"), since, until)
    ]
    ledger_all = repo.list_ledger_entries(store_id, limit=max_records, offset=0)

    truncated = any(
        len(lst) > max_records for lst in (jobs_all, inv_all, invoices_all, orders_all, txs_all)
    ) or repo.count_ledger_entries(store_id) > max_records

    return StoreAnalyticsSnapshot(
        store_id=store_id,
        jobs=jobs_all[:max_records],
        inventory=inv_all[:max_records],
        invoices=invoices_all[:max_records],
        orders=orders_all[:max_records],
        transactions=txs_all[:max_records],
        ledger_entries=ledger_all,
        truncated=truncated,
    )


def analyze_gold_discrepancies(
    repo: BaseRepository,
    store_id: str,
    *,
    snapshot: Optional[StoreAnalyticsSnapshot] = None,
) -> Dict[str, Any]:
    """Examine Karigar job cards and fine-gold material events for discrepancies."""
    jobs = snapshot.jobs if snapshot is not None else repo.list_job_cards(store_id)
    findings: List[AnalyticsFinding] = []
    total_issued_fine = Decimal("0.0000")
    total_accounted_fine = Decimal("0.0000")
    total_variance_fine = Decimal("0.0000")

    for job in jobs:
        issued_fine = quantize_weight(_dec(job.get("issued_fine_gold_g")))
        if issued_fine == Decimal("0.0000") and job.get("issued_gold_g"):
            issued_fine = quantize_weight(
                _dec(job["issued_gold_g"]) * _dec(job.get("issued_purity_fraction") or "0.9160")
            )
        total_issued_fine = quantize_weight(total_issued_fine + issued_fine)

        mat_events = job.get("material_events") or []
        issue_events = [m for m in mat_events if m.get("event_kind") == "ISSUE"]
        return_events = [m for m in mat_events if m.get("event_kind") == "RETURN"]

        rec = job.get("reconciliation")
        if rec:
            acc = quantize_weight(_dec(rec.get("accounted_fine_gold_g")))
            var = quantize_weight(_dec(rec.get("unexplained_variance_g")))
            total_accounted_fine = quantize_weight(total_accounted_fine + acc)
            total_variance_fine = quantize_weight(total_variance_fine + var)

            if rec.get("investigation_flag"):
                excess = quantize_weight(_dec(rec.get("excess_shortage_fine_gold_g")))
                tol = quantize_weight(_dec(rec.get("tolerance_g")))
                sev: FindingSeverity = "HIGH" if abs(excess) > tol or var < Decimal("0") else "MEDIUM"
                findings.append(
                    _make_finding(
                        store_id=store_id,
                        category="GOLD_DISCREPANCY",
                        severity=sev,
                        affected_record_type="karigar_job_card",
                        affected_record_id=job["id"],
                        expected_value=f"{rec['issued_fine_gold_g']} g fine",
                        actual_value=f"{rec['accounted_fine_gold_g']} g fine",
                        difference=f"{rec['unexplained_variance_g']} g fine (INR {rec.get('inr_impact', '0.00')})",
                        explanation=rec.get("neutral_explanation")
                        or f"Job {job['job_code']} has fine-gold variance of {rec['unexplained_variance_g']} g.",
                        evidence_references=[
                            f"job_card:{job['id']}",
                            f"job_code:{job['job_code']}",
                            f"status:{rec.get('reconciliation_status', '')}",
                            *[f"material_event:{m['id']}" for m in mat_events[:5]],
                        ],
                        detection_rule="FINE_GOLD_CONSERVATION_VARIANCE",
                        suggested_action="Review scale calibration, bench scrap/dust recovery, and assay records jointly.",
                    )
                )

        if job["status"] == "RETURNED" and not rec:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="GOLD_DISCREPANCY",
                    severity="MEDIUM",
                    affected_record_type="karigar_job_card",
                    affected_record_id=job["id"],
                    expected_value="Completed fine-gold reconciliation",
                    actual_value="RETURNED (unreconciled)",
                    difference=None,
                    explanation=f"Job {job['job_code']} has recorded return weights but fine-gold reconciliation has not been executed.",
                    evidence_references=[f"job_card:{job['id']}", f"job_code:{job['job_code']}"],
                    detection_rule="PENDING_FINE_GOLD_RECONCILIATION",
                    suggested_action="Run POST /api/v1/jobs/{id}/reconcile to compute authoritative fine-gold variance.",
                )
            )

        if job["status"] in ("ISSUED", "IN_PROGRESS", "RETURNED", "RECONCILIATION", "SETTLED"):
            if not issue_events:
                findings.append(
                    _make_finding(
                        store_id=store_id,
                        category="GOLD_DISCREPANCY",
                        severity="HIGH",
                        affected_record_type="karigar_job_card",
                        affected_record_id=job["id"],
                        expected_value=f"ISSUE material_event ({issued_fine} g fine)",
                        actual_value="0 ISSUE material_events",
                        difference=f"{issued_fine} g fine",
                        explanation=f"Job {job['job_code']} is in status {job['status']} without an ISSUE material event.",
                        evidence_references=[f"job_card:{job['id']}", f"job_code:{job['job_code']}"],
                        detection_rule="MISSING_MATERIAL_ISSUE_EVENT",
                        suggested_action="Audit job handover events and material ledger before settlement.",
                    )
                )
        if job["status"] in ("RETURNED", "RECONCILIATION", "SETTLED"):
            ret_piece = quantize_weight(_dec(job.get("returned_piece_g")))
            if ret_piece > Decimal("0.0000") and not return_events:
                findings.append(
                    _make_finding(
                        store_id=store_id,
                        category="GOLD_DISCREPANCY",
                        severity="MEDIUM",
                        affected_record_type="karigar_job_card",
                        affected_record_id=job["id"],
                        expected_value=f"RETURN material_event ({ret_piece} g gross)",
                        actual_value="0 RETURN material_events",
                        difference=f"{ret_piece} g",
                        explanation=f"Job {job['job_code']} records returned_piece_g={ret_piece} g without a RETURN material_event.",
                        evidence_references=[f"job_card:{job['id']}", f"job_code:{job['job_code']}"],
                        detection_rule="MISSING_MATERIAL_RETURN_EVENT",
                        suggested_action="Verify return recording audit trail in material_events.",
                    )
                )

    unique = _deduplicate_findings(findings)
    return {
        "summary": {
            "jobs_analyzed": len(jobs),
            "total_issued_fine_gold_g": str(total_issued_fine),
            "total_accounted_fine_gold_g": str(total_accounted_fine),
            "net_unexplained_variance_g": str(total_variance_fine),
            "finding_count": len(unique),
        },
        "findings": [f.model_dump() for f in unique],
    }


def analyze_inventory_anomalies(
    repo: BaseRepository,
    store_id: str,
    *,
    snapshot: Optional[StoreAnalyticsSnapshot] = None,
) -> Dict[str, Any]:
    """Inspect inventory weight arithmetic, HUID syntax/claims, lifecycle transitions, and karigar links."""
    items = snapshot.inventory if snapshot is not None else repo.list_inventory(store_id)
    jobs = snapshot.jobs if snapshot is not None else repo.list_job_cards(store_id)
    active_job_inv_ids = {
        j["inventory_item_id"]
        for j in jobs
        if j.get("inventory_item_id") and j.get("status") not in ("SETTLED", "DISPUTED")
    }

    findings: List[AnalyticsFinding] = []
    by_status: Dict[str, int] = {}

    for item in items:
        st = item["lifecycle_status"]
        by_status[st] = by_status.get(st, 0) + 1

        gross = quantize_weight(_dec(item.get("gross_weight_g")))
        stone = quantize_weight(_dec(item.get("stone_weight_g")))
        net = quantize_weight(_dec(item.get("net_weight_g")))
        expected_net = quantize_weight(gross - stone)
        if abs(expected_net - net) > Decimal("0.0010"):
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="INVENTORY_ANOMALY",
                    severity="HIGH",
                    affected_record_type="inventory_item",
                    affected_record_id=item["id"],
                    expected_value=f"{expected_net} g",
                    actual_value=f"{net} g",
                    difference=f"{quantize_weight(expected_net - net)} g",
                    explanation=f"Inventory {item['sku']} net weight ({net} g) does not equal gross ({gross} g) minus stone ({stone} g).",
                    evidence_references=[f"inventory:{item['id']}", f"sku:{item['sku']}"],
                    detection_rule="INVENTORY_WEIGHT_ARITHMETIC_MISMATCH",
                    suggested_action="Re-weigh item and correct stone/net weights via audited adjustment.",
                )
            )

        if item.get("huid_status") == "EXTERNALLY_VERIFIED":
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="INVENTORY_ANOMALY",
                    severity="HIGH",
                    affected_record_type="inventory_item",
                    affected_record_id=item["id"],
                    expected_value="FORMAT_VALID or NOT_PROVIDED (no BIS API connected)",
                    actual_value="EXTERNALLY_VERIFIED",
                    difference=None,
                    explanation=f"Inventory {item['sku']} claims EXTERNALLY_VERIFIED HUID without an authorized BIS registry source.",
                    evidence_references=[f"inventory:{item['id']}", f"sku:{item['sku']}"],
                    detection_rule="UNVERIFIED_EXTERNAL_HUID_CLAIM",
                    suggested_action="Reset huid_status to FORMAT_VALID until verified via BIS CARE.",
                )
            )

        huid = item.get("huid")
        if huid:
            hcheck = validate_huid_syntax(huid)
            if not hcheck.syntax_valid:
                findings.append(
                    _make_finding(
                        store_id=store_id,
                        category="INVENTORY_ANOMALY",
                        severity="MEDIUM",
                        affected_record_type="inventory_item",
                        affected_record_id=item["id"],
                        expected_value="6-char uppercase alphanumeric HUID",
                        actual_value=str(huid),
                        difference=None,
                        explanation=f"Inventory {item['sku']} has invalid HUID format '{huid}'.",
                        evidence_references=[f"inventory:{item['id']}", f"sku:{item['sku']}"],
                        detection_rule="INVALID_HUID_SYNTAX",
                        suggested_action="Verify physical hallmark stamp and correct HUID record.",
                    )
                )

        history = item.get("history") or []
        if not history:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="INVENTORY_ANOMALY",
                    severity="MEDIUM",
                    affected_record_type="inventory_item",
                    affected_record_id=item["id"],
                    expected_value="At least 1 status history record",
                    actual_value="0 history records",
                    difference=None,
                    explanation=f"Inventory {item['sku']} lacks initial lifecycle status history.",
                    evidence_references=[f"inventory:{item['id']}", f"sku:{item['sku']}"],
                    detection_rule="MISSING_INVENTORY_HISTORY",
                    suggested_action="Review audit logs for how this item was registered.",
                )
            )
        else:
            for h in history:
                frm = h.get("from_status")
                to = h.get("to_status")
                if frm and to:
                    try:
                        validate_lifecycle_transition(frm, to)
                    except ValueError as exc:
                        findings.append(
                            _make_finding(
                                store_id=store_id,
                                category="INVENTORY_ANOMALY",
                                severity="HIGH",
                                affected_record_type="inventory_item",
                                affected_record_id=item["id"],
                                expected_value=f"Valid transition from {frm}",
                                actual_value=f"{frm} -> {to}",
                                difference=None,
                                explanation=f"Inventory {item['sku']} has invalid lifecycle transition: {exc}",
                                evidence_references=[
                                    f"inventory:{item['id']}",
                                    f"sku:{item['sku']}",
                                    f"history:{h.get('id', '')}",
                                ],
                                detection_rule="INVALID_INVENTORY_LIFECYCLE_TRANSITION",
                                suggested_action="Inspect lifecycle audit trail for unauthorized state modification.",
                            )
                        )

        if st == "AT_KARIGAR" and not item.get("is_demo") and item["id"] not in active_job_inv_ids:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="INVENTORY_ANOMALY",
                    severity="MEDIUM",
                    affected_record_type="inventory_item",
                    affected_record_id=item["id"],
                    expected_value="Active non-settled karigar_job_card",
                    actual_value="No active karigar_job_card linked",
                    difference=None,
                    explanation=f"Inventory {item['sku']} is marked AT_KARIGAR but has no active linked Karigar job card.",
                    evidence_references=[f"inventory:{item['id']}", f"sku:{item['sku']}"],
                    detection_rule="ORPHAN_AT_KARIGAR_INVENTORY",
                    suggested_action="Confirm physical custody or link/return the item to IN_STOCK.",
                )
            )

    unique = _deduplicate_findings(findings)
    return {
        "summary": {
            "total_items": len(items),
            "by_status": by_status,
            "finding_count": len(unique),
        },
        "findings": [f.model_dump() for f in unique],
    }


def analyze_karigar_reconciliation(
    repo: BaseRepository,
    store_id: str,
    *,
    snapshot: Optional[StoreAnalyticsSnapshot] = None,
) -> Dict[str, Any]:
    """Analyze Karigar job lifecycle, dual-party confirmations, overdue jobs, and disputes."""
    jobs = snapshot.jobs if snapshot is not None else repo.list_job_cards(store_id)
    today_str = datetime.now(timezone.utc).date().isoformat()
    findings: List[AnalyticsFinding] = []
    by_status: Dict[str, int] = {}
    overdue_count = 0

    for job in jobs:
        st = job["status"]
        by_status[st] = by_status.get(st, 0) + 1

        due = job.get("due_date")
        if due and due < today_str and st not in ("SETTLED", "DISPUTED"):
            overdue_count += 1
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="KARIGAR_RECONCILIATION",
                    severity="MEDIUM",
                    affected_record_type="karigar_job_card",
                    affected_record_id=job["id"],
                    expected_value=f"Completed by {due}",
                    actual_value=f"{st} as of {today_str}",
                    difference=None,
                    explanation=f"Job {job['job_code']} ({job['karigar_name']}) passed due date {due} in status {st}.",
                    evidence_references=[f"job_card:{job['id']}", f"job_code:{job['job_code']}"],
                    detection_rule="OVERDUE_KARIGAR_JOB",
                    suggested_action="Follow up with artisan on current stage or update expected delivery schedule.",
                )
            )

        if st == "DISPUTED":
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="KARIGAR_RECONCILIATION",
                    severity="HIGH",
                    affected_record_type="karigar_job_card",
                    affected_record_id=job["id"],
                    expected_value="SETTLED",
                    actual_value="DISPUTED",
                    difference=f"{job.get('signed_variance_g') or '0.0000'} g fine",
                    explanation=f"Job {job['job_code']} is marked DISPUTED and requires joint resolution.",
                    evidence_references=[f"job_card:{job['id']}", f"job_code:{job['job_code']}"],
                    detection_rule="DISPUTED_KARIGAR_JOB",
                    suggested_action="Conduct joint physical review of ornament, scrap, and assay records.",
                )
            )

        if st in ("ISSUED", "IN_PROGRESS", "RETURNED", "RECONCILIATION", "SETTLED"):
            confs = [
                c
                for c in (job.get("confirmations") or [])
                if c.get("handover_ref") == "ISSUE" and c.get("confirmed_at")
            ]
            parties = {c["party_role"] for c in confs}
            if not {"jeweller", "karigar"}.issubset(parties):
                findings.append(
                    _make_finding(
                        store_id=store_id,
                        category="KARIGAR_RECONCILIATION",
                        severity="HIGH",
                        affected_record_type="karigar_job_card",
                        affected_record_id=job["id"],
                        expected_value="jeweller + karigar confirmations",
                        actual_value=str(sorted(parties)),
                        difference=None,
                        explanation=f"Job {job['job_code']} is in {st} without complete dual-party handover confirmation.",
                        evidence_references=[
                            f"job_card:{job['id']}",
                            f"job_code:{job['job_code']}",
                            *[f"confirmation:{c['id']}" for c in confs],
                        ],
                        detection_rule="MISSING_DUAL_PARTY_CONFIRMATION",
                        suggested_action="Audit job_confirmations and job_card_events for handover integrity.",
                    )
                )

    unique = _deduplicate_findings(findings)
    return {
        "summary": {
            "total_jobs": len(jobs),
            "by_status": by_status,
            "overdue_count": overdue_count,
            "finding_count": len(unique),
        },
        "findings": [f.model_dump() for f in unique],
    }


def analyze_payment_reconciliation(
    repo: BaseRepository,
    store_id: str,
    *,
    snapshot: Optional[StoreAnalyticsSnapshot] = None,
) -> Dict[str, Any]:
    """Reconcile invoices against append-only payment and refund records using Decimal."""
    invoices = snapshot.invoices if snapshot is not None else repo.list_invoices(store_id)
    findings: List[AnalyticsFinding] = []

    total_invoiced = Decimal("0.00")
    total_paid = Decimal("0.00")
    total_refunded = Decimal("0.00")
    total_outstanding = Decimal("0.00")
    by_status: Dict[str, int] = {}

    for inv in invoices:
        st = inv["status"]
        by_status[st] = by_status.get(st, 0) + 1

        net_payable = quantize_money(_dec(inv.get("net_payable_inr")))
        rec_paid = quantize_money(_dec(inv.get("paid_amount_inr")))
        rec_refunded = quantize_money(_dec(inv.get("refunded_amount_inr")))
        rec_outstanding = quantize_money(_dec(inv.get("outstanding_balance_inr")))

        total_invoiced = quantize_money(total_invoiced + net_payable)
        total_paid = quantize_money(total_paid + rec_paid)
        total_refunded = quantize_money(total_refunded + rec_refunded)
        total_outstanding = quantize_money(total_outstanding + rec_outstanding)

        payments = inv.get("payments") or []
        pay_refs = [f"payment:{p['id']}" for p in payments[:10]]
        sum_payments = quantize_money(
            sum((_dec(p["amount_inr"]) for p in payments if p["entry_kind"] == "PAYMENT"), Decimal("0.00"))
        )
        sum_refunds = quantize_money(
            sum((_dec(p["amount_inr"]) for p in payments if p["entry_kind"] == "REFUND"), Decimal("0.00"))
        )

        if sum_payments != rec_paid:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="PAYMENT_RECONCILIATION",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value=f"INR {sum_payments}",
                    actual_value=f"INR {rec_paid}",
                    difference=f"INR {quantize_money(sum_payments - rec_paid)}",
                    explanation=f"Invoice {inv['invoice_number']} paid_amount_inr ({rec_paid}) disagrees with sum of PAYMENT rows ({sum_payments}).",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}", *pay_refs],
                    detection_rule="INVOICE_PAYMENT_SUM_MISMATCH",
                    suggested_action="Audit payments table against invoice totals.",
                )
            )

        if sum_refunds != rec_refunded:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="PAYMENT_RECONCILIATION",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value=f"INR {sum_refunds}",
                    actual_value=f"INR {rec_refunded}",
                    difference=f"INR {quantize_money(sum_refunds - rec_refunded)}",
                    explanation=f"Invoice {inv['invoice_number']} refunded_amount_inr ({rec_refunded}) disagrees with sum of REFUND rows ({sum_refunds}).",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}", *pay_refs],
                    detection_rule="INVOICE_REFUND_SUM_MISMATCH",
                    suggested_action="Audit refund entries against invoice totals.",
                )
            )

        net_collected = quantize_money(sum_payments - sum_refunds)
        expected_outstanding = (
            Decimal("0.00")
            if st == "CANCELLED"
            else quantize_money(max(Decimal("0.00"), net_payable - net_collected))
        )
        if st != "CANCELLED" and expected_outstanding != rec_outstanding:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="PAYMENT_RECONCILIATION",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value=f"INR {expected_outstanding}",
                    actual_value=f"INR {rec_outstanding}",
                    difference=f"INR {quantize_money(expected_outstanding - rec_outstanding)}",
                    explanation=f"Invoice {inv['invoice_number']} outstanding balance ({rec_outstanding}) differs from computed ({expected_outstanding}).",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}", *pay_refs],
                    detection_rule="INVOICE_OUTSTANDING_MISMATCH",
                    suggested_action="Recalculate invoice balance from append-only payment records.",
                )
            )

        if net_collected > net_payable and net_payable >= Decimal("0.00"):
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="PAYMENT_RECONCILIATION",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value=f"<= INR {net_payable}",
                    actual_value=f"INR {net_collected}",
                    difference=f"INR {quantize_money(net_collected - net_payable)}",
                    explanation=f"Invoice {inv['invoice_number']} shows net collected ({net_collected}) exceeding net payable ({net_payable}).",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}", *pay_refs],
                    detection_rule="INVOICE_OVERPAYMENT_DETECTED",
                    suggested_action="Verify payment entries and authorize a refund if customer overpaid.",
                )
            )

        if (st == "PAID" and rec_outstanding > Decimal("0.00")) or (
            st == "CANCELLED" and net_collected > Decimal("0.00")
        ):
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="PAYMENT_RECONCILIATION",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value="Consistent status & balance",
                    actual_value=f"status={st}, outstanding={rec_outstanding}, net_collected={net_collected}",
                    difference=None,
                    explanation=f"Invoice {inv['invoice_number']} status ({st}) contradicts its payment/outstanding balance.",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}", *pay_refs],
                    detection_rule="INVOICE_STATUS_BALANCE_CONTRADICTION",
                    suggested_action="Review invoice status transitions and refund/settlement records.",
                )
            )

    unique = _deduplicate_findings(findings)
    return {
        "summary": {
            "total_invoices": len(invoices),
            "by_status": by_status,
            "total_invoiced_inr": str(total_invoiced),
            "total_paid_inr": str(total_paid),
            "total_refunded_inr": str(total_refunded),
            "total_outstanding_inr": str(total_outstanding),
            "finding_count": len(unique),
        },
        "findings": [f.model_dump() for f in unique],
    }


def analyze_ledger_consistency(
    repo: BaseRepository,
    store_id: str,
    *,
    snapshot: Optional[StoreAnalyticsSnapshot] = None,
) -> Dict[str, Any]:
    """Separate cryptographic hash-chain verification from business-record audit coverage."""
    crypto_verification = LedgerService(repo).verify_chain(store_id)
    if snapshot is not None:
        entries = snapshot.ledger_entries
        txs = snapshot.transactions
        invoices = snapshot.invoices
        jobs = snapshot.jobs
        orders = snapshot.orders
        inventory = snapshot.inventory
    else:
        total_entries = repo.count_ledger_entries(store_id)
        entries = repo.list_ledger_entries(store_id, limit=min(max(total_entries, 1), DEFAULT_MAX_RECORDS), offset=0)
        txs = repo.list_exchange_transactions(store_id)
        invoices = repo.list_invoices(store_id)
        jobs = repo.list_job_cards(store_id)
        orders = repo.list_orders(store_id)
        inventory = repo.list_inventory(store_id)

    ledger_entity_pairs = {(e["entity_type"], e["entity_id"]) for e in entries}
    ledger_event_types_by_entity: Dict[tuple, set] = {}
    for e in entries:
        key = (e["entity_type"], e["entity_id"])
        ledger_event_types_by_entity.setdefault(key, set()).add(e["event_type"])

    findings: List[AnalyticsFinding] = []
    if not crypto_verification["valid"]:
        findings.append(
            _make_finding(
                store_id=store_id,
                category="LEDGER_CONSISTENCY",
                severity="HIGH",
                affected_record_type="ledger",
                affected_record_id=f"seq:{crypto_verification.get('broken_sequence')}",
                expected_value="Valid SHA-256 chain & Ed25519 signatures",
                actual_value=crypto_verification["reason"],
                difference=None,
                explanation=crypto_verification["reason"],
                evidence_references=[f"ledger_sequence:{crypto_verification.get('broken_sequence')}"],
                detection_rule="CRYPTOGRAPHIC_CHAIN_VERIFICATION_FAILED",
                suggested_action="Inspect ledger_entries and signing key status immediately; do not alter historical records.",
            )
        )

    # Business-record consistency checks across all auditable non-demo workflows
    for tx in txs:
        if not tx.get("is_demo") and ("transaction", tx["id"]) not in ledger_entity_pairs:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="LEDGER_CONSISTENCY",
                    severity="HIGH",
                    affected_record_type="transaction",
                    affected_record_id=tx["id"],
                    expected_value="EXCHANGE_CERTIFICATE_ISSUED ledger entry",
                    actual_value="Missing ledger entry",
                    difference=None,
                    explanation=f"Exchange transaction {tx['transaction_code']} has no linked entry in ledger_entries.",
                    evidence_references=[f"transaction:{tx['id']}", f"transaction_code:{tx['transaction_code']}"],
                    detection_rule="MISSING_EXCHANGE_LEDGER_ENTRY",
                    suggested_action="Audit transaction creation logs and certificate issuance.",
                )
            )

    for job in jobs:
        if not job.get("is_demo") and ("karigar_job_card", job["id"]) not in ledger_entity_pairs:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="LEDGER_CONSISTENCY",
                    severity="HIGH",
                    affected_record_type="karigar_job_card",
                    affected_record_id=job["id"],
                    expected_value="JOB_CREATED ledger entry",
                    actual_value="Missing ledger entry",
                    difference=None,
                    explanation=f"Karigar job {job['job_code']} has no linked entry in ledger_entries.",
                    evidence_references=[f"job_card:{job['id']}", f"job_code:{job['job_code']}"],
                    detection_rule="MISSING_JOB_LEDGER_ENTRY",
                    suggested_action="Audit karigar job creation transaction logs.",
                )
            )

    for order in orders:
        if ("order", order["id"]) not in ledger_entity_pairs:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="LEDGER_CONSISTENCY",
                    severity="MEDIUM",
                    affected_record_type="order",
                    affected_record_id=order["id"],
                    expected_value="ORDER_CREATED ledger entry",
                    actual_value="Missing ledger entry",
                    difference=None,
                    explanation=f"Order {order['order_code']} has no linked entry in ledger_entries.",
                    evidence_references=[f"order:{order['id']}", f"order_code:{order['order_code']}"],
                    detection_rule="MISSING_ORDER_LEDGER_ENTRY",
                    suggested_action="Audit order creation transaction logs.",
                )
            )

    for item in inventory:
        if not item.get("is_demo") and ("inventory_item", item["id"]) not in ledger_entity_pairs:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="LEDGER_CONSISTENCY",
                    severity="MEDIUM",
                    affected_record_type="inventory_item",
                    affected_record_id=item["id"],
                    expected_value="INVENTORY_CREATED ledger entry",
                    actual_value="Missing ledger entry",
                    difference=None,
                    explanation=f"Inventory item {item['sku']} has no linked entry in ledger_entries.",
                    evidence_references=[f"inventory:{item['id']}", f"sku:{item['sku']}"],
                    detection_rule="MISSING_INVENTORY_LEDGER_ENTRY",
                    suggested_action="Audit inventory registration logs.",
                )
            )

    for inv in invoices:
        ev_types = ledger_event_types_by_entity.get(("invoice", inv["id"]), set())
        if "INVOICE_CREATED" not in ev_types:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="LEDGER_CONSISTENCY",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value="INVOICE_CREATED ledger entry",
                    actual_value="Missing ledger entry",
                    difference=None,
                    explanation=f"Invoice {inv['invoice_number']} has no linked INVOICE_CREATED entry in ledger_entries.",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}"],
                    detection_rule="MISSING_INVOICE_LEDGER_ENTRY",
                    suggested_action="Audit invoice creation transaction logs.",
                )
            )
        if _dec(inv.get("paid_amount_inr")) > Decimal("0.00") and "PAYMENT_RECORDED" not in ev_types:
            findings.append(
                _make_finding(
                    store_id=store_id,
                    category="LEDGER_CONSISTENCY",
                    severity="HIGH",
                    affected_record_type="invoice",
                    affected_record_id=inv["id"],
                    expected_value="PAYMENT_RECORDED ledger entry",
                    actual_value="Missing PAYMENT_RECORDED entry",
                    difference=None,
                    explanation=f"Invoice {inv['invoice_number']} has recorded payments without a PAYMENT_RECORDED ledger entry.",
                    evidence_references=[f"invoice:{inv['id']}", f"invoice_number:{inv['invoice_number']}"],
                    detection_rule="MISSING_PAYMENT_LEDGER_ENTRY",
                    suggested_action="Audit payment recording transaction logs.",
                )
            )

    unique = _deduplicate_findings(findings)
    return {
        "cryptographic_verification": crypto_verification,
        "business_consistency": {
            "ledger_entries_checked": len(entries),
            "finding_count": len(unique),
            "consistent": len(unique) == 0,
        },
        "findings": [f.model_dump() for f in unique],
    }


def get_business_overview(
    repo: BaseRepository,
    store_id: str,
    *,
    since: Optional[str] = None,
    until: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute real-database deterministic business overview using a single-pass store snapshot."""
    snapshot = load_store_snapshot(repo, store_id, since=since, until=until)
    dash = repo.get_dashboard_summary(store_id)
    gold = analyze_gold_discrepancies(repo, store_id, snapshot=snapshot)
    inv = analyze_inventory_anomalies(repo, store_id, snapshot=snapshot)
    karigar = analyze_karigar_reconciliation(repo, store_id, snapshot=snapshot)
    payments = analyze_payment_reconciliation(repo, store_id, snapshot=snapshot)
    ledger = analyze_ledger_consistency(repo, store_id, snapshot=snapshot)

    all_findings = [
        *gold["findings"],
        *inv["findings"],
        *karigar["findings"],
        *payments["findings"],
        *ledger["findings"],
    ]
    sev_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for f in all_findings:
        sev_counts[f["severity"]] = sev_counts.get(f["severity"], 0) + 1

    return {
        "store_id": store_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_truncated": snapshot.truncated,
        "demo_data_present": dash.get("demo_data_present", False),
        "exchange_summary": {
            "transaction_count": dash["transaction_count"],
            "total_gold_exchanged_g": dash["total_gold_exchanged_g"],
            "total_exchange_value_inr": dash["total_exchange_value_inr"],
        },
        "inventory_summary": inv["summary"],
        "karigar_summary": {**karigar["summary"], **gold["summary"]},
        "order_summary": {
            "total_orders": len(snapshot.orders),
            "open_orders": sum(1 for o in snapshot.orders if o["status"] not in ("COMPLETED", "CANCELLED")),
        },
        "billing_summary": payments["summary"],
        "ledger_integrity": {
            "cryptographically_valid": ledger["cryptographic_verification"]["valid"],
            "total_records": ledger["cryptographic_verification"]["total_records"],
            "business_consistent": ledger["business_consistency"]["consistent"],
        },
        "findings_summary": {
            "total": len(all_findings),
            "by_severity": sev_counts,
        },
    }
