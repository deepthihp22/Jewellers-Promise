"""
Deterministic Transaction Fairness Pre-Audit Engine.

Strictly separates deterministic rule-based checks from AI narrative generation.
Never accuses a jeweller of fraud and never assumes universal deduction percentages.
"""

from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.core.config import get_settings


class FairnessFinding(BaseModel):
    code: str
    category: str
    declared_value: str
    relevant_reference: str
    source: str
    customer_impact: str
    risk_indicator: Literal["LOW", "MEDIUM", "HIGH"]
    explanation: str
    recommended_follow_up: str


class FairnessAuditInput(BaseModel):
    transaction_type: Literal["OLD_GOLD_BUY", "NEW_JEWELLERY_SALE", "EXCHANGE"]
    gross_weight_g: Optional[Decimal] = None
    stone_weight_g: Optional[Decimal] = Decimal("0")
    other_non_gold_weight_g: Optional[Decimal] = Decimal("0")
    net_gold_weight_g: Optional[Decimal] = None
    tested_purity_fraction: Optional[Decimal] = None
    hallmark_claimed_karat: Optional[str] = None
    rate_status: Optional[str] = None
    is_rate_stale: bool = False
    indicative_gold_value_inr: Optional[Decimal] = None
    deductions: List[Dict[str, Any]] = Field(default_factory=list)
    other_disclosed_charges_inr: Decimal = Decimal("0")
    making_charges_inr: Decimal = Decimal("0")
    gst_total_inr: Decimal = Decimal("0")
    taxable_value_inr: Decimal = Decimal("0")
    exchange_credit_inr: Decimal = Decimal("0")
    evidence_categories: List[str] = Field(default_factory=list)
    has_unexplained_mass_variance: bool = False
    mass_variance_g: Optional[Decimal] = None


class FairnessAuditReport(BaseModel):
    overall_risk: Literal["LOW", "MEDIUM", "HIGH"]
    passed_checks: int
    total_checks: int
    findings: List[FairnessFinding]
    neutral_summary: str


KARAT_TO_NOMINAL_FRACTION = {
    "24K": Decimal("0.9990"),
    "22K": Decimal("0.9160"),
    "18K": Decimal("0.7500"),
    "14K": Decimal("0.5850"),
    "9K": Decimal("0.3750"),
}


def run_deterministic_fairness_audit(
    inp: FairnessAuditInput,
    deduction_threshold_pct: Optional[Decimal] = None,
    gst_rate_total: Optional[Decimal] = None,
    gst_tolerance_inr: Optional[Decimal] = None,
    gst_policy_version: Optional[str] = None,
) -> FairnessAuditReport:
    settings = get_settings()
    eff_ded_thresh = (
        deduction_threshold_pct
        if deduction_threshold_pct is not None
        else settings.fairness_deduction_threshold_pct
    )
    eff_gst_rate = gst_rate_total if gst_rate_total is not None else settings.gst_rate_total
    eff_gst_tol = (
        gst_tolerance_inr if gst_tolerance_inr is not None else settings.fairness_gst_tolerance_inr
    )
    eff_policy_ver = gst_policy_version or settings.gst_policy_version

    findings: List[FairnessFinding] = []
    checks_run = 0

    # 1. Missing weight breakdown
    checks_run += 1
    if inp.gross_weight_g is None or inp.gross_weight_g <= 0 or inp.net_gold_weight_g is None:
        findings.append(
            FairnessFinding(
                code="MISSING_WEIGHT_RECORD",
                category="Weight Transparency",
                declared_value="Incomplete gross/net weight",
                relevant_reference="Gross weight - Non-gold weight = Net gold weight",
                source="Jewelers Promise Deterministic Weight Specification",
                customer_impact="Customer cannot verify how stone or non-gold deductions yielded net gold weight.",
                risk_indicator="HIGH",
                explanation="Gross weight or net gold weight is missing from the transaction breakdown.",
                recommended_follow_up="Weigh the item on a calibrated scale in view of the customer and record gross, stone, and net weights.",
            )
        )
    else:
        expected_net = inp.gross_weight_g - (inp.stone_weight_g or Decimal("0")) - (inp.other_non_gold_weight_g or Decimal("0"))
        if abs(expected_net - inp.net_gold_weight_g) > Decimal("0.01"):
            findings.append(
                FairnessFinding(
                    code="INCONSISTENT_WEIGHT_ARITHMETIC",
                    category="Weight Arithmetic",
                    declared_value=f"Net={inp.net_gold_weight_g}g vs expected {expected_net}g",
                    relevant_reference="Net = Gross - (Stone + Non-Gold)",
                    source="Deterministic Mass Balance Check",
                    customer_impact="Weight numbers do not reconcile cleanly.",
                    risk_indicator="HIGH",
                    explanation="Declared net gold weight differs from gross weight minus declared non-gold weights.",
                    recommended_follow_up="Recheck stone/non-gold deductions and update the breakdown before finalizing.",
                )
            )

    # 2. Missing purity test records for old gold / exchange
    if inp.transaction_type in ("OLD_GOLD_BUY", "EXCHANGE"):
        checks_run += 1
        if inp.tested_purity_fraction is None or inp.tested_purity_fraction <= 0:
            findings.append(
                FairnessFinding(
                    code="MISSING_PURITY_TEST",
                    category="Purity Verification",
                    declared_value="Not recorded",
                    relevant_reference="Tested purity fraction (e.g. XRF/touchstone/fire assay)",
                    source="BIS Consumer Transparency Best Practice",
                    customer_impact="Valuation cannot be linked to an objective purity measurement.",
                    risk_indicator="HIGH",
                    explanation="No tested purity measurement was recorded for old gold intake.",
                    recommended_follow_up="Record tested purity (keeping it separate from stamped hallmark) and attach purity display evidence.",
                )
            )
        elif inp.hallmark_claimed_karat and inp.hallmark_claimed_karat.upper() in KARAT_TO_NOMINAL_FRACTION:
            nominal = KARAT_TO_NOMINAL_FRACTION[inp.hallmark_claimed_karat.upper()]
            gap = nominal - inp.tested_purity_fraction
            if gap > Decimal("0.0400"):
                findings.append(
                    FairnessFinding(
                        code="HALLMARK_VS_TESTED_VARIANCE",
                        category="Purity Variance",
                        declared_value=f"Claimed {inp.hallmark_claimed_karat} ({nominal}), Tested {inp.tested_purity_fraction}",
                        relevant_reference="Tested purity may differ from legacy/non-HUID stamp due to solder (tanka) or wear",
                        source="Metallurgical Assay Comparison",
                        customer_impact="Lower tested purity reduces fine gold payout compared to nominal karat expectation.",
                        risk_indicator="MEDIUM",
                        explanation="Tested purity is noticeably lower than the nominal karat stamped/claimed on the piece.",
                        recommended_follow_up="Show the XRF/assay readout clearly to the customer and document whether solder joints affected average reading.",
                    )
                )

    # 3. Deduction checks (never assume universal %, check disclosure & unusually high deductions)
    checks_run += 1
    undisclosed = [d for d in inp.deductions if not d.get("disclosed_to_customer", True)]
    if undisclosed:
        findings.append(
            FairnessFinding(
                code="UNDISCLOSED_DEDUCTION",
                category="Disclosure",
                declared_value=f"{len(undisclosed)} undisclosed line item(s)",
                relevant_reference="All deductions must be itemized and disclosed before settlement",
                source="Fairness Transparency Rule",
                customer_impact="Customer would see an unexpected reduction in final payout.",
                risk_indicator="HIGH",
                explanation="One or more deductions are marked as not disclosed to the customer.",
                recommended_follow_up="Make all melting, solder, or handling deductions explicit on the customer mirror.",
            )
        )

    if inp.indicative_gold_value_inr and inp.indicative_gold_value_inr > 0:
        total_ded = sum(Decimal(str(d.get("amount_inr", 0))) for d in inp.deductions)
        ded_pct = (total_ded / inp.indicative_gold_value_inr) * Decimal("100")
        checks_run += 1
        if ded_pct > eff_ded_thresh:
            findings.append(
                FairnessFinding(
                    code="ELEVATED_DEDUCTION_PERCENTAGE",
                    category="Deduction Review",
                    declared_value=f"₹{total_ded:.2f} ({ded_pct:.2f}% of indicative gold value)",
                    relevant_reference="Deductions vary by ornament type, solder content, and assay method; no universal fixed % exists",
                    source=f"Jewelers Promise Deduction Threshold Advisory (>{eff_ded_thresh}%)",
                    customer_impact=f"Deductions reduce indicative gold value by {ded_pct:.2f}%.",
                    risk_indicator="HIGH" if ded_pct > (eff_ded_thresh * Decimal("2")) else "MEDIUM",
                    explanation=(
                        f"Total declared deductions equal {ded_pct:.2f}% of indicative gold value. "
                        "While high solder/impurity loss can occur in certain older ornaments, a clear itemised explanation is recommended."
                    ),
                    recommended_follow_up="Provide specific itemised rationale (e.g., melting loss vs tanka solder) and attach post-melt weight evidence if melted.",
                )
            )

    # 4. Gold Rate Status & Staleness
    checks_run += 1
    if inp.rate_status in ("DEMO", "CACHED") or inp.is_rate_stale:
        findings.append(
            FairnessFinding(
                code="RATE_SOURCE_ADVISORY",
                category="Gold Rate Provenance",
                declared_value=f"Status={inp.rate_status or 'UNKNOWN'}, Stale={inp.is_rate_stale}",
                relevant_reference="Live or freshly confirmed store rate recommended for final settlement",
                source="Gold Rate Engine Provenance Policy",
                customer_impact="Valuation uses a simulated, cached, or stale gold rate.",
                risk_indicator="MEDIUM" if inp.rate_status == "CACHED" or inp.is_rate_stale else "LOW",
                explanation=f"Applicable rate status is {inp.rate_status or 'unspecified'}"
                + (" and marked stale." if inp.is_rate_stale else "."),
                recommended_follow_up="Confirm current store board rate or connect a live feed before issuing final certificate.",
            )
        )

    # 5. Evidence coverage
    checks_run += 1
    required_evidence = {"WEIGHT_DISPLAY"}
    if inp.transaction_type in ("OLD_GOLD_BUY", "EXCHANGE"):
        required_evidence.add("PURITY_TEST_DISPLAY")
    missing_ev = sorted(required_evidence - set(inp.evidence_categories))
    if missing_ev:
        findings.append(
            FairnessFinding(
                code="EVIDENCE_GAP",
                category="Evidence Documentation",
                declared_value=f"Present: {inp.evidence_categories or ['None']}",
                relevant_reference=f"Recommended categories: {sorted(required_evidence)}",
                source="Transaction Evidence Checklist",
                customer_impact="Fewer visual records available on the customer QR mirror and Digital Gold Twin.",
                risk_indicator="MEDIUM",
                explanation=f"Missing recommended photographic evidence categories: {', '.join(missing_ev)}.",
                recommended_follow_up="Capture scale weight display and purity readout photos via Evidence Capture (noting photos do not replace physical calibration).",
            )
        )

    # 6. Configurable GST policy check on Exchange / New Sale
    if inp.transaction_type in ("NEW_JEWELLERY_SALE", "EXCHANGE") and inp.taxable_value_inr > 0:
        checks_run += 1
        expected_gst = (inp.taxable_value_inr * eff_gst_rate).quantize(Decimal("0.01"))
        gst_pct_label = (eff_gst_rate * Decimal("100")).normalize()
        if abs(expected_gst - inp.gst_total_inr) > eff_gst_tol:
            findings.append(
                FairnessFinding(
                    code="GST_CALCULATION_MISMATCH",
                    category=f"Tax Policy ({eff_policy_ver})",
                    declared_value=f"GST ₹{inp.gst_total_inr} on taxable ₹{inp.taxable_value_inr}",
                    relevant_reference=f"{gst_pct_label}% GST on full taxable value of new jewellery (before deducting exchange credit)",
                    source=f"Jewelers Promise GST Policy ({eff_policy_ver})",
                    customer_impact=f"GST amount does not match {gst_pct_label}% of declared taxable value.",
                    risk_indicator="HIGH",
                    explanation=f"Computed GST deviates from {gst_pct_label}% of the new jewellery taxable value.",
                    recommended_follow_up="Verify whether GST was calculated on full new jewellery value prior to exchange credit deduction.",
                )
            )

    # 7. Conservation of Mass variance
    if inp.has_unexplained_mass_variance:
        checks_run += 1
        findings.append(
            FairnessFinding(
                code="UNEXPLAINED_MASS_VARIANCE",
                category="Conservation of Mass",
                declared_value=f"Variance: {inp.mass_variance_g} g",
                relevant_reference="Initial gross = non-gold + recovered gold + sampling + residue +/- uncertainty",
                source="Mass Conservation Ledger",
                customer_impact="Unreconciled weight difference observed between initial and post-melt/processed records.",
                risk_indicator="MEDIUM",
                explanation="Recorded material weights show an unexplained variance outside normal measurement uncertainty.",
                recommended_follow_up="Investigate residue, stone dust, or scale tare uncertainty and document findings neutrally.",
            )
        )

    if any(f.risk_indicator == "HIGH" for f in findings):
        overall = "HIGH"
    elif any(f.risk_indicator == "MEDIUM" for f in findings):
        overall = "MEDIUM"
    else:
        overall = "LOW"

    passed = max(0, checks_run - len(findings))
    summary = (
        f"Deterministic pre-audit completed {checks_run} check(s): {passed} passed, {len(findings)} advisory/flag(s). "
        f"Overall risk indicator: {overall}. Flags highlight transparency or documentation items for review and do not imply misconduct."
    )

    return FairnessAuditReport(
        overall_risk=overall,
        passed_checks=passed,
        total_checks=checks_run,
        findings=findings,
        neutral_summary=summary,
    )
