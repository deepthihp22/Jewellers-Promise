"""Deterministic Old-Gold Valuation Engine using Decimal arithmetic ONLY."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


# Conversion factors to grams (exact Decimal constants)
UNIT_TO_GRAMS: Dict[str, Decimal] = {
    "g": Decimal("1"),
    "gram": Decimal("1"),
    "grams": Decimal("1"),
    "mg": Decimal("0.001"),
    "tola": Decimal("11.6638038"),  # Standard Indian Tola (180 troy grains)
    "sovereign": Decimal("8.0000"),  # Indian Sovereign (8g)
}

MONEY_QUANT = Decimal("0.01")
WEIGHT_QUANT = Decimal("0.0001")
PURITY_QUANT = Decimal("0.0001")


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def quantize_weight(value: Decimal) -> Decimal:
    return value.quantize(WEIGHT_QUANT, rounding=ROUND_HALF_UP)


def to_grams(value: Decimal, unit: str) -> Decimal:
    key = unit.lower().strip()
    if key not in UNIT_TO_GRAMS:
        raise ValueError(f"Unsupported weight unit '{unit}'. Allowed: {sorted(UNIT_TO_GRAMS.keys())}")
    return quantize_weight(value * UNIT_TO_GRAMS[key])


class ExplicitDeductionInput(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    deduction_type: Literal["MELTING", "TANKA_SOLDER", "IMPURITY", "HANDLING", "OTHER"] = "OTHER"
    amount_inr: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    percentage_of_gold_value: Optional[Decimal] = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    disclosed_to_customer: bool = True
    reason: Optional[str] = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_exactly_one_mode(self):
        if self.amount_inr is None and self.percentage_of_gold_value is None:
            raise ValueError("Each deduction must specify either amount_inr or percentage_of_gold_value.")
        if self.amount_inr is not None and self.percentage_of_gold_value is not None:
            raise ValueError("Specify either amount_inr or percentage_of_gold_value, not both.")
        return self


class OldGoldValuationInput(BaseModel):
    gross_weight: Decimal = Field(..., gt=Decimal("0"), description="Gross weight in specified weight_unit")
    weight_unit: str = Field(default="g")
    stone_weight: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    other_non_gold_weight: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    # Tested purity kept strictly separate from hallmark claim
    tested_purity_value: Decimal = Field(
        ...,
        gt=Decimal("0"),
        description="Tested purity as fraction (e.g. 0.916), percentage (e.g. 91.6), or per-mille (e.g. 916)",
    )
    tested_purity_format: Literal["FRACTION", "PERCENT", "MILLE"] = "FRACTION"
    hallmark_claimed_karat: Optional[str] = Field(
        default=None,
        description="Optional claimed/stamped hallmark (kept separate from tested purity)",
    )
    applicable_rate_per_gram: Decimal = Field(
        ...,
        gt=Decimal("0"),
        description="24K fine gold rate per gram in INR (or applicable fine gold benchmark)",
    )
    rate_status: Literal["LIVE", "CACHED", "MANUAL", "DEMO"] = "DEMO"
    deductions: List[ExplicitDeductionInput] = Field(default_factory=list)
    other_disclosed_charges_inr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))

    @field_validator("weight_unit")
    @classmethod
    def check_unit(cls, v: str) -> str:
        if v.lower().strip() not in UNIT_TO_GRAMS:
            raise ValueError(f"Unsupported weight unit '{v}'.")
        return v.lower().strip()

    @model_validator(mode="after")
    def validate_purity_and_weights(self):
        # Validate purity range per format
        if self.tested_purity_format == "FRACTION":
            if not (Decimal("0") < self.tested_purity_value <= Decimal("1")):
                raise ValueError("Tested purity fraction must be > 0 and <= 1.0000.")
        elif self.tested_purity_format == "PERCENT":
            if not (Decimal("0") < self.tested_purity_value <= Decimal("100")):
                raise ValueError("Tested purity percentage must be > 0 and <= 100.")
        elif self.tested_purity_format == "MILLE":
            if not (Decimal("0") < self.tested_purity_value <= Decimal("1000")):
                raise ValueError("Tested purity per-mille must be > 0 and <= 1000.")

        gross_g = to_grams(self.gross_weight, self.weight_unit)
        stone_g = to_grams(self.stone_weight, self.weight_unit)
        other_g = to_grams(self.other_non_gold_weight, self.weight_unit)
        if stone_g + other_g >= gross_g:
            raise ValueError(
                "Removed non-gold weight (stone + other) must be strictly less than gross weight."
            )
        return self


class ComputedDeduction(BaseModel):
    label: str
    deduction_type: str
    amount_inr: Decimal
    percentage_of_gold_value: Decimal
    disclosed_to_customer: bool
    reason: Optional[str] = None


class OldGoldValuationResult(BaseModel):
    weight_unit_input: str
    original_gross_weight_input: Decimal
    original_gross_weight_g: Decimal
    stone_weight_g: Decimal
    other_non_gold_weight_g: Decimal
    removed_non_gold_weight_g: Decimal
    net_gold_weight_g: Decimal
    tested_purity_fraction: Decimal
    tested_purity_percent: Decimal
    purity_conversion_rule: str
    hallmark_claimed_karat: Optional[str]
    fine_gold_content_g: Decimal
    applicable_rate_per_gram_inr: Decimal
    rate_status: str
    indicative_gold_value_inr: Decimal
    deductions: List[ComputedDeduction]
    deductions_total_inr: Decimal
    other_disclosed_charges_inr: Decimal
    net_exchange_value_inr: Decimal
    rounding_rule: str = "ROUND_HALF_UP (2 decimal places INR, 4 decimal places grams/purity)"
    calculation_steps: List[str]

    @property
    def total_deductions_inr(self) -> Decimal:
        return self.deductions_total_inr

    @property
    def final_payout_inr(self) -> Decimal:
        return self.net_exchange_value_inr

    @property
    def formula_steps(self) -> List[str]:
        return self.calculation_steps


def normalize_purity_fraction(value: Decimal, fmt: str) -> Decimal:
    try:
        if fmt == "FRACTION":
            frac = value
        elif fmt == "PERCENT":
            frac = value / Decimal("100")
        elif fmt == "MILLE":
            frac = value / Decimal("1000")
        else:
            raise ValueError(f"Unsupported purity format: {fmt}")
    except InvalidOperation as exc:
        raise ValueError("Invalid numeric purity value.") from exc

    if frac <= Decimal("0") or frac > Decimal("1"):
        raise ValueError("Normalized purity fraction must lie in (0, 1].")
    return frac.quantize(PURITY_QUANT, rounding=ROUND_HALF_UP)


def calculate_old_gold_valuation(payload: OldGoldValuationInput) -> OldGoldValuationResult:
    """
    Execute deterministic old-gold valuation:
      Net gold weight = Gross weight - verified non-gold weight
      Fine gold content = Net gold weight * tested purity fraction
      Indicative gold value = Fine gold content * applicable rate
      Final payout = Indicative gold value - disclosed deductions - other disclosed charges
    """
    gross_g = to_grams(payload.gross_weight, payload.weight_unit)
    stone_g = to_grams(payload.stone_weight, payload.weight_unit)
    other_non_gold_g = to_grams(payload.other_non_gold_weight, payload.weight_unit)
    removed_g = quantize_weight(stone_g + other_non_gold_g)
    net_g = quantize_weight(gross_g - removed_g)

    purity_frac = normalize_purity_fraction(payload.tested_purity_value, payload.tested_purity_format)
    purity_pct = (purity_frac * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    conversion_rule_map = {
        "FRACTION": "FRACTION (direct)",
        "PERCENT": "PERCENT (value / 100)",
        "MILLE": "MILLE (value / 1000)",
    }
    conversion_rule = conversion_rule_map[payload.tested_purity_format]

    fine_gold_g = quantize_weight(net_g * purity_frac)
    rate_inr = quantize_money(payload.applicable_rate_per_gram)
    indicative_value = quantize_money(fine_gold_g * rate_inr)

    computed_deductions: List[ComputedDeduction] = []
    total_deductions = Decimal("0.00")

    for d in payload.deductions:
        if d.amount_inr is not None:
            amt = quantize_money(d.amount_inr)
            pct = (
                ((amt / indicative_value) * Decimal("100")).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                if indicative_value > Decimal("0")
                else Decimal("0.000")
            )
        else:
            pct_input = d.percentage_of_gold_value or Decimal("0")
            amt = quantize_money(indicative_value * (pct_input / Decimal("100")))
            pct = pct_input.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

        total_deductions = quantize_money(total_deductions + amt)
        computed_deductions.append(
            ComputedDeduction(
                label=d.label,
                deduction_type=d.deduction_type,
                amount_inr=amt,
                percentage_of_gold_value=pct,
                disclosed_to_customer=d.disclosed_to_customer,
                reason=d.reason,
            )
        )

    other_charges = quantize_money(payload.other_disclosed_charges_inr)
    total_subtracted = quantize_money(total_deductions + other_charges)

    if total_subtracted > indicative_value:
        raise ValueError(
            f"Excessive deductions: total deductions & charges (₹{total_subtracted}) "
            f"exceed indicative gold value (₹{indicative_value})."
        )

    final_payout = quantize_money(indicative_value - total_subtracted)

    steps = [
        f"1. Convert weights to grams: Gross = {gross_g} g, Stone = {stone_g} g, Other non-gold = {other_non_gold_g} g.",
        f"2. Net gold weight = {gross_g} g - {removed_g} g = {net_g} g.",
        f"3. Fine gold content = {net_g} g × {purity_frac} ({purity_pct}%) = {fine_gold_g} g.",
        f"4. Indicative gold value = {fine_gold_g} g × ₹{rate_inr}/g ({payload.rate_status}) = ₹{indicative_value}.",
        f"5. Final payout = ₹{indicative_value} - ₹{total_deductions} (deductions) - ₹{other_charges} (disclosed charges) = ₹{final_payout}.",
    ]

    return OldGoldValuationResult(
        weight_unit_input=payload.weight_unit,
        original_gross_weight_input=payload.gross_weight,
        original_gross_weight_g=gross_g,
        stone_weight_g=stone_g,
        other_non_gold_weight_g=other_non_gold_g,
        removed_non_gold_weight_g=removed_g,
        net_gold_weight_g=net_g,
        tested_purity_fraction=purity_frac,
        tested_purity_percent=purity_pct,
        purity_conversion_rule=conversion_rule,
        hallmark_claimed_karat=payload.hallmark_claimed_karat,
        fine_gold_content_g=fine_gold_g,
        applicable_rate_per_gram_inr=rate_inr,
        rate_status=payload.rate_status,
        indicative_gold_value_inr=indicative_value,
        deductions=computed_deductions,
        deductions_total_inr=total_deductions,
        other_disclosed_charges_inr=other_charges,
        net_exchange_value_inr=final_payout,
        calculation_steps=steps,
    )
