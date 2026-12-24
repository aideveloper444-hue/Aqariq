"""Independent test cases for the financial engine. Expected values are computed by hand."""

from decimal import Decimal as D

import pytest

from app.services import finance
from app.services.finance import CalculationError, InvestmentInputs, calculate, monthly_payment


def test_cash_purchase_core_metrics():
    r = calculate(InvestmentInputs(
        purchase_price=1_000_000, expected_annual_rent=70_000, acquisition_charges_pct=4, agency_commission_pct=2,
        vacancy_pct=5, service_charges_annual=15_000, holding_years=1,
    ))
    assert r.total_purchase_cost == D("1060000.00")
    assert r.initial_capital == D("1060000.00")
    assert r.annual_gross_rent == D("70000.00")
    assert r.effective_rental_income == D("66500.00")        # 70,000 × 0.95
    assert r.net_operating_income == D("51500.00")           # 66,500 − 15,000
    assert r.gross_rental_yield_pct == D("7.00")             # 70,000 / 1,000,000
    assert r.net_rental_yield_pct == D("4.86")               # 51,500 / 1,060,000
    assert r.monthly_mortgage_payment == D("0.00")
    assert r.annual_cash_flow == D("51500.00")
    assert r.monthly_cash_flow == D("4291.67")
    assert r.cash_on_cash_return_pct == D("4.86")
    # ROI over 1 year, no appreciation: (51,500 + 1,000,000 − 1,060,000) / 1,060,000
    assert r.roi_pct == D("-0.80")


def test_mortgage_payment_standard_amortisation():
    # 1,000,000 at 4% over 25 years → 5,278.37 per month (standard annuity formula)
    assert finance.money(monthly_payment(D("1000000"), D("4"), 25)) == D("5278.37")
    # zero interest → straight-line
    assert monthly_payment(D("120000"), D("0"), 10) == D("1000")


def test_leveraged_cash_flow_and_loan_balance():
    r = calculate(InvestmentInputs(
        purchase_price=2_000_000, expected_annual_rent=140_000, mortgage_amount=1_500_000, interest_rate_pct=4.5,
        mortgage_years=25, vacancy_pct=0, acquisition_charges_pct=4, agency_commission_pct=2, holding_years=25,
    ))
    pmt = monthly_payment(D("1500000"), D("4.5"), 25)
    assert r.monthly_mortgage_payment == finance.money(pmt) == D("8337.49")
    assert r.initial_capital == D("620000.00")                 # 2,120,000 − 1,500,000
    assert r.annual_cash_flow == finance.money(D("140000") - pmt * 12)
    assert r.projections[-1].loan_balance_end == D("0.00")     # fully repaid at end of term
    total_principal = sum(y.principal_paid for y in r.projections)
    assert abs(total_principal - D("1500000")) < D("1")


def test_appreciation_and_growth_projection():
    r = calculate(InvestmentInputs(purchase_price=1_000_000, expected_annual_rent=60_000, vacancy_pct=0,
                                   acquisition_charges_pct=0, agency_commission_pct=0, holding_years=2,
                                   annual_appreciation_pct=10, annual_rent_growth_pct=5))
    assert r.projections[0].gross_rent == D("60000.00")
    assert r.projections[1].gross_rent == D("63000.00")
    assert r.projected_sale_value == D("1210000.00")
    # ROI = (60,000 + 63,000 + 1,210,000 − 1,000,000) / 1,000,000
    assert r.roi_pct == D("33.30")


def test_management_fee_applies_to_effective_rent():
    r = calculate(InvestmentInputs(purchase_price=1_000_000, expected_annual_rent=100_000, vacancy_pct=10,
                                   management_fee_pct=5, holding_years=1))
    assert r.effective_rental_income == D("90000.00")
    assert r.operating_expenses == D("4500.00")


def test_scenarios_adjust_relative_to_base():
    base = InvestmentInputs(purchase_price=1_000_000, expected_annual_rent=80_000, vacancy_pct=5, annual_appreciation_pct=3)
    cons = finance.scenario_inputs(base, "conservative")
    opt = finance.scenario_inputs(base, "optimistic")
    assert cons.expected_annual_rent == D("72000.00")
    assert cons.vacancy_pct == D("10")
    assert cons.annual_appreciation_pct == D("1")
    assert opt.expected_annual_rent == D("86400.00")
    assert opt.vacancy_pct == D("3")
    assert calculate(cons).net_operating_income < calculate(base).net_operating_income < calculate(opt).net_operating_income
    over = finance.scenario_inputs(base, "base", {"vacancy_pct": 20})
    assert over.vacancy_pct == D("20")
    with pytest.raises(CalculationError):
        finance.scenario_inputs(base, "base", {"not_a_field": 1})


@pytest.mark.parametrize("kwargs", [
    {"purchase_price": 0, "expected_annual_rent": 1},
    {"purchase_price": 100, "expected_annual_rent": -1},
    {"purchase_price": 100, "expected_annual_rent": 1, "vacancy_pct": 101},
    {"purchase_price": 100, "expected_annual_rent": 1, "mortgage_amount": 50},
    {"purchase_price": 100, "expected_annual_rent": 1, "mortgage_amount": 200, "mortgage_years": 10},
    {"purchase_price": 100, "expected_annual_rent": 1, "holding_years": 0},
    {"purchase_price": 100, "expected_annual_rent": 1, "mortgage_years": 2.5},
])
def test_invalid_inputs_rejected(kwargs):
    with pytest.raises(CalculationError):
        InvestmentInputs(**kwargs)


def test_negative_cash_flow_warning_and_zero_capital():
    r = calculate(InvestmentInputs(purchase_price=1_000_000, expected_annual_rent=10_000, mortgage_amount=1_000_000,
                                   interest_rate_pct=5, mortgage_years=25, acquisition_charges_pct=0,
                                   agency_commission_pct=0))
    assert r.initial_capital == D("0.00")
    assert r.cash_on_cash_return_pct is None and r.roi_pct is None
    assert any("negative" in w for w in r.warnings)


def test_gross_yield_helper():
    assert finance.gross_yield_pct(D("1000000"), D("65000")) == D("6.50")
    assert finance.gross_yield_pct(D("1000000"), None) is None
