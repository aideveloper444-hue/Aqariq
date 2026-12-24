"""Pydantic request/response schemas."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.models import (
    AlertType,
    CashFlowKind,
    CompletionStatus,
    LeadStatus,
    PropertyType,
    Role,
    TicketCategory,
    TicketStatus,
    VerificationStatus,
    WatchType,
)

Str120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Money = Annotated[Decimal, Field(ge=0, le=Decimal("10000000000"), max_digits=14, decimal_places=2)]
Pct = Annotated[Decimal, Field(ge=-100, le=100, max_digits=6, decimal_places=3)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth
def _check_password(v: str) -> str:
    if len(v) < 10 or len(v) > 128:
        raise ValueError("Password must be 10–128 characters")
    classes = sum(bool(re.search(p, v)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    if classes < 3:
        raise ValueError("Password must include at least three of: lowercase, uppercase, digit, symbol")
    return v


class RegisterIn(BaseModel):
    full_name: Str120
    email: EmailStr
    password: str
    phone_country_code: Annotated[str, StringConstraints(pattern=r"^\+\d{1,4}$")] | None = None
    phone: Annotated[str, StringConstraints(pattern=r"^\d{4,15}$")] | None = None
    country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    accept_terms: bool
    marketing_opt_in: bool = False

    _pw = field_validator("password")(_check_password)

    @field_validator("accept_terms")
    @classmethod
    def _terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Terms and privacy policy must be accepted")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(max_length=128)]


class OtpVerifyIn(BaseModel):
    email: EmailStr
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]


class EmailIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    email: EmailStr
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
    new_password: str
    _pw = field_validator("new_password")(_check_password)


class ChangePasswordIn(BaseModel):
    current_password: Annotated[str, StringConstraints(max_length=128)]
    new_password: str
    _pw = field_validator("new_password")(_check_password)


class RefreshIn(BaseModel):
    refresh_token: Annotated[str, StringConstraints(min_length=20, max_length=200)]


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth token type, not a secret
    expires_in: int


class PreferencesIO(BaseModel):
    country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    objectives: list[
        Literal["rental_income", "capital_appreciation", "personal_residence", "off_plan", "commercial", "long_term"]
    ] = Field(default_factory=list, max_length=6)
    budget_min: Money | None = None
    budget_max: Money | None = None
    locations: list[Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,80}$")]] = Field(
        default_factory=list, max_length=20
    )
    currency: Literal["AED", "USD", "EUR", "GBP", "INR", "SAR"] = "AED"
    language: Literal["en", "ar"] = "en"
    theme: Literal["light", "dark", "system"] = "light"
    area_unit: Literal["sqft", "sqm"] = "sqft"
    notification_prefs: dict[str, bool] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("notification_prefs")
    @classmethod
    def _np(cls, v: dict) -> dict:
        if len(v) > 20:
            raise ValueError("too many notification preferences")
        return v


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    phone_country_code: str | None
    phone: str | None
    role: Role
    email_verified: bool
    created_at: datetime
    preferences: PreferencesIO | None = None


class UserUpdateIn(BaseModel):
    full_name: Str120 | None = None
    phone_country_code: Annotated[str, StringConstraints(pattern=r"^\+\d{1,4}$")] | None = None
    phone: Annotated[str, StringConstraints(pattern=r"^\d{4,15}$")] | None = None


class ConsentIn(BaseModel):
    consent_type: Literal["marketing", "analytics", "personalisation", "lead_sharing"]
    granted: bool


# ---------------------------------------------------------------- reference
class SourceRef(BaseModel):
    source_id: str
    name: str
    kind: str
    url: str | None = None
    published: str | None = None
    scope: str | None = None
    is_demo: bool = False


class AreaBrief(ORM):
    id: uuid.UUID
    slug: str
    name: str
    latitude: float | None
    longitude: float | None
    image_url: str | None


class DeveloperBrief(ORM):
    id: uuid.UUID
    slug: str
    name: str
    verification_status: VerificationStatus
    logo_url: str | None


class PropertyCard(BaseModel):
    id: uuid.UUID
    title: str
    project_name: str | None
    developer: DeveloperBrief | None
    area: AreaBrief
    property_type: PropertyType
    bedrooms: int
    bathrooms: int
    size_sqft: Decimal
    asking_price: Decimal
    currency: str
    price_per_sqft: Decimal
    completion_status: CompletionStatus
    image: str | None
    latitude: float | None
    longitude: float | None
    annual_rent: Decimal | None
    annual_rent_basis: Literal["verified", "estimate", "unavailable"]
    gross_yield_pct: Decimal | None
    verification_status: VerificationStatus
    is_demo_data: bool
    listed_at: datetime


class PropertyPage(BaseModel):
    items: list[PropertyCard]
    total: int
    page: int
    page_size: int


class PropertyIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    description: Annotated[str, StringConstraints(max_length=10000)] | None = None
    area_id: uuid.UUID
    project_id: uuid.UUID | None = None
    developer_id: uuid.UUID | None = None
    property_type: PropertyType
    bedrooms: int = Field(ge=0, le=20)
    bathrooms: int = Field(ge=0, le=20)
    size_sqft: Decimal = Field(gt=0, le=1_000_000)
    asking_price: Money
    completion_status: CompletionStatus
    completion_date: date | None = None
    furnished: bool = False
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    images: list[Annotated[str, StringConstraints(pattern=r"^https://", max_length=500)]] = Field(
        default_factory=list, max_length=40
    )
    floor_plans: list[Annotated[str, StringConstraints(pattern=r"^https://", max_length=500)]] = Field(
        default_factory=list, max_length=10
    )
    annual_rent: Money | None = None
    service_charge_per_sqft: Decimal | None = Field(default=None, ge=0, le=1000)
    permit_number: Annotated[str, StringConstraints(max_length=60)] | None = None


# ---------------------------------------------------------------- calculator
class CalculatorIn(BaseModel):
    purchase_price: Money = Field(gt=0)
    expected_annual_rent: Money
    acquisition_charges_pct: Decimal = Field(default=Decimal("4"), ge=0, le=20)
    other_acquisition_costs: Money = Decimal("0")
    agency_commission_pct: Decimal = Field(default=Decimal("2"), ge=0, le=10)
    mortgage_amount: Money = Decimal("0")
    interest_rate_pct: Decimal = Field(default=Decimal("0"), ge=0, le=50)
    mortgage_years: int = Field(default=0, ge=0, le=35)
    vacancy_pct: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    service_charges_annual: Money = Decimal("0")
    maintenance_annual: Money = Decimal("0")
    management_fee_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    other_expenses_annual: Money = Decimal("0")
    holding_years: int = Field(default=5, ge=1, le=30)
    annual_appreciation_pct: Decimal = Field(default=Decimal("0"), ge=-50, le=50)
    annual_rent_growth_pct: Decimal = Field(default=Decimal("0"), ge=-50, le=50)
    annual_expense_growth_pct: Decimal = Field(default=Decimal("0"), ge=-50, le=50)


class ScenarioOverrides(BaseModel):
    conservative: dict[str, Decimal | int] | None = None
    base: dict[str, Decimal | int] | None = None
    optimistic: dict[str, Decimal | int] | None = None


class CalculateRequest(BaseModel):
    inputs: CalculatorIn
    include_scenarios: bool = True
    scenario_overrides: ScenarioOverrides | None = None
    property_id: uuid.UUID | None = None
    save_as: Annotated[str, StringConstraints(max_length=120)] | None = None


# ---------------------------------------------------------------- compare / portfolio / watchlist
class CompareIn(BaseModel):
    property_ids: list[uuid.UUID] = Field(min_length=2, max_length=4)


class ComparisonSaveIn(CompareIn):
    name: Str120


class PortfolioIn(BaseModel):
    name: Str120


class HoldingIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    property_id: uuid.UUID | None = None
    purchase_price: Money = Field(gt=0)
    purchase_date: date
    ownership_pct: Decimal = Field(default=Decimal("100"), gt=0, le=100)
    acquisition_costs: Money = Decimal("0")
    mortgage_amount: Money = Decimal("0")
    mortgage_rate_pct: Decimal = Field(default=Decimal("0"), ge=0, le=50)
    mortgage_years: int = Field(default=0, ge=0, le=35)
    annual_rent: Money = Decimal("0")
    annual_service_charges: Money = Decimal("0")
    annual_other_expenses: Money = Decimal("0")
    is_tracking_only: bool = False

    @field_validator("purchase_date")
    @classmethod
    def _not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("purchase_date cannot be in the future")
        return v


class CashFlowIn(BaseModel):
    kind: CashFlowKind
    category: Annotated[str, StringConstraints(pattern=r"^[a-z_]{2,40}$")]
    amount: Money = Field(gt=0)
    occurred_on: date
    note: Annotated[str, StringConstraints(max_length=300)] | None = None


class ValuationIn(BaseModel):
    value: Money = Field(gt=0)
    valued_on: date
    basis: Literal["user_estimate", "formal_valuation"]


class WatchIn(BaseModel):
    item_type: WatchType
    item_id: uuid.UUID


class AlertIn(BaseModel):
    alert_type: AlertType
    criteria: dict = Field(default_factory=dict)

    @field_validator("criteria")
    @classmethod
    def _criteria(cls, v: dict) -> dict:
        allowed = {"area_slugs", "property_types", "max_price", "min_price", "bedrooms", "property_id",
                   "project_id", "developer_id", "min_change_pct"}
        if set(v) - allowed:
            raise ValueError(f"unsupported criteria keys: {sorted(set(v) - allowed)}")
        return v


# ---------------------------------------------------------------- leads / support / ai
class LeadIn(BaseModel):
    property_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    contact_preference: Literal["email", "phone", "whatsapp"]
    message: Annotated[str, StringConstraints(max_length=1000)] | None = None
    consent_to_share_contact: bool


class LeadUpdateIn(BaseModel):
    status: LeadStatus
    partner_notes: Annotated[str, StringConstraints(max_length=5000)] | None = None


class TicketIn(BaseModel):
    category: TicketCategory
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=5000)]
    related_type: Literal["property", "project", "area", "ai_message", "developer"] | None = None
    related_id: Annotated[str, StringConstraints(max_length=40)] | None = None


class TicketUpdateIn(BaseModel):
    status: TicketStatus
    resolution: Annotated[str, StringConstraints(max_length=5000)] | None = None


class ChatIn(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    session_id: uuid.UUID | None = None
    property_ids: list[uuid.UUID] = Field(default_factory=list, max_length=4)


class FeedbackIn(BaseModel):
    rating: Literal[-1, 1]


class CheckoutIn(BaseModel):
    plan: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{2,20}$")]


class AlertToggleIn(BaseModel):
    is_active: bool
