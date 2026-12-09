"""Unit tests for Phase 1 Decimal engines & configurable policies."""

from decimal import Decimal
import pytest

from app.engines.billing import NewJewelleryBillingInput, calculate_new_jewellery_billing
from app.engines.fairness_auditor import FairnessAuditInput, run_deterministic_fairness_audit
from app.engines.huid import validate_huid_syntax, validate_lifecycle_transition
from app.engines.old_gold_valuation import (
    ExplicitDeductionInput,
    OldGoldValuationInput,
    calculate_old_gold_valuation,
)


def test_old_gold_valuation_decimal_and_contract_fields():
    inp = OldGoldValuationInput(
        gross_weight=Decimal("10.0000"),
        weight_unit="g",
        stone_weight=Decimal("0.4000"),
        other_non_gold_weight=Decimal("0.0000"),
        tested_purity_value=Decimal("0.916"),
        tested_purity_format="FRACTION",
        hallmark_claimed_karat="22K",
        applicable_rate_per_gram=Decimal("7850.00"),
        rate_status="DEMO",
        deductions=[
            ExplicitDeductionInput(
                label="Melting & assay loss",
                deduction_type="MELTING",
                percentage_of_gold_value=Decimal("2.00"),
                disclosed_to_customer=True,
                reason="Standard crucible melting allowance",
            )
        ],
    )
    res = calculate_old_gold_valuation(inp)
    assert res.net_gold_weight_g == Decimal("9.6000")
    assert res.fine_gold_content_g == Decimal("8.7936")
    assert res.indicative_gold_value_inr == Decimal("69029.76")
    assert res.deductions_total_inr == Decimal("1380.60")
    assert res.net_exchange_value_inr == Decimal("67649.16")
    assert len(res.calculation_steps) == 5
    assert "ROUND_HALF_UP" in res.rounding_rule
    assert res.purity_conversion_rule == "FRACTION (direct)"


def test_old_gold_valuation_units_and_purity_formats():
    inp = OldGoldValuationInput(
        gross_weight=Decimal("1"),
        weight_unit="tola",
        stone_weight=Decimal("0"),
        tested_purity_value=Decimal("916"),
        tested_purity_format="MILLE",
        applicable_rate_per_gram=Decimal("8000"),
    )
    res = calculate_old_gold_valuation(inp)
    assert res.original_gross_weight_g == Decimal("11.6638")
    assert res.tested_purity_fraction == Decimal("0.9160")
    assert res.purity_conversion_rule == "MILLE (value / 1000)"


def test_billing_configurable_gst_and_exchange_credit_after_gst():
    inp = NewJewelleryBillingInput(
        gold_weight_g=Decimal("15.0000"),
        purity_karat="22K",
        applicable_rate_per_gram=Decimal("7500.00"),
        making_charge_type="PERCENTAGE",
        making_charge_value=Decimal("10"),
        exchange_credit_inr=Decimal("50000.00"),
        supply_scope="INTRA_STATE",
    )
    res = calculate_new_jewellery_billing(inp)
    # 15 * 7500 = 112500 + 11250 making = 123750 taxable
    assert res.taxable_value_inr == Decimal("123750.00")
    # 1.5% CGST + 1.5% SGST on full 123750 = 1856.25 + 1856.25 = 3712.50
    assert res.cgst_inr == Decimal("1856.25")
    assert res.sgst_inr == Decimal("1856.25")
    assert res.total_gst_inr == Decimal("3712.50")
    assert res.gross_invoice_total_inr == Decimal("127462.50")
    assert res.final_payable_amount_inr == Decimal("77462.50")
    assert "pending accountant/CBIC review" in res.gst_policy_version
    assert "official" not in res.gst_rule_note.lower()


def test_billing_interstate_and_custom_policy_override():
    inp = NewJewelleryBillingInput(
        gold_weight_g=Decimal("10.0000"),
        applicable_rate_per_gram=Decimal("8000.00"),
        making_charge_type="NONE",
        supply_scope="INTER_STATE",
    )
    res = calculate_new_jewellery_billing(
        inp,
        gst_rate_total=Decimal("0.05"),
        gst_policy_version="policy v2-test",
    )
    assert res.igst_inr == Decimal("4000.00")
    assert res.cgst_inr == Decimal("0.00")
    assert res.gst_policy_version == "policy v2-test"


def test_fairness_auditor_configurable_thresholds():
    inp = FairnessAuditInput(
        transaction_type="EXCHANGE",
        gross_weight_g=Decimal("10.0"),
        net_gold_weight_g=Decimal("10.0"),
        tested_purity_fraction=Decimal("0.916"),
        indicative_gold_value_inr=Decimal("10000.00"),
        deductions=[{"amount_inr": "400.00", "disclosed_to_customer": True}],
        evidence_categories=["WEIGHT_DISPLAY", "PURITY_TEST_DISPLAY"],
    )
    # 4% deduction passes default 5% threshold, but triggers 3% custom threshold
    default_report = run_deterministic_fairness_audit(inp)
    assert not any(f.code == "ELEVATED_DEDUCTION_PERCENTAGE" for f in default_report.findings)

    strict_report = run_deterministic_fairness_audit(inp, deduction_threshold_pct=Decimal("3.0"))
    assert any(f.code == "ELEVATED_DEDUCTION_PERCENTAGE" for f in strict_report.findings)


def test_huid_syntax_and_lifecycle():
    valid = validate_huid_syntax("8a9120")
    assert valid.syntax_valid is True
    assert valid.normalized_huid == "8A9120"
    assert valid.status == "FORMAT_VALID"
    assert valid.status != "EXTERNALLY_VERIFIED"

    invalid = validate_huid_syntax("123")
    assert invalid.syntax_valid is False
    assert invalid.status == "VERIFICATION_FAILED"

    validate_lifecycle_transition("IN_STOCK", "AT_KARIGAR")
    with pytest.raises(ValueError):
        validate_lifecycle_transition("MELTED", "IN_STOCK")
