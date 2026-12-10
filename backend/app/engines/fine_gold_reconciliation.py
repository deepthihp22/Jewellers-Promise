"""Deterministic Fine-Gold Karigar Reconciliation Engine (Decimal arithmetic ONLY)."""

from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from app.engines.fairness_auditor import (
    FairnessAuditInput,
    FairnessAuditReport,
    FairnessFinding,
    KARAT_TO_NOMINAL_FRACTION,
    run_deterministic_fairness_audit,
)
from app.engines.old_gold_valuation import PURITY_QUANT, quantize_money, quantize_weight


def karat_to_purity_fraction(karat: str) -> Decimal:
    """Convert standard karat label (e.g. '22K') to a Decimal purity fraction."""
    key = karat.strip().upper()
    if key not in KARAT_TO_NOMINAL_FRACTION:
        raise ValueError(
            f"Unsupported purity karat '{karat}'. Allowed: {sorted(KARAT_TO_NOMINAL_FRACTION.keys())}"
        )
    return KARAT_TO_NOMINAL_FRACTION[key]


def _validate_purity_fraction(value: Decimal, field_name: str) -> Decimal:
    if value <= Decimal("0") or value > Decimal("1"):
        raise ValueError(
            f"{field_name} must be a purity fraction in (0, 1] (e.g. 0.9160 for 22K), got {value}."
        )
    return value.quantize(PURITY_QUANT, rounding=ROUND_HALF_UP)


class FineGoldReconciliationInput(BaseModel):
    issued_gross_weight_g: Decimal = Field(..., gt=Decimal("0"))
    issued_purity: Decimal = Field(..., gt=Decimal("0"), le=Decimal("1"))
    returned_gross_weight_g: Decimal = Field(..., ge=Decimal("0"))
    returned_purity: Decimal = Field(..., gt=Decimal("0"), le=Decimal("1"))
    recovered_scrap_weight_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    recovered_scrap_purity: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    documented_process_loss_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    documented_loss_purity: Optional[Decimal] = Field(default=None, gt=Decimal("0"), le=Decimal("1"))
    allowed_wastage_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    gold_rate_per_gram_inr: Decimal = Field(..., gt=Decimal("0"))
    tolerance_g: Decimal = Field(default=Decimal("0.0500"), ge=Decimal("0"))

    @field_validator("issued_purity", "returned_purity", "recovered_scrap_purity", "documented_loss_purity")
    @classmethod
    def check_purity_fraction(cls, v: Optional[Decimal], info) -> Optional[Decimal]:
        if v is None:
            return None
        return _validate_purity_fraction(v, info.field_name)

    @model_validator(mode="after")
    def validate_physical_bounds(self):
        if self.documented_process_loss_g > self.issued_gross_weight_g:
            raise ValueError("Documented process loss cannot exceed issued gross weight.")
        if self.allowed_wastage_g > self.issued_gross_weight_g:
            raise ValueError("Allowed wastage cannot exceed issued gross weight.")
        if (
            self.returned_gross_weight_g == Decimal("0")
            and self.recovered_scrap_weight_g == Decimal("0")
            and self.documented_process_loss_g == Decimal("0")
        ):
            raise ValueError(
                "At least one of returned ornament weight, recovered scrap, or documented process loss must be > 0."
            )
        return self


ReconciliationStatus = Literal[
    "RECONCILED_EXACT",
    "RECONCILED_WITHIN_TOLERANCE",
    "RECONCILED_WITHIN_WASTAGE",
    "INVESTIGATION_SHORTAGE",
    "INVESTIGATION_SURPLUS",
]
VarianceDirection = Literal["BALANCED", "SHORTAGE", "SURPLUS"]


class FineGoldReconciliationResult(BaseModel):
    issued_gross_weight_g: Decimal
    issued_purity: Decimal
    issued_fine_gold_g: Decimal

    returned_gross_weight_g: Decimal
    returned_purity: Decimal
    returned_fine_gold_g: Decimal

    recovered_scrap_weight_g: Decimal
    recovered_scrap_purity: Decimal
    recovered_scrap_fine_gold_g: Decimal

    documented_process_loss_g: Decimal
    documented_loss_purity: Decimal
    valid_documented_fine_gold_loss_g: Decimal

    accounted_fine_gold_g: Decimal
    allowed_wastage_g: Decimal
    allowed_wastage_fine_gold_g: Decimal
    tolerance_g: Decimal

    unexplained_variance_g: Decimal
    excess_shortage_fine_gold_g: Decimal
    abs_unexplained_variance_mg: int
    variance_direction: VarianceDirection
    variance_percentage: Decimal
    gold_rate_per_gram_inr: Decimal
    inr_impact: Decimal

    reconciliation_status: ReconciliationStatus
    investigation_flag: bool
    investigation_finding: Optional[FairnessFinding] = None
    fairness_audit: FairnessAuditReport
    neutral_explanation: str


def reconcile_fine_gold(inp: FineGoldReconciliationInput) -> FineGoldReconciliationResult:
    """Compute deterministic fine-gold conservation reconciliation for a Karigar job."""
    issued_gross = quantize_weight(inp.issued_gross_weight_g)
    issued_purity = _validate_purity_fraction(inp.issued_purity, "issued_purity")
    issued_fine = quantize_weight(issued_gross * issued_purity)

    returned_gross = quantize_weight(inp.returned_gross_weight_g)
    returned_purity = _validate_purity_fraction(inp.returned_purity, "returned_purity")
    returned_fine = quantize_weight(returned_gross * returned_purity)

    scrap_weight = quantize_weight(inp.recovered_scrap_weight_g)
    scrap_purity = (
        _validate_purity_fraction(inp.recovered_scrap_purity, "recovered_scrap_purity")
        if inp.recovered_scrap_purity is not None
        else issued_purity
    )
    scrap_fine = quantize_weight(scrap_weight * scrap_purity)

    doc_loss_weight = quantize_weight(inp.documented_process_loss_g)
    doc_loss_purity = (
        _validate_purity_fraction(inp.documented_loss_purity, "documented_loss_purity")
        if inp.documented_loss_purity is not None
        else issued_purity
    )
    valid_doc_loss_fine = quantize_weight(doc_loss_weight * doc_loss_purity)

    accounted_fine = quantize_weight(returned_fine + scrap_fine + valid_doc_loss_fine)
    unexplained_variance = quantize_weight(issued_fine - accounted_fine)

    allowed_wastage = quantize_weight(inp.allowed_wastage_g)
    allowed_wastage_fine = quantize_weight(allowed_wastage * issued_purity)
    tolerance = quantize_weight(inp.tolerance_g)
    rate = quantize_money(inp.gold_rate_per_gram_inr)

    abs_variance = abs(unexplained_variance)
    abs_variance_mg = int((abs_variance * Decimal("1000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    variance_pct = ((abs_variance / issued_fine) * Decimal("100")).quantize(
        Decimal("0.001"), rounding=ROUND_HALF_UP
    )
    inr_impact = quantize_money(unexplained_variance * rate)

    # Signed variance handling:
    # - Positive variance (> 0) = shortage (issued_fine > accounted_fine).
    #   Allowed wastage + tolerance applies only to shortage.
    # - Negative variance (< 0) = surplus (accounted_fine > issued_fine).
    #   Surplus is never masked by allowed wastage; any surplus beyond tolerance triggers review.
    if unexplained_variance > Decimal("0"):
        excess_shortage = quantize_weight(max(Decimal("0"), unexplained_variance - allowed_wastage_fine))
    else:
        excess_shortage = Decimal("0.0000")

    if unexplained_variance == Decimal("0"):
        direction: VarianceDirection = "BALANCED"
        status_label: ReconciliationStatus = "RECONCILED_EXACT"
        investigation_flag = False
        explanation = (
            f"Exact fine-gold balance: {issued_fine} g issued equals {accounted_fine} g accounted "
            f"(returned {returned_fine} g + scrap {scrap_fine} g + documented loss {valid_doc_loss_fine} g)."
        )
    elif unexplained_variance > Decimal("0"):
        if abs_variance <= tolerance:
            direction = "BALANCED"
            status_label = "RECONCILED_WITHIN_TOLERANCE"
            investigation_flag = False
            explanation = (
                f"Fine-gold shortage of {unexplained_variance} g ({abs_variance_mg} mg, {variance_pct}%) "
                f"is within configured tolerance (±{tolerance} g)."
            )
        elif unexplained_variance <= (allowed_wastage_fine + tolerance):
            direction = "SHORTAGE"
            status_label = "RECONCILED_WITHIN_WASTAGE"
            investigation_flag = False
            explanation = (
                f"Fine-gold shortage of {unexplained_variance} g ({abs_variance_mg} mg, {variance_pct}%) "
                f"is within allowed wastage ({allowed_wastage_fine} g fine) plus tolerance ({tolerance} g)."
            )
        else:
            direction = "SHORTAGE"
            status_label = "INVESTIGATION_SHORTAGE"
            investigation_flag = True
            explanation = (
                f"Fine-gold shortage of {unexplained_variance} g ({abs_variance_mg} mg, {variance_pct}%, "
                f"INR {inr_impact}) exceeds allowed wastage ({allowed_wastage_fine} g fine) plus tolerance ({tolerance} g). "
                "Flagged for neutral joint review (verify scale calibration, bench dust recovery, or assay)."
            )
    else:
        # Negative variance: surplus (accounted_fine > issued_fine)
        if abs_variance <= tolerance:
            direction = "BALANCED"
            status_label = "RECONCILED_WITHIN_TOLERANCE"
            investigation_flag = False
            explanation = (
                f"Fine-gold surplus of {unexplained_variance} g ({abs_variance_mg} mg, {variance_pct}%) "
                f"is within configured tolerance (±{tolerance} g)."
            )
        else:
            direction = "SURPLUS"
            status_label = "INVESTIGATION_SURPLUS"
            investigation_flag = True
            explanation = (
                f"Fine-gold surplus of {unexplained_variance} g ({abs_variance_mg} mg, {variance_pct}%, "
                f"INR {inr_impact}) exceeds tolerance (±{tolerance} g). "
                "Flagged for neutral joint review (verify solder/alloy addition, purity test, or scale tare)."
            )

    # Integrate fairness_auditor.py
    fairness_report = run_deterministic_fairness_audit(
        FairnessAuditInput(
            transaction_type="EXCHANGE",
            gross_weight_g=issued_gross,
            stone_weight_g=Decimal("0"),
            other_non_gold_weight_g=Decimal("0"),
            net_gold_weight_g=issued_gross,
            tested_purity_fraction=issued_purity,
            rate_status="MANUAL",
            indicative_gold_value_inr=quantize_money(issued_fine * rate),
            has_unexplained_mass_variance=investigation_flag,
            mass_variance_g=unexplained_variance,
        )
    )

    finding: Optional[FairnessFinding] = None
    if investigation_flag:
        finding = FairnessFinding(
            code=f"KARIGAR_FINE_GOLD_{direction}",
            category="Fine-Gold Conservation",
            declared_value=f"{unexplained_variance} g fine ({abs_variance_mg} mg, {variance_pct}%)",
            relevant_reference=(
                f"Allowed wastage {allowed_wastage_fine} g fine; tolerance ±{tolerance} g"
                if direction == "SHORTAGE"
                else f"Surplus threshold ±{tolerance} g fine"
            ),
            source="Deterministic Fine-Gold Reconciliation Engine",
            customer_impact=f"INR {abs(inr_impact)} fine-gold valuation difference requires joint sign-off.",
            risk_indicator="HIGH" if abs_variance > (allowed_wastage_fine + tolerance * Decimal("2")) else "MEDIUM",
            explanation=explanation,
            recommended_follow_up=(
                "Conduct joint physical check of finished piece, bench filings/dust, and XRF/touchstone purity before settlement."
            ),
        )

    return FineGoldReconciliationResult(
        issued_gross_weight_g=issued_gross,
        issued_purity=issued_purity,
        issued_fine_gold_g=issued_fine,
        returned_gross_weight_g=returned_gross,
        returned_purity=returned_purity,
        returned_fine_gold_g=returned_fine,
        recovered_scrap_weight_g=scrap_weight,
        recovered_scrap_purity=scrap_purity,
        recovered_scrap_fine_gold_g=scrap_fine,
        documented_process_loss_g=doc_loss_weight,
        documented_loss_purity=doc_loss_purity,
        valid_documented_fine_gold_loss_g=valid_doc_loss_fine,
        accounted_fine_gold_g=accounted_fine,
        allowed_wastage_g=allowed_wastage,
        allowed_wastage_fine_gold_g=allowed_wastage_fine,
        tolerance_g=tolerance,
        unexplained_variance_g=unexplained_variance,
        excess_shortage_fine_gold_g=excess_shortage,
        abs_unexplained_variance_mg=abs_variance_mg,
        variance_direction=direction,
        variance_percentage=variance_pct,
        gold_rate_per_gram_inr=rate,
        inr_impact=inr_impact,
        reconciliation_status=status_label,
        investigation_flag=investigation_flag,
        investigation_finding=finding,
        fairness_audit=fairness_report,
        neutral_explanation=explanation,
    )
