"""Tools the AI assistant may call. Each returns platform data plus the sources it came from.

The model never receives database access or free-form query power: every tool is read-only,
validates its input, and caps result sizes.
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    Area,
    CompletionStatus,
    Developer,
    MarketReport,
    MetricKind,
    Project,
    PropertyType,
    ReportStatus,
)
from app.services import finance, market, scoring
from app.services import properties as props


class ToolError(Exception):
    pass


# ---------------------------------------------------------------- input schemas
class SearchIn(BaseModel):
    text: str | None = Field(default=None, max_length=100)
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    area_slugs: list[str] | None = Field(default=None, max_length=10)
    property_types: list[PropertyType] | None = None
    bedrooms: list[int] | None = Field(default=None, max_length=8)
    completion: CompletionStatus | None = None
    sort: str = Field(default="relevance", pattern="^(price_asc|price_desc|newest|yield_desc|relevance)$")
    limit: int = Field(default=6, ge=1, le=10)


class IdIn(BaseModel):
    property_id: uuid.UUID


class AreaIn(BaseModel):
    area_slug: str = Field(max_length=80)


class CompareToolIn(BaseModel):
    property_ids: list[uuid.UUID] = Field(min_length=2, max_length=4)


class ReportsIn(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    area_slug: str | None = Field(default=None, max_length=80)


class DeveloperIn(BaseModel):
    name_or_slug: str = Field(max_length=100)


class CalcToolIn(BaseModel):
    purchase_price: Decimal = Field(gt=0)
    expected_annual_rent: Decimal = Field(ge=0)
    mortgage_amount: Decimal = Field(default=Decimal("0"), ge=0)
    interest_rate_pct: Decimal = Field(default=Decimal("0"), ge=0, le=50)
    mortgage_years: int = Field(default=0, ge=0, le=35)
    service_charges_annual: Decimal = Field(default=Decimal("0"), ge=0)
    vacancy_pct: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    management_fee_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    maintenance_annual: Decimal = Field(default=Decimal("0"), ge=0)
    holding_years: int = Field(default=5, ge=1, le=30)
    annual_appreciation_pct: Decimal = Field(default=Decimal("0"), ge=-50, le=50)


# ---------------------------------------------------------------- definitions sent to the model
TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_properties",
        "description": "Search active property listings on the Aqariq platform. Returns at most 10 listings "
        "with price, size, rent basis (verified/estimate/unavailable) and verification status. Use this "
        "before naming any specific property; never mention a listing that this tool did not return.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Free text: project, area or developer name"},
                "min_price": {"type": "number", "description": "Minimum asking price in AED"},
                "max_price": {"type": "number", "description": "Maximum asking price in AED"},
                "area_slugs": {"type": "array", "items": {"type": "string"},
                               "description": "Area slugs from list_areas, e.g. dubai-marina"},
                "property_types": {"type": "array", "items": {"type": "string", "enum": [t.value for t in PropertyType]}},
                "bedrooms": {"type": "array", "items": {"type": "integer"}, "description": "0 = studio"},
                "completion": {"type": "string", "enum": ["ready", "off_plan"]},
                "sort": {"type": "string", "enum": ["price_asc", "price_desc", "newest", "yield_desc", "relevance"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_property_details",
        "description": "Full details for one listing, including the platform's rule-based investment score "
        "with each component's inputs and rule, comparable rental evidence and a standard-assumption net "
        "yield estimate.",
        "input_schema": {
            "type": "object",
            "properties": {"property_id": {"type": "string", "description": "Property UUID"}},
            "required": ["property_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_properties",
        "description": "Side-by-side comparison of 2–4 listings with the same standard assumptions applied "
        "to each, plus a list of comparability limitations.",
        "input_schema": {
            "type": "object",
            "properties": {"property_ids": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 4}},
            "required": ["property_ids"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_areas",
        "description": "List the Dubai areas the platform has data for, with slugs.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_area_insights",
        "description": "Area market indicators (average price per sq ft, average rent, gross yield, "
        "transactions) with their period, source and publication date, plus 12-month change where the "
        "series allows it.",
        "input_schema": {
            "type": "object",
            "properties": {"area_slug": {"type": "string"}},
            "required": ["area_slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "calculate_investment",
        "description": "Run the platform's deterministic investment calculator. Use this for every return, "
        "yield, mortgage or cash-flow figure — never compute these yourself. Percentages are given as "
        "percentages (5 = 5%).",
        "input_schema": {
            "type": "object",
            "properties": {
                "purchase_price": {"type": "number"},
                "expected_annual_rent": {"type": "number"},
                "mortgage_amount": {"type": "number"},
                "interest_rate_pct": {"type": "number"},
                "mortgage_years": {"type": "integer"},
                "service_charges_annual": {"type": "number"},
                "vacancy_pct": {"type": "number"},
                "management_fee_pct": {"type": "number"},
                "maintenance_annual": {"type": "number"},
                "holding_years": {"type": "integer"},
                "annual_appreciation_pct": {"type": "number"},
            },
            "required": ["purchase_price", "expected_annual_rent"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_market_reports",
        "description": "Search published market research reports (with period, coverage, methodology and "
        "source).",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "area_slug": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_developer",
        "description": "Developer profile, verification status and the projects recorded on the platform.",
        "input_schema": {
            "type": "object",
            "properties": {"name_or_slug": {"type": "string"}},
            "required": ["name_or_slug"],
            "additionalProperties": False,
        },
    },
]


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if hasattr(v, "value"):
        return v.value
    return v


class ToolContext:
    """Executes tools and accumulates the sources and property ids they touched."""

    def __init__(self, db: Session):
        self.db = db
        self.sources: dict[str, dict] = {}
        self.property_ids: list[str] = []

    def _add_source(self, ref: dict | None) -> None:
        if ref:
            key = f"{ref.get('source_id')}:{ref.get('published')}"
            self.sources.setdefault(key, ref)

    def _add_property(self, pid: str) -> None:
        if pid not in self.property_ids:
            self.property_ids.append(pid)

    def run(self, name: str, raw_input: dict) -> str:
        handler = getattr(self, f"_t_{name}", None)
        if handler is None:
            raise ToolError(f"Unknown tool {name}")
        try:
            result = handler(raw_input or {})
        except ValidationError as e:
            raise ToolError(f"Invalid input: {e.errors(include_url=False)[:3]}") from None
        except finance.CalculationError as e:
            raise ToolError(str(e)) from None
        return json.dumps(_jsonable(result), ensure_ascii=False)

    # -- tools
    def _t_search_properties(self, raw: dict) -> dict:
        a = SearchIn.model_validate(raw)
        q = props.apply_filters(
            props.base_query(), text=a.text, min_price=a.min_price, max_price=a.max_price,
            area_slugs=a.area_slugs, property_types=a.property_types, bedrooms=a.bedrooms,
            completion=a.completion,
        )
        total = props.count(self.db, q)
        rows = self.db.scalars(q.order_by(props.SORTS[a.sort]).limit(a.limit)).unique().all()
        for p in rows:
            self._add_property(str(p.id))
            self._add_source(market.source_ref(p.source, scope=f"listing {p.id}"))
        return {"total_matching": total, "returned": len(rows), "listings": [props.ai_summary(p) for p in rows]}

    def _t_get_property_details(self, raw: dict) -> dict:
        a = IdIn.model_validate(raw)
        p = props.get_active(self.db, a.property_id)
        if p is None:
            raise ToolError("Property not found or no longer active")
        self._add_property(str(p.id))
        self._add_source(market.source_ref(p.source, scope=f"listing {p.id}"))
        rental = market.rental_estimate(self.db, p.area_id, p.property_type.value, p.bedrooms)
        if rental:
            for s in rental["sources"]:
                self._add_source(s)
        rent = p.annual_rent or (rental["annual_rent"] if rental else None)
        net = None
        if rent:
            r = finance.quick_net_estimate(p.asking_price, rent, p.size_sqft, p.service_charge_per_sqft)
            net = {
                "total_purchase_cost": r.total_purchase_cost, "net_operating_income": r.net_operating_income,
                "gross_yield_pct": r.gross_rental_yield_pct, "net_yield_pct": r.net_rental_yield_pct,
                "assumptions": finance.STANDARD_ASSUMPTIONS,
                "rent_used": str(rent),
                "rent_basis": "listing" if p.annual_rent else "comparable rental evidence median",
            }
        score = scoring.score_property(self.db, p)
        return {
            "property": props.ai_summary(p),
            "description": (p.description or "")[:1500],
            "investment_score": score,
            "comparable_rental_evidence": rental,
            "standard_net_yield_estimate": net,
        }

    def _t_compare_properties(self, raw: dict) -> dict:
        a = CompareToolIn.model_validate(raw)
        from app.services.compare import build_comparison  # local import avoids a cycle

        result = build_comparison(self.db, a.property_ids)
        for row in result["properties"]:
            self._add_property(row["id"])
        for s in result["sources"]:
            self._add_source(s)
        return result

    def _t_list_areas(self, raw: dict) -> dict:
        rows = self.db.scalars(select(Area).order_by(Area.name)).all()
        return {"areas": [{"slug": a.slug, "name": a.name} for a in rows]}

    def _t_get_area_insights(self, raw: dict) -> dict:
        a = AreaIn.model_validate(raw)
        area = self.db.scalar(select(Area).where(Area.slug == a.area_slug))
        if area is None:
            raise ToolError("Unknown area slug; call list_areas first")
        overview = market.area_overview(self.db, area)
        for v in overview.values():
            if isinstance(v, dict):
                self._add_source({**v["source"], "scope": area.name})
        series = market.metric_series(self.db, area.id, MetricKind.avg_price_sqft)
        rent_series = market.metric_series(self.db, area.id, MetricKind.avg_annual_rent)
        return {
            "area": {"name": area.name, "slug": area.slug, "description": (area.description or "")[:800],
                     "transport": area.transport, "business_districts": area.business_districts,
                     "infrastructure": area.infrastructure},
            "latest_indicators": overview,
            "price_per_sqft_change": market.price_change_pct(series),
            "rent_change": market.price_change_pct(rent_series),
            "note": "Historical data only. No forecast is implied.",
        }

    def _t_calculate_investment(self, raw: dict) -> dict:
        a = CalcToolIn.model_validate(raw)
        r = finance.calculate(finance.InvestmentInputs(**a.model_dump()))
        out = {k: v for k, v in r.__dict__.items() if k != "projections"}
        out["projection_summary"] = [
            {"year": y.year, "cash_flow": y.cash_flow, "loan_balance_end": y.loan_balance_end,
             "projected_value": y.projected_value} for y in r.projections
        ]
        out["inputs_used"] = a.model_dump()
        out["formulas"] = finance.FORMULAS
        self._add_source({"source_id": "calculator", "name": f"Aqariq calculation engine v{finance.ENGINE_VERSION}",
                          "kind": "calculation", "url": None, "published": None, "scope": "user inputs",
                          "is_demo": False})
        return out

    def _t_search_market_reports(self, raw: dict) -> dict:
        a = ReportsIn.model_validate(raw)
        q = select(MarketReport).where(MarketReport.status == ReportStatus.published)
        if a.area_slug:
            q = q.join(Area, MarketReport.area_id == Area.id).where(Area.slug == a.area_slug)
        if a.query:
            like = f"%{a.query.replace('%', '').replace('_', '')}%"
            q = q.where(or_(MarketReport.title.ilike(like), MarketReport.summary.ilike(like), MarketReport.body.ilike(like)))
        rows = self.db.scalars(q.order_by(MarketReport.period_end.desc()).limit(5)).all()
        out = []
        for r in rows:
            ref = market.source_ref(r.source, r.published_at.date() if r.published_at else None, r.geographic_coverage)
            self._add_source({**ref, "name": f"{r.title} ({r.source.name})"})
            out.append({
                "title": r.title, "summary": r.summary, "body_excerpt": r.body[:2000],
                "period": f"{r.period_start.isoformat()} to {r.period_end.isoformat()}",
                "coverage": r.geographic_coverage, "methodology": r.methodology[:600], "source": ref,
            })
        return {"reports": out}

    def _t_get_developer(self, raw: dict) -> dict:
        a = DeveloperIn.model_validate(raw)
        term = a.name_or_slug.strip()
        d = self.db.scalar(
            select(Developer).where(or_(Developer.slug == term.lower(), Developer.name.ilike(term.replace("%", ""))))
        )
        if d is None:
            raise ToolError("Developer not found on the platform")
        projects = self.db.scalars(select(Project).where(Project.developer_id == d.id).limit(30)).all()
        return {
            "developer": {"name": d.name, "slug": d.slug, "verification": d.verification_status.value,
                          "established_year": d.established_year, "description": (d.description or "")[:800]},
            "projects": [
                {"name": p.name, "status": p.status.value, "verification": p.verification_status.value,
                 "expected_completion": p.expected_completion, "actual_completion": p.actual_completion}
                for p in projects
            ],
            "note": "Only projects recorded on this platform are listed; this is not a complete track record.",
        }
