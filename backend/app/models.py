"""SQLAlchemy ORM models for Aqariq EstateAI.

Money is stored as Numeric(14, 2) in AED unless a currency column says otherwise.
Every market figure carries a DataSource foreign key so its provenance can be shown.
"""

import enum
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class TZDateTime(TypeDecorator):
    """Timezone-aware UTC datetime that round-trips on SQLite as well as PostgreSQL."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            if value.tzinfo is None:
                raise ValueError("naive datetime not allowed")
            value = value.astimezone(UTC)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value


def _now() -> datetime:
    return datetime.now(UTC)


Money = Numeric(14, 2)


def _enum(e: type[enum.Enum]) -> Enum:
    return Enum(e, native_enum=False, length=40, validate_strings=True)


# ---------------------------------------------------------------- enums
class Role(str, enum.Enum):
    user = "user"
    broker = "broker"
    developer = "developer"
    super_admin = "super_admin"
    operations_admin = "operations_admin"
    data_verification_manager = "data_verification_manager"
    partner_manager = "partner_manager"
    customer_support = "customer_support"
    content_editor = "content_editor"
    finance_manager = "finance_manager"


class VerificationStatus(str, enum.Enum):
    verified = "verified"
    pending = "pending"
    unverified = "unverified"
    rejected = "rejected"


class SourceKind(str, enum.Enum):
    official = "official"
    licensed = "licensed"
    partner = "partner"
    user = "user"
    demo = "demo"  # sample data for development; never real market data


class PropertyType(str, enum.Enum):
    apartment = "apartment"
    villa = "villa"
    townhouse = "townhouse"
    penthouse = "penthouse"
    office = "office"
    retail = "retail"
    land = "land"


class CompletionStatus(str, enum.Enum):
    ready = "ready"
    off_plan = "off_plan"


class ProjectStatus(str, enum.Enum):
    announced = "announced"
    under_construction = "under_construction"
    completed = "completed"
    on_hold = "on_hold"


class MetricKind(str, enum.Enum):
    avg_price_sqft = "avg_price_sqft"
    avg_price = "avg_price"
    avg_annual_rent = "avg_annual_rent"
    avg_rent_sqft = "avg_rent_sqft"
    gross_yield_pct = "gross_yield_pct"
    transactions = "transactions"
    new_supply_units = "new_supply_units"


class LeadStatus(str, enum.Enum):
    new = "new"
    contacted = "contacted"
    qualified = "qualified"
    closed = "closed"
    rejected = "rejected"


class SubscriptionStatus(str, enum.Enum):
    active = "active"
    cancelled = "cancelled"
    expired = "expired"
    past_due = "past_due"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    succeeded = "succeeded"
    failed = "failed"
    refunded = "refunded"


class TicketCategory(str, enum.Enum):
    help = "help"
    incorrect_data = "incorrect_data"
    ai_response = "ai_response"
    complaint = "complaint"
    other = "other"


class TicketStatus(str, enum.Enum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


class WatchType(str, enum.Enum):
    property = "property"
    project = "project"
    developer = "developer"
    area = "area"
    comparison = "comparison"


class AlertType(str, enum.Enum):
    price_change = "price_change"
    new_match = "new_match"
    project_status = "project_status"
    developer_announcement = "developer_announcement"
    rental_market = "rental_market"
    area_report = "area_report"


class CashFlowKind(str, enum.Enum):
    income = "income"
    expense = "expense"


class ReportStatus(str, enum.Enum):
    draft = "draft"
    published = "published"
    archived = "archived"


# ---------------------------------------------------------------- mixins
class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now, onupdate=_now, nullable=False)


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


# ---------------------------------------------------------------- users & auth
class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone_country_code: Mapped[str | None] = mapped_column(String(6))
    phone: Mapped[str | None] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role), default=Role.user, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(TZDateTime)
    last_login_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    deletion_requested_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    # Partner accounts are linked to the organisation they act for.
    broker_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brokers.id", ondelete="SET NULL"))
    developer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("developers.id", ondelete="SET NULL"))

    preferences: Mapped["UserPreference | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserPreference(Base):
    __tablename__ = "user_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    country: Mapped[str | None] = mapped_column(String(2))  # ISO 3166-1 alpha-2
    objectives: Mapped[list] = mapped_column(JSON, default=list)
    budget_min: Mapped[Decimal | None] = mapped_column(Money)
    budget_max: Mapped[Decimal | None] = mapped_column(Money)
    locations: Mapped[list] = mapped_column(JSON, default=list)  # area slugs
    currency: Mapped[str] = mapped_column(String(3), default="AED")
    language: Mapped[str] = mapped_column(String(8), default="en")
    theme: Mapped[str] = mapped_column(String(8), default="light")
    area_unit: Mapped[str] = mapped_column(String(4), default="sqft")
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)

    user: Mapped[User] = relationship(back_populates="preferences")


class ConsentRecord(Base):
    """Immutable log of consent grants/withdrawals (privacy, marketing, lead sharing)."""

    __tablename__ = "consent_records"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    consent_type: Mapped[str] = mapped_column(String(40))
    granted: Mapped[bool] = mapped_column(Boolean)
    policy_version: Mapped[str] = mapped_column(String(20), default="1.0")
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)


class OtpCode(Base):
    __tablename__ = "otp_codes"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # verify_email | reset_password
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(TZDateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    expires_at: Mapped[datetime] = mapped_column(TZDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)
    user_agent: Mapped[str | None] = mapped_column(String(200))


# ---------------------------------------------------------------- reference data
class DataSource(TimestampMixin, Base):
    __tablename__ = "data_sources"
    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[SourceKind] = mapped_column(_enum(SourceKind))
    url: Mapped[str | None] = mapped_column(String(500))
    licence_notes: Mapped[str | None] = mapped_column(Text)
    methodology: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Area(TimestampMixin, Base):
    __tablename__ = "areas"
    id: Mapped[uuid.UUID] = _uuid_pk()
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    emirate: Mapped[str] = mapped_column(String(40), default="Dubai")
    description: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    boundary_geojson: Mapped[dict | None] = mapped_column(JSON)
    amenities: Mapped[list] = mapped_column(JSON, default=list)
    transport: Mapped[list] = mapped_column(JSON, default=list)
    business_districts: Mapped[list] = mapped_column(JSON, default=list)
    infrastructure: Mapped[list] = mapped_column(JSON, default=list)
    image_url: Mapped[str | None] = mapped_column(String(500))

    metrics: Mapped[list["AreaMetric"]] = relationship(back_populates="area", cascade="all, delete-orphan")


class AreaMetric(Base):
    """Time series of area-level market indicators with provenance."""

    __tablename__ = "area_metrics"
    __table_args__ = (
        UniqueConstraint("area_id", "metric", "property_type", "period", "source_id", name="uq_area_metric"),
        Index("ix_area_metric_lookup", "area_id", "metric", "period"),
    )
    id: Mapped[uuid.UUID] = _uuid_pk()
    area_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"))
    metric: Mapped[MetricKind] = mapped_column(_enum(MetricKind))
    property_type: Mapped[str] = mapped_column(String(20), default="all")
    period: Mapped[date] = mapped_column(Date)  # first day of the measured month
    value: Mapped[Decimal] = mapped_column(Numeric(16, 4))
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))
    published_at: Mapped[date | None] = mapped_column(Date)

    area: Mapped[Area] = relationship(back_populates="metrics")
    source: Mapped[DataSource] = relationship()


class Developer(TimestampMixin, Base):
    __tablename__ = "developers"
    id: Mapped[uuid.UUID] = _uuid_pk()
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(String(300))
    logo_url: Mapped[str | None] = mapped_column(String(500))
    established_year: Mapped[int | None]
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus), default=VerificationStatus.pending
    )
    licence_number: Mapped[str | None] = mapped_column(String(60))


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    id: Mapped[uuid.UUID] = _uuid_pk()
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    developer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("developers.id"), index=True)
    area_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("areas.id"), index=True)
    status: Mapped[ProjectStatus] = mapped_column(_enum(ProjectStatus))
    launch_date: Mapped[date | None] = mapped_column(Date)
    expected_completion: Mapped[date | None] = mapped_column(Date)
    actual_completion: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus), default=VerificationStatus.pending
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_sources.id"))

    developer: Mapped[Developer] = relationship()
    area: Mapped[Area] = relationship()


class Broker(TimestampMixin, Base):
    __tablename__ = "brokers"
    id: Mapped[uuid.UUID] = _uuid_pk()
    company_name: Mapped[str] = mapped_column(String(160))
    licence_number: Mapped[str | None] = mapped_column(String(60))
    licence_authority: Mapped[str | None] = mapped_column(String(80))
    licence_expiry: Mapped[date | None] = mapped_column(Date)
    contact_email: Mapped[str | None] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(30))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus), default=VerificationStatus.pending
    )
    verified_at: Mapped[datetime | None] = mapped_column(TZDateTime)


class Property(TimestampMixin, Base):
    __tablename__ = "properties"
    __table_args__ = (
        Index("ix_property_search", "area_id", "property_type", "asking_price"),
        Index("ix_property_status", "is_active", "verification_status"),
    )
    id: Mapped[uuid.UUID] = _uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    area_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("areas.id"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"), index=True)
    developer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("developers.id"), index=True)
    broker_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brokers.id"), index=True)
    property_type: Mapped[PropertyType] = mapped_column(_enum(PropertyType))
    bedrooms: Mapped[int] = mapped_column(Integer, default=0)  # 0 = studio
    bathrooms: Mapped[int] = mapped_column(Integer, default=1)
    size_sqft: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    asking_price: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="AED")
    completion_status: Mapped[CompletionStatus] = mapped_column(_enum(CompletionStatus))
    completion_date: Mapped[date | None] = mapped_column(Date)
    furnished: Mapped[bool] = mapped_column(Boolean, default=False)
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    images: Mapped[list] = mapped_column(JSON, default=list)
    floor_plans: Mapped[list] = mapped_column(JSON, default=list)
    video_url: Mapped[str | None] = mapped_column(String(500))
    virtual_tour_url: Mapped[str | None] = mapped_column(String(500))
    # Rent: either an observed/verified figure or a platform estimate; never presented as fact unless verified.
    annual_rent: Mapped[Decimal | None] = mapped_column(Money)
    annual_rent_is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    service_charge_per_sqft: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    permit_number: Mapped[str | None] = mapped_column(String(60))  # advertising permit where applicable
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus), default=VerificationStatus.pending
    )
    verified_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    listed_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)

    area: Mapped[Area] = relationship()
    project: Mapped[Project | None] = relationship()
    developer: Mapped[Developer | None] = relationship()
    broker: Mapped[Broker | None] = relationship()
    source: Mapped[DataSource] = relationship()


class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[uuid.UUID] = _uuid_pk()
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    price: Mapped[Decimal] = mapped_column(Money)
    recorded_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))


class RentalEvidence(Base):
    __tablename__ = "rental_evidence"
    __table_args__ = (Index("ix_rental_lookup", "area_id", "property_type", "bedrooms"),)
    id: Mapped[uuid.UUID] = _uuid_pk()
    area_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"))
    property_type: Mapped[PropertyType] = mapped_column(_enum(PropertyType))
    bedrooms: Mapped[int] = mapped_column(Integer)
    size_sqft: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    annual_rent: Mapped[Decimal] = mapped_column(Money)
    observed_on: Mapped[date] = mapped_column(Date)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))


# ---------------------------------------------------------------- user research data
class Calculation(Base):
    __tablename__ = "calculations"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id", ondelete="SET NULL"))
    name: Mapped[str | None] = mapped_column(String(120))
    inputs: Mapped[dict] = mapped_column(JSON)
    outputs: Mapped[dict] = mapped_column(JSON)
    engine_version: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)


class Comparison(TimestampMixin, Base):
    __tablename__ = "comparisons"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    property_ids: Mapped[list] = mapped_column(JSON)


class Portfolio(TimestampMixin, Base):
    __tablename__ = "portfolios"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    holdings: Mapped[list["Holding"]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")


class Holding(TimestampMixin, Base):
    """A property the user owns or tracks. All amounts are user-recorded actuals unless labelled."""

    __tablename__ = "holdings"
    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(160))
    location: Mapped[str] = mapped_column(String(160))
    purchase_price: Mapped[Decimal] = mapped_column(Money)
    purchase_date: Mapped[date] = mapped_column(Date)
    ownership_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("100"))
    acquisition_costs: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    mortgage_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    mortgage_rate_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0"))
    mortgage_years: Mapped[int] = mapped_column(Integer, default=0)
    annual_rent: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    annual_service_charges: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    annual_other_expenses: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    is_tracking_only: Mapped[bool] = mapped_column(Boolean, default=False)

    portfolio: Mapped[Portfolio] = relationship(back_populates="holdings")
    cash_flows: Mapped[list["CashFlow"]] = relationship(back_populates="holding", cascade="all, delete-orphan")
    valuations: Mapped[list["Valuation"]] = relationship(back_populates="holding", cascade="all, delete-orphan")


class CashFlow(Base):
    __tablename__ = "cash_flows"
    id: Mapped[uuid.UUID] = _uuid_pk()
    holding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("holdings.id", ondelete="CASCADE"), index=True)
    kind: Mapped[CashFlowKind] = mapped_column(_enum(CashFlowKind))
    category: Mapped[str] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Money)
    occurred_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))

    holding: Mapped[Holding] = relationship(back_populates="cash_flows")


class Valuation(Base):
    __tablename__ = "valuations"
    id: Mapped[uuid.UUID] = _uuid_pk()
    holding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("holdings.id", ondelete="CASCADE"), index=True)
    value: Mapped[Decimal] = mapped_column(Money)
    valued_on: Mapped[date] = mapped_column(Date)
    basis: Mapped[str] = mapped_column(String(30))  # user_estimate | formal_valuation | area_index_estimate

    holding: Mapped[Holding] = relationship(back_populates="valuations")


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("user_id", "item_type", "item_id", name="uq_watch"),)
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_type: Mapped[WatchType] = mapped_column(_enum(WatchType))
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)


class Alert(TimestampMixin, Base):
    __tablename__ = "alerts"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    alert_type: Mapped[AlertType] = mapped_column(_enum(AlertType))
    criteria: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Notification(Base):
    __tablename__ = "notifications"
    # dedupe_key prevents the same verified event from notifying a user twice.
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),)
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(String(1000))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    read_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)


# ---------------------------------------------------------------- AI
class AISession(TimestampMixin, Base):
    __tablename__ = "ai_sessions"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    messages: Mapped[list["AIMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="AIMessage.created_at"
    )


class AIMessage(Base):
    __tablename__ = "ai_messages"
    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ai_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    property_ids: Mapped[list] = mapped_column(JSON, default=list)
    tool_calls: Mapped[list] = mapped_column(JSON, default=list)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ok")  # ok | error | refused | insufficient_data
    feedback: Mapped[int | None] = mapped_column(Integer)  # -1, 1
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)

    session: Mapped[AISession] = relationship(back_populates="messages")


# ---------------------------------------------------------------- commerce
class Plan(TimestampMixin, Base):
    __tablename__ = "plans"
    id: Mapped[uuid.UUID] = _uuid_pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    price_monthly: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="AED")
    features: Mapped[list] = mapped_column(JSON, default=list)
    # limits: ai_questions_per_day, max_compare, max_portfolios, max_watchlist, reports, advanced_analysis
    limits: Mapped[dict] = mapped_column(JSON, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Subscription(TimestampMixin, Base):
    __tablename__ = "subscriptions"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"))
    status: Mapped[SubscriptionStatus] = mapped_column(_enum(SubscriptionStatus))
    current_period_start: Mapped[datetime] = mapped_column(TZDateTime)
    current_period_end: Mapped[datetime] = mapped_column(TZDateTime)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    provider: Mapped[str] = mapped_column(String(30))
    provider_ref: Mapped[str | None] = mapped_column(String(120))

    plan: Mapped[Plan] = relationship()


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subscriptions.id", ondelete="SET NULL"))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[PaymentStatus] = mapped_column(_enum(PaymentStatus))
    provider: Mapped[str] = mapped_column(String(30))
    provider_ref: Mapped[str | None] = mapped_column(String(120))
    receipt_number: Mapped[str] = mapped_column(String(40), unique=True)
    description: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now)


class UsageCounter(Base):
    __tablename__ = "usage_counters"
    __table_args__ = (UniqueConstraint("user_id", "metric", "day", name="uq_usage"),)
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    metric: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(Integer, default=0)


class Lead(TimestampMixin, Base):
    __tablename__ = "leads"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id", ondelete="SET NULL"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    broker_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brokers.id", ondelete="SET NULL"), index=True)
    developer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("developers.id", ondelete="SET NULL"), index=True
    )
    consent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("consent_records.id"))
    contact_preference: Mapped[str] = mapped_column(String(20))  # email | phone | whatsapp
    message: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[LeadStatus] = mapped_column(_enum(LeadStatus), default=LeadStatus.new)
    first_response_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    partner_notes: Mapped[str | None] = mapped_column(Text)


# ---------------------------------------------------------------- content & operations
class MarketReport(TimestampMixin, Base):
    __tablename__ = "market_reports"
    id: Mapped[uuid.UUID] = _uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(String(1000))
    body: Mapped[str] = mapped_column(Text)
    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"), index=True)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    geographic_coverage: Mapped[str] = mapped_column(String(160))
    methodology: Mapped[str] = mapped_column(Text)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))
    status: Mapped[ReportStatus] = mapped_column(_enum(ReportStatus), default=ReportStatus.draft)
    published_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    source: Mapped[DataSource] = relationship()
    area: Mapped[Area | None] = relationship()


class SupportTicket(TimestampMixin, Base):
    __tablename__ = "support_tickets"
    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[TicketCategory] = mapped_column(_enum(TicketCategory))
    subject: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    related_type: Mapped[str | None] = mapped_column(String(30))
    related_id: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[TicketStatus] = mapped_column(_enum(TicketStatus), default=TicketStatus.open)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution: Mapped[str | None] = mapped_column(Text)


class Setting(Base):
    """Admin-configurable key/value settings (AI config, feature flags)."""

    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now, onupdate=_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)
    id: Mapped[uuid.UUID] = _uuid_pk()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=_now, index=True)
