"""Indicative Buyback Simulator Engine (Decimal arithmetic, non-binding disclaimers)."""

from decimal import Decimal, ROUND_HALF_UP
from pydantic import BaseModel, Field

from app.engines.old_gold_valuation import quantize_money, quantize_weight


SIMULATOR_DISCLAIMER = (
    "HYPOTHETICAL SIMULATION ONLY: This estimate illustrates potential buyback value under a user-supplied "
    "hypothetical future gold rate and deduction assumption. It is NOT a contractual rate lock, financial advice, "
    "or a guaranteed future price or return."
)


class BuybackSimulationInput(BaseModel):
    fine_gold_g: Decimal = Field(..., gt=Decimal("0"))
    current_rate_per_gram_inr: Decimal = Field(..., gt=Decimal("0"))
    hypothetical_future_rate_per_gram_inr: Decimal = Field(..., gt=Decimal("0"))
    deduction_percent: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("50"))


class BuybackSimulationResult(BaseModel):
    fine_gold_g: Decimal
    current_rate_per_gram_inr: Decimal
    hypothetical_future_rate_per_gram_inr: Decimal
    deduction_percent: Decimal
    current_gross_value_inr: Decimal
    current_deduction_inr: Decimal
    current_indicative_value_inr: Decimal
    hypothetical_future_gross_value_inr: Decimal
    hypothetical_future_deduction_inr: Decimal
    hypothetical_future_value_inr: Decimal
    projected_delta_inr: Decimal
    projected_delta_percent: Decimal
    is_contractual_rate_lock: bool = False
    disclaimer: str = SIMULATOR_DISCLAIMER


def simulate_buyback(payload: BuybackSimulationInput) -> BuybackSimulationResult:
    fine_g = quantize_weight(payload.fine_gold_g)
    curr_rate = quantize_money(payload.current_rate_per_gram_inr)
    fut_rate = quantize_money(payload.hypothetical_future_rate_per_gram_inr)
    ded_pct = payload.deduction_percent.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    curr_gross = quantize_money(fine_g * curr_rate)
    curr_ded = quantize_money(curr_gross * (ded_pct / Decimal("100")))
    curr_net = quantize_money(curr_gross - curr_ded)

    fut_gross = quantize_money(fine_g * fut_rate)
    fut_ded = quantize_money(fut_gross * (ded_pct / Decimal("100")))
    fut_net = quantize_money(fut_gross - fut_ded)

    delta_inr = quantize_money(fut_net - curr_net)
    delta_pct = (
        ((delta_inr / curr_net) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if curr_net > Decimal("0")
        else Decimal("0.00")
    )

    return BuybackSimulationResult(
        fine_gold_g=fine_g,
        current_rate_per_gram_inr=curr_rate,
        hypothetical_future_rate_per_gram_inr=fut_rate,
        deduction_percent=ded_pct,
        current_gross_value_inr=curr_gross,
        current_deduction_inr=curr_ded,
        current_indicative_value_inr=curr_net,
        hypothetical_future_gross_value_inr=fut_gross,
        hypothetical_future_deduction_inr=fut_ded,
        hypothetical_future_value_inr=fut_net,
        projected_delta_inr=delta_inr,
        projected_delta_percent=delta_pct,
    )
