"""Conservation-of-Mass Material Tracking Engine (Decimal arithmetic)."""

from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field, model_validator

from app.engines.old_gold_valuation import quantize_weight


class MassConservationInput(BaseModel):
    initial_gross_weight_g: Decimal = Field(..., gt=Decimal("0"))
    stone_weight_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    other_non_gold_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    recovered_gold_after_melt_g: Decimal = Field(..., ge=Decimal("0"))
    sampling_weight_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    residue_slag_g: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    measurement_uncertainty_g: Decimal = Field(default=Decimal("0.0500"), ge=Decimal("0"))

    @model_validator(mode="after")
    def validate_non_gold(self):
        if self.stone_weight_g + self.other_non_gold_g > self.initial_gross_weight_g:
            raise ValueError("Non-gold weights cannot exceed initial gross weight.")
        return self


class MassConservationResult(BaseModel):
    initial_gross_weight_g: Decimal
    expected_net_gold_before_melt_g: Decimal
    total_accounted_output_g: Decimal
    unexplained_difference_g: Decimal
    unexplained_percent_of_gross: Decimal
    within_uncertainty_tolerance: bool
    investigation_flagged: bool
    status_label: str
    neutral_note: str


def evaluate_mass_conservation(payload: MassConservationInput) -> MassConservationResult:
    gross = quantize_weight(payload.initial_gross_weight_g)
    stone = quantize_weight(payload.stone_weight_g)
    non_gold = quantize_weight(payload.other_non_gold_g)
    expected_net = quantize_weight(gross - stone - non_gold)

    accounted = quantize_weight(
        stone
        + non_gold
        + payload.recovered_gold_after_melt_g
        + payload.sampling_weight_g
        + payload.residue_slag_g
    )
    diff = quantize_weight(gross - accounted)
    abs_diff = abs(diff)
    pct = ((abs_diff / gross) * Decimal("100")).quantize(Decimal("0.001"))

    tolerance = quantize_weight(payload.measurement_uncertainty_g)
    within_tol = abs_diff <= tolerance
    flagged = not within_tol

    if within_tol:
        status_label = "RECONCILED_WITHIN_UNCERTAINTY"
        note = (
            f"Mass difference of {diff} g is within declared measurement uncertainty (±{tolerance} g)."
        )
    else:
        status_label = "VARIANCE_FOR_INVESTIGATION"
        note = (
            f"Unexplained difference of {diff} g ({pct}% of gross) exceeds declared uncertainty (±{tolerance} g). "
            "Flagged for neutral physical verification (check scale tare, dust/slag recovery, or unrecorded moisture/wax)."
        )

    return MassConservationResult(
        initial_gross_weight_g=gross,
        expected_net_gold_before_melt_g=expected_net,
        total_accounted_output_g=accounted,
        unexplained_difference_g=diff,
        unexplained_percent_of_gross=pct,
        within_uncertainty_tolerance=within_tol,
        investigation_flagged=flagged,
        status_label=status_label,
        neutral_note=note,
    )
