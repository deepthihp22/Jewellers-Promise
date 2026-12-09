"""
New Jewellery Billing & Configurable GST Policy Engine (Decimal arithmetic ONLY).

GST Policy (versioned, configurable; default policy v1, pending accountant/CBIC review):
1. Standard New Jewellery Sale & Old Gold Exchange:
   - Outward supply of new gold jewellery attracts configured GST (default 3%: 1.5% CGST + 1.5% SGST
     for intra-state, or 3% IGST for inter-state) on the FULL taxable transaction value (metal value +
     making charges + other taxable charges).
   - Old gold exchanged by a consumer acts as consideration in kind; its agreed valuation is deducted
     AFTER calculating GST on the full new jewellery value.
2. Second-hand Jewellery Margin Scheme (Rule 32(5) mode):
   - Applies ONLY when old jewellery is resold as-is (or after minor cleaning/polishing without melting
     into new jewellery) and no ITC was availed on purchase.
   - Taxable margin = max(0, Selling Price - Purchase Price); configured GST applies on the margin.
"""

from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.engines.old_gold_valuation import quantize_money, quantize_weight


class NewJewelleryBillingInput(BaseModel):
    gold_weight_g: Decimal = Field(..., gt=Decimal("0"))
    purity_karat: Literal["24K", "22K", "18K", "14K", "9K"] = "22K"
    applicable_rate_per_gram: Decimal = Field(
        ..., gt=Decimal("0"), description="Rate per gram for the selected purity karat"
    )
    rate_status: Literal["LIVE", "CACHED", "MANUAL", "DEMO"] = "DEMO"
    making_charge_type: Literal["PER_GRAM", "PERCENTAGE", "FLAT", "NONE"] = "PERCENTAGE"
    making_charge_value: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    other_disclosed_charges_inr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    exchange_credit_inr: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        description="Separate old-gold valuation credit applied AFTER GST per configured tax policy",
    )
    supply_scope: Literal["INTRA_STATE", "INTER_STATE"] = "INTRA_STATE"
    billing_mode: Literal["STANDARD_NEW_JEWELLERY", "SECOND_HAND_MARGIN_RULE_32_5"] = (
        "STANDARD_NEW_JEWELLERY"
    )
    original_purchase_cost_for_margin_inr: Optional[Decimal] = Field(
        default=None,
        ge=Decimal("0"),
        description="Required only for Rule 32(5) as-is second-hand resale without melting",
    )

    @model_validator(mode="after")
    def validate_margin_mode(self):
        if (
            self.billing_mode == "SECOND_HAND_MARGIN_RULE_32_5"
            and self.original_purchase_cost_for_margin_inr is None
        ):
            raise ValueError(
                "original_purchase_cost_for_margin_inr is required for CGST Rule 32(5) Margin Scheme."
            )
        return self


class NewJewelleryBillingResult(BaseModel):
    gold_weight_g: Decimal
    purity_karat: str
    applicable_rate_per_gram_inr: Decimal
    rate_status: str
    gold_value_inr: Decimal
    making_charge_type: str
    making_charges_inr: Decimal
    other_disclosed_charges_inr: Decimal
    taxable_value_inr: Decimal
    billing_mode: str
    supply_scope: str
    cgst_inr: Decimal
    sgst_inr: Decimal
    igst_inr: Decimal
    total_gst_inr: Decimal
    gross_invoice_total_inr: Decimal
    exchange_credit_inr: Decimal
    final_payable_amount_inr: Decimal
    gst_policy_version: str
    gst_rule_note: str
    calculation_steps: List[str]


def calculate_new_jewellery_billing(
    payload: NewJewelleryBillingInput,
    gst_rate_total: Optional[Decimal] = None,
    cgst_rate: Optional[Decimal] = None,
    sgst_rate: Optional[Decimal] = None,
    gst_policy_version: Optional[str] = None,
) -> NewJewelleryBillingResult:
    settings = get_settings()
    eff_gst_total = gst_rate_total if gst_rate_total is not None else settings.gst_rate_total
    eff_cgst = cgst_rate if cgst_rate is not None else settings.cgst_rate
    eff_sgst = sgst_rate if sgst_rate is not None else settings.sgst_rate
    eff_policy_version = gst_policy_version or settings.gst_policy_version
    gst_pct_label = (eff_gst_total * Decimal("100")).normalize()
    cgst_pct_label = (eff_cgst * Decimal("100")).normalize()
    sgst_pct_label = (eff_sgst * Decimal("100")).normalize()
    weight_g = quantize_weight(payload.gold_weight_g)
    rate_inr = quantize_money(payload.applicable_rate_per_gram)
    gold_value = quantize_money(weight_g * rate_inr)

    if payload.making_charge_type == "NONE":
        making_charges = Decimal("0.00")
    elif payload.making_charge_type == "FLAT":
        making_charges = quantize_money(payload.making_charge_value)
    elif payload.making_charge_type == "PER_GRAM":
        making_charges = quantize_money(weight_g * payload.making_charge_value)
    elif payload.making_charge_type == "PERCENTAGE":
        making_charges = quantize_money(gold_value * (payload.making_charge_value / Decimal("100")))
    else:
        raise ValueError(f"Unsupported making_charge_type: {payload.making_charge_type}")

    other_charges = quantize_money(payload.other_disclosed_charges_inr)
    gross_pre_tax_price = quantize_money(gold_value + making_charges + other_charges)

    if payload.billing_mode == "STANDARD_NEW_JEWELLERY":
        taxable_value = gross_pre_tax_price
        gst_rule_note = (
            f"GST ({eff_policy_version}): {gst_pct_label}% GST ({cgst_pct_label}% CGST + {sgst_pct_label}% SGST intra-state, "
            f"or {gst_pct_label}% IGST inter-state) is levied on the FULL transaction value of new jewellery "
            "(gold + making + other charges). Old-gold exchange credit is deducted AFTER GST as consideration in kind."
        )
    else:
        purchase_cost = quantize_money(payload.original_purchase_cost_for_margin_inr or Decimal("0"))
        margin = gross_pre_tax_price - purchase_cost
        taxable_value = quantize_money(margin) if margin > Decimal("0") else Decimal("0.00")
        gst_rule_note = (
            f"Margin Scheme ({eff_policy_version}): Applicable ONLY to second-hand jewellery resold as-is without melting, "
            f"where no ITC was availed. {gst_pct_label}% GST applies on positive margin (Selling Price - Purchase Price)."
        )

    if payload.supply_scope == "INTRA_STATE":
        cgst = quantize_money(taxable_value * eff_cgst)
        sgst = quantize_money(taxable_value * eff_sgst)
        igst = Decimal("0.00")
        total_gst = quantize_money(cgst + sgst)
    else:
        cgst = Decimal("0.00")
        sgst = Decimal("0.00")
        igst = quantize_money(taxable_value * eff_gst_total)
        total_gst = igst

    gross_invoice = quantize_money(gross_pre_tax_price + total_gst)
    exchange_credit = quantize_money(payload.exchange_credit_inr)
    # Final payable may be negative if old gold exchange credit exceeds new jewellery invoice (refund to customer)
    final_payable = quantize_money(gross_invoice - exchange_credit)

    steps = [
        f"1. Gold value = {weight_g} g × ₹{rate_inr}/g ({payload.purity_karat}, {payload.rate_status}) = ₹{gold_value}.",
        f"2. Making charges ({payload.making_charge_type}) = ₹{making_charges}; Other disclosed charges = ₹{other_charges}.",
        f"3. Pre-tax jewellery price = ₹{gross_pre_tax_price}; Taxable value = ₹{taxable_value}.",
        f"4. GST ({gst_pct_label}% {payload.supply_scope}, {eff_policy_version}): CGST ₹{cgst} + SGST ₹{sgst} + IGST ₹{igst} = ₹{total_gst}.",
        f"5. Gross invoice total = ₹{gross_invoice}.",
        f"6. Less separate old-gold exchange credit (consideration in kind) = -₹{exchange_credit}.",
        f"7. Final net settlement = ₹{final_payable}"
        + (" (Net refund receivable by customer)" if final_payable < Decimal("0") else " (Payable by customer)"),
    ]

    return NewJewelleryBillingResult(
        gold_weight_g=weight_g,
        purity_karat=payload.purity_karat,
        applicable_rate_per_gram_inr=rate_inr,
        rate_status=payload.rate_status,
        gold_value_inr=gold_value,
        making_charge_type=payload.making_charge_type,
        making_charges_inr=making_charges,
        other_disclosed_charges_inr=other_charges,
        taxable_value_inr=taxable_value,
        billing_mode=payload.billing_mode,
        supply_scope=payload.supply_scope,
        cgst_inr=cgst,
        sgst_inr=sgst,
        igst_inr=igst,
        total_gst_inr=total_gst,
        gross_invoice_total_inr=gross_invoice,
        exchange_credit_inr=exchange_credit,
        final_payable_amount_inr=final_payable,
        gst_policy_version=eff_policy_version,
        gst_rule_note=gst_rule_note,
        calculation_steps=steps,
    )
