import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import and_, select

from app.core.deps import DB, CurrentUser, OptionalUser
from app.models import CompletionStatus, PriceHistory, Property, PropertyType
from app.schemas import PropertyCard, PropertyPage
from app.services import entitlements, finance, market, scoring
from app.services import properties as props

router = APIRouter(prefix="/properties", tags=["properties"])


@router.get("", response_model=PropertyPage)
def search(
    db: DB,
    q: Annotated[str | None, Query(max_length=100)] = None,
    min_price: Annotated[Decimal | None, Query(ge=0)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0)] = None,
    area: Annotated[list[str] | None, Query(max_length=20)] = None,
    type: Annotated[list[PropertyType] | None, Query()] = None,
    bedrooms: Annotated[list[int] | None, Query(max_length=10)] = None,
    min_bathrooms: Annotated[int | None, Query(ge=0, le=20)] = None,
    min_size: Annotated[Decimal | None, Query(ge=0)] = None,
    max_size: Annotated[Decimal | None, Query(ge=0)] = None,
    completion: CompletionStatus | None = None,
    developer: Annotated[list[str] | None, Query(max_length=20)] = None,
    completion_before: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    furnished: bool | None = None,
    verified_only: bool = False,
    bbox: Annotated[str | None, Query(pattern=r"^-?\d+(\.\d+)?(,-?\d+(\.\d+)?){3}$",
                                      description="south,west,north,east")] = None,
    sort: Annotated[str, Query(pattern="^(price_asc|price_desc|newest|yield_desc|relevance)$")] = "relevance",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    box = tuple(float(x) for x in bbox.split(",")) if bbox else None
    query = props.apply_filters(
        props.base_query(), text=q, min_price=min_price, max_price=max_price, area_slugs=area,
        property_types=type, bedrooms=bedrooms, min_bathrooms=min_bathrooms, min_size=min_size,
        max_size=max_size, completion=completion, developer_slugs=developer,
        completion_before=completion_before, furnished=furnished, verified_only=verified_only, bbox=box,
    )
    total = props.count(db, query)
    rows = db.scalars(
        query.order_by(props.SORTS[sort], Property.id).offset((page - 1) * page_size).limit(page_size)
    ).unique().all()
    return {"items": [props.card(p) for p in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/recommended", response_model=list[PropertyCard])
def recommended(db: DB, user: OptionalUser, limit: Annotated[int, Query(ge=1, le=20)] = 8) -> list[dict]:
    """Listings matching the user's stated preferences (budget, locations). Rule-based, not predictive."""
    q = props.base_query()
    prefs = user.preferences if user else None
    if prefs:
        q = props.apply_filters(
            q, min_price=prefs.budget_min, max_price=prefs.budget_max, area_slugs=prefs.locations or None,
            completion=CompletionStatus.off_plan if "off_plan" in (prefs.objectives or []) and len(prefs.objectives) == 1 else None,
        )
    sort = props.SORTS["yield_desc"] if prefs and "rental_income" in (prefs.objectives or []) else props.SORTS["newest"]
    rows = db.scalars(q.order_by(sort, Property.id).limit(limit)).unique().all()
    if not rows and prefs:  # fall back to newest listings rather than an empty home screen
        rows = db.scalars(props.base_query().order_by(props.SORTS["newest"]).limit(limit)).unique().all()
    return [props.card(p) for p in rows]


@router.get("/map")
def map_pins(
    db: DB,
    bbox: Annotated[str, Query(pattern=r"^-?\d+(\.\d+)?(,-?\d+(\.\d+)?){3}$")],
    type: Annotated[list[PropertyType] | None, Query()] = None,
    max_price: Annotated[Decimal | None, Query(ge=0)] = None,
) -> list[dict]:
    box = tuple(float(x) for x in bbox.split(","))
    q = props.apply_filters(props.base_query(), bbox=box, property_types=type, max_price=max_price)
    rows = db.scalars(q.where(and_(Property.latitude.is_not(None), Property.longitude.is_not(None))).limit(500)).unique().all()
    return [
        {"id": str(p.id), "lat": p.latitude, "lng": p.longitude, "price": p.asking_price, "title": p.title,
         "type": p.property_type.value, "bedrooms": p.bedrooms, "image": (p.images or [None])[0]}
        for p in rows
    ]


def _get_or_404(db, property_id: uuid.UUID) -> Property:
    p = props.get_active(db, property_id)
    if p is None:
        raise HTTPException(404, "Property not found")
    return p


@router.get("/{property_id}")
def detail(property_id: uuid.UUID, db: DB) -> dict:
    p = _get_or_404(db, property_id)
    card = PropertyCard.model_validate(props.card(p)).model_dump(mode="json")
    rental = market.rental_estimate(db, p.area_id, p.property_type.value, p.bedrooms)
    rent = p.annual_rent if p.annual_rent is not None else (rental["annual_rent"] if rental else None)
    fin = None
    if rent:
        r = finance.quick_net_estimate(p.asking_price, rent, p.size_sqft, p.service_charge_per_sqft)
        fin = {
            "asking_price": {
                "value": str(p.asking_price),
                "basis": "verified" if p.verification_status.value == "verified" else "listing (unverified)",
            },
            "price_per_sqft": {"value": card["price_per_sqft"], "basis": "calculated"},
            "estimated_annual_rent": {
                "value": str(rent),
                "basis": "verified" if p.annual_rent_is_verified else ("listing estimate" if p.annual_rent else "comparable evidence median"),
            },
            "gross_yield_pct": {"value": str(r.gross_rental_yield_pct), "basis": "estimate"},
            "net_yield_pct": {"value": str(r.net_rental_yield_pct), "basis": "estimate (standard assumptions)"},
            "total_acquisition_cost": {"value": str(r.total_purchase_cost), "basis": "estimate (standard assumptions)"},
            "assumptions": finance.STANDARD_ASSUMPTIONS,
        }
    history = db.scalars(
        select(PriceHistory).where(PriceHistory.property_id == p.id).order_by(PriceHistory.recorded_at)
    ).all()
    similar_q = props.apply_filters(
        props.base_query(), area_slugs=[p.area.slug], property_types=[p.property_type],
        bedrooms=[max(p.bedrooms - 1, 0), p.bedrooms, p.bedrooms + 1],
        min_price=p.asking_price * Decimal("0.7"), max_price=p.asking_price * Decimal("1.3"),
    ).where(Property.id != p.id)
    similar = db.scalars(similar_q.order_by(props.SORTS["newest"]).limit(6)).unique().all()
    return {
        **card,
        "description": p.description,
        "images": p.images,
        "floor_plans": p.floor_plans,
        "video_url": p.video_url,
        "virtual_tour_url": p.virtual_tour_url,
        "completion_date": p.completion_date,
        "furnished": p.furnished,
        "service_charge_per_sqft": p.service_charge_per_sqft,
        "permit_number": p.permit_number,
        "project": {"id": str(p.project.id), "name": p.project.name, "status": p.project.status.value,
                    "expected_completion": p.project.expected_completion} if p.project else None,
        "developer_profile": {"id": str(p.developer.id), "name": p.developer.name, "slug": p.developer.slug,
                              "verification_status": p.developer.verification_status.value,
                              "established_year": p.developer.established_year,
                              "description": p.developer.description} if p.developer else None,
        "has_broker": p.broker_id is not None or p.developer_id is not None,
        "financials": fin,
        "comparable_rental_evidence": rental,
        "price_history": [{"price": h.price, "recorded_at": h.recorded_at} for h in history],
        "similar": [PropertyCard.model_validate(props.card(s)).model_dump(mode="json") for s in similar],
        "source": market.source_ref(p.source, scope=f"listing {p.id}"),
    }


@router.get("/{property_id}/analysis")
def analysis(property_id: uuid.UUID, db: DB, user: CurrentUser) -> dict:
    """Deterministic investment analysis (Screen 15 data). Advanced breakdown requires Premium."""
    p = _get_or_404(db, property_id)
    score = scoring.score_property(db, p)
    limits = entitlements.limits_for(db, user)
    if not limits.get("advanced_analysis"):
        return {
            "overall": score["overall"],
            "confidence_level": score["confidence_level"],
            "locked": True,
            "message": "Upgrade to Premium for the full component breakdown, cash-flow analysis and comparables.",
            "disclaimer": score["disclaimer"],
        }
    rental = market.rental_estimate(db, p.area_id, p.property_type.value, p.bedrooms)
    rent = p.annual_rent or (rental["annual_rent"] if rental else None)
    cash = None
    if rent:
        r = finance.quick_net_estimate(p.asking_price, rent, p.size_sqft, p.service_charge_per_sqft)
        cash = {
            "total_purchase_cost": r.total_purchase_cost, "annual_gross_rent": r.annual_gross_rent,
            "effective_rental_income": r.effective_rental_income, "operating_expenses": r.operating_expenses,
            "net_operating_income": r.net_operating_income, "gross_yield_pct": r.gross_rental_yield_pct,
            "net_yield_pct": r.net_rental_yield_pct, "monthly_cash_flow": r.monthly_cash_flow,
            "assumptions": finance.STANDARD_ASSUMPTIONS, "formulas": finance.FORMULAS,
        }
    area_overview = market.area_overview(db, p.area)
    return {"locked": False, "score": score, "cash_flow": cash, "comparable_rental_evidence": rental,
            "area_indicators": area_overview}
