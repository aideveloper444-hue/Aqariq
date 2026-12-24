"""Deterministic investment calculation engine.

All figures are computed here, never by the language model. Every formula is documented
in FORMULAS so the client and the AI can show the user exactly how a number was derived.

Conventions
- Percentages are passed as percentages (4.0 means 4%).
- Gross yield = annual gross rent / purchase price.
- Net yield    = net operating income / total purchase cost (price + all acquisition costs).
- Mortgage: fixed-rate, monthly compounding, standard amortisation.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal, getcontext

getcontext().prec = 28

ENGINE_VERSION = "1.0"
ZERO = Decimal("0")
HUNDRED = Decimal("100")
TWELVE = Decimal("12")

FORMULAS: dict[str, str] = {
    "total_purchase_cost": "purchase_price + purchase_price × acquisition_charges_pct + "
    "purchase_price × agency_commission_pct + other_acquisition_costs",
    "initial_capital": "total_purchase_cost − mortgage_amount",
    "monthly_mortgage_payment": "L × r / (1 − (1 + r)^−n), r = annual_rate / 12, n = years × 12 (L / n when r = 0)",
    "annual_gross_rent": "expected_annual_rent",
    "effective_rental_income": "annual_gross_rent × (1 − vacancy_pct)",
    "operating_expenses": "service_charges + maintenance + effective_rental_income × management_fee_pct + other_expenses",
    "net_operating_income": "effective_rental_income − operating_expenses",
    "gross_rental_yield_pct": "annual_gross_rent / purchase_price × 100",
    "net_rental_yield_pct": "net_operating_income / total_purchase_cost × 100",
    "annual_cash_flow": "net_operating_income − monthly_mortgage_payment × 12",
    "monthly_cash_flow": "annual_cash_flow / 12",
    "cash_on_cash_return_pct": "annual_cash_flow (year 1) / initial_capital × 100",
    "roi_pct": "(cumulative cash flow + projected sale value − outstanding loan − initial_capital) "
    "/ initial_capital × 100 over holding_years, using the stated appreciation and rent growth assumptions",
}


class CalculationError(ValueError):
    pass


def _d(v) -> Decimal:
    return v if isinstance(v, Decimal) else Decimal(str(v))


def money(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def pct(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


_INT_FIELDS = frozenset({"mortgage_years", "holding_years"})


@dataclass(frozen=True)
class InvestmentInputs:
    purchase_price: Decimal
    expected_annual_rent: Decimal
    acquisition_charges_pct: Decimal = Decimal("4")  # e.g. Dubai Land Department transfer fee
    other_acquisition_costs: Decimal = ZERO  # registration, trustee, mortgage registration, valuation
    agency_commission_pct: Decimal = Decimal("2")
    mortgage_amount: Decimal = ZERO
    interest_rate_pct: Decimal = ZERO
    mortgage_years: int = 0
    vacancy_pct: Decimal = Decimal("5")
    service_charges_annual: Decimal = ZERO
    maintenance_annual: Decimal = ZERO
    management_fee_pct: Decimal = ZERO
    other_expenses_annual: Decimal = ZERO
    holding_years: int = 5
    annual_appreciation_pct: Decimal = ZERO
    annual_rent_growth_pct: Decimal = ZERO
    annual_expense_growth_pct: Decimal = ZERO

    def __post_init__(self):
        for name in self.__dataclass_fields__:
            v = getattr(self, name)
            if name in _INT_FIELDS:
                if int(v) != v:
                    raise CalculationError(f"{name} must be a whole number")
                object.__setattr__(self, name, int(v))
            else:
                object.__setattr__(self, name, _d(v))
        self.validate()

    def validate(self) -> None:
        if self.purchase_price <= ZERO:
            raise CalculationError("purchase_price must be greater than zero")
        non_negative = (
            "expected_annual_rent", "acquisition_charges_pct", "other_acquisition_costs",
            "agency_commission_pct", "mortgage_amount", "interest_rate_pct", "service_charges_annual",
            "maintenance_annual", "management_fee_pct", "other_expenses_annual",
        )
        for name in non_negative:
            if getattr(self, name) < ZERO:
                raise CalculationError(f"{name} cannot be negative")
        for name in ("vacancy_pct", "management_fee_pct"):
            if getattr(self, name) > HUNDRED:
                raise CalculationError(f"{name} cannot exceed 100")
        if self.interest_rate_pct > Decimal("50"):
            raise CalculationError("interest_rate_pct is unrealistically high (>50%)")
        if self.mortgage_amount > ZERO and self.mortgage_years <= 0:
            raise CalculationError("mortgage_years must be set when a mortgage amount is given")
        if self.mortgage_years < 0 or self.mortgage_years > 35:
            raise CalculationError("mortgage_years must be between 0 and 35")
        if self.mortgage_amount > self.purchase_price:
            raise CalculationError("mortgage_amount cannot exceed purchase_price")
        if not 1 <= self.holding_years <= 30:
            raise CalculationError("holding_years must be between 1 and 30")
        for name in ("annual_appreciation_pct", "annual_rent_growth_pct", "annual_expense_growth_pct"):
            if not Decimal("-50") <= getattr(self, name) <= Decimal("50"):
                raise CalculationError(f"{name} must be between -50 and 50")


@dataclass
class YearProjection:
    year: int
    gross_rent: Decimal
    effective_rent: Decimal
    operating_expenses: Decimal
    net_operating_income: Decimal
    debt_service: Decimal
    interest_paid: Decimal
    principal_paid: Decimal
    loan_balance_end: Decimal
    cash_flow: Decimal
    cumulative_cash_flow: Decimal
    projected_value: Decimal
    equity: Decimal


@dataclass
class InvestmentResult:
    total_purchase_cost: Decimal
    acquisition_charges: Decimal
    agency_commission: Decimal
    initial_capital: Decimal
    monthly_mortgage_payment: Decimal
    annual_gross_rent: Decimal
    effective_rental_income: Decimal
    operating_expenses: Decimal
    net_operating_income: Decimal
    gross_rental_yield_pct: Decimal
    net_rental_yield_pct: Decimal
    annual_cash_flow: Decimal
    monthly_cash_flow: Decimal
    cash_on_cash_return_pct: Decimal | None
    roi_pct: Decimal | None
    projected_sale_value: Decimal
    projections: list[YearProjection] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def monthly_payment(principal: Decimal, annual_rate_pct: Decimal, years: int) -> Decimal:
    if principal <= ZERO or years <= 0:
        return ZERO
    n = years * 12
    r = annual_rate_pct / HUNDRED / TWELVE
    if r == ZERO:
        return principal / n
    return principal * r / (1 - (1 + r) ** -n)


def amortise_year(balance: Decimal, annual_rate_pct: Decimal, payment: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """Run 12 monthly payments; returns (interest, principal, ending_balance)."""
    r = annual_rate_pct / HUNDRED / TWELVE
    interest_total = principal_total = ZERO
    for _ in range(12):
        if balance <= ZERO:
            break
        interest = balance * r
        principal = min(payment - interest, balance)
        balance -= principal
        interest_total += interest
        principal_total += principal
    return interest_total, principal_total, max(balance, ZERO)


def calculate(inp: InvestmentInputs) -> InvestmentResult:
    price = inp.purchase_price
    acq = price * inp.acquisition_charges_pct / HUNDRED
    agency = price * inp.agency_commission_pct / HUNDRED
    total_cost = price + acq + agency + inp.other_acquisition_costs
    initial_capital = total_cost - inp.mortgage_amount

    pmt = monthly_payment(inp.mortgage_amount, inp.interest_rate_pct, inp.mortgage_years)
    debt_service_y = pmt * TWELVE

    def year_figures(year: int) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        rent_factor = (1 + inp.annual_rent_growth_pct / HUNDRED) ** (year - 1)
        exp_factor = (1 + inp.annual_expense_growth_pct / HUNDRED) ** (year - 1)
        gross = inp.expected_annual_rent * rent_factor
        effective = gross * (1 - inp.vacancy_pct / HUNDRED)
        opex = (
            (inp.service_charges_annual + inp.maintenance_annual + inp.other_expenses_annual) * exp_factor
            + effective * inp.management_fee_pct / HUNDRED
        )
        return gross, effective, opex, effective - opex

    gross1, eff1, opex1, noi1 = year_figures(1)
    cash_flow1 = noi1 - debt_service_y

    projections: list[YearProjection] = []
    balance = inp.mortgage_amount
    cumulative = ZERO
    for year in range(1, inp.holding_years + 1):
        gross, eff, opex, noi = year_figures(year)
        if balance > ZERO:
            interest, principal, balance = amortise_year(balance, inp.interest_rate_pct, pmt)
            ds = interest + principal
        else:
            interest = principal = ds = ZERO
        cf = noi - ds
        cumulative += cf
        value = price * (1 + inp.annual_appreciation_pct / HUNDRED) ** year
        projections.append(
            YearProjection(
                year=year,
                gross_rent=money(gross),
                effective_rent=money(eff),
                operating_expenses=money(opex),
                net_operating_income=money(noi),
                debt_service=money(ds),
                interest_paid=money(interest),
                principal_paid=money(principal),
                loan_balance_end=money(balance),
                cash_flow=money(cf),
                cumulative_cash_flow=money(cumulative),
                projected_value=money(value),
                equity=money(value - balance),
            )
        )

    sale_value = price * (1 + inp.annual_appreciation_pct / HUNDRED) ** inp.holding_years
    warnings: list[str] = []
    if initial_capital > ZERO:
        coc = cash_flow1 / initial_capital * HUNDRED
        roi = (cumulative + sale_value - balance - initial_capital) / initial_capital * HUNDRED
    else:
        coc = roi = None
        warnings.append("Initial capital is zero or negative; cash-on-cash return and ROI are undefined.")
    if cash_flow1 < ZERO:
        warnings.append("Year-1 cash flow is negative: rental income does not cover expenses and debt service.")
    if inp.expected_annual_rent == ZERO:
        warnings.append("No rent entered; yields and cash flow assume the property is not let.")
    warnings.append("ROI excludes selling costs and taxes, and depends on the appreciation assumption.")

    return InvestmentResult(
        total_purchase_cost=money(total_cost),
        acquisition_charges=money(acq),
        agency_commission=money(agency),
        initial_capital=money(initial_capital),
        monthly_mortgage_payment=money(pmt),
        annual_gross_rent=money(gross1),
        effective_rental_income=money(eff1),
        operating_expenses=money(opex1),
        net_operating_income=money(noi1),
        gross_rental_yield_pct=pct(gross1 / price * HUNDRED),
        net_rental_yield_pct=pct(noi1 / total_cost * HUNDRED),
        annual_cash_flow=money(cash_flow1),
        monthly_cash_flow=money(cash_flow1 / TWELVE),
        cash_on_cash_return_pct=pct(coc) if coc is not None else None,
        roi_pct=pct(roi) if roi is not None else None,
        projected_sale_value=money(sale_value),
        projections=projections,
        warnings=warnings,
    )


# Scenario adjustments relative to the base case. Users may override any field per scenario.
SCENARIO_PRESETS: dict[str, dict[str, Decimal]] = {
    "conservative": {
        "rent_multiplier": Decimal("0.90"),
        "vacancy_add_pct": Decimal("5"),
        "appreciation_add_pct": Decimal("-2"),
    },
    "base": {"rent_multiplier": Decimal("1"), "vacancy_add_pct": ZERO, "appreciation_add_pct": ZERO},
    "optimistic": {
        "rent_multiplier": Decimal("1.08"),
        "vacancy_add_pct": Decimal("-2"),
        "appreciation_add_pct": Decimal("2"),
    },
}


def scenario_inputs(base: InvestmentInputs, name: str, overrides: dict | None = None) -> InvestmentInputs:
    if name not in SCENARIO_PRESETS:
        raise CalculationError(f"unknown scenario {name}")
    p = SCENARIO_PRESETS[name]
    vacancy = min(max(base.vacancy_pct + p["vacancy_add_pct"], ZERO), HUNDRED)
    adjusted = replace(
        base,
        expected_annual_rent=base.expected_annual_rent * p["rent_multiplier"],
        vacancy_pct=vacancy,
        annual_appreciation_pct=base.annual_appreciation_pct + p["appreciation_add_pct"],
    )
    if overrides:
        allowed = set(InvestmentInputs.__dataclass_fields__)
        unknown = set(overrides) - allowed
        if unknown:
            raise CalculationError(f"unknown override fields: {sorted(unknown)}")
        adjusted = replace(adjusted, **overrides)
    return adjusted


def gross_yield_pct(price: Decimal | None, annual_rent: Decimal | None) -> Decimal | None:
    if not price or not annual_rent or price <= ZERO:
        return None
    return pct(_d(annual_rent) / _d(price) * HUNDRED)


def quick_net_estimate(
    price: Decimal, annual_rent: Decimal, size_sqft: Decimal, service_charge_per_sqft: Decimal | None
) -> InvestmentResult:
    """Standard-assumption cash purchase used for listing cards and comparisons."""
    service = (service_charge_per_sqft or ZERO) * size_sqft
    return calculate(
        InvestmentInputs(
            purchase_price=price,
            expected_annual_rent=annual_rent,
            service_charges_annual=service,
            maintenance_annual=price * Decimal("0.005"),
            management_fee_pct=Decimal("5"),
            holding_years=1,
        )
    )


STANDARD_ASSUMPTIONS = {
    "financing": "cash purchase (no mortgage)",
    "acquisition_charges_pct": "4.00",
    "agency_commission_pct": "2.00",
    "vacancy_pct": "5.00",
    "maintenance": "0.5% of price per year",
    "management_fee_pct": "5.00",
    "service_charges": "listed service charge per sq ft × size (0 if unknown)",
}
