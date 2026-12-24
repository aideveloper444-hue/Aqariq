import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select

from app.core.deps import DB, CurrentUser
from app.models import (
    Area,
    Developer,
    MarketReport,
    MetricKind,
    Project,
    Property,
    ReportStatus,
    VerificationStatus,
)
from app.services import entitlements, market

router = APIRouter(tags=["market"])


@router.get("/areas")
def list_areas(db: DB) -> list[dict]:
    rows = db.scalars(select(Area).order_by(Area.name)).all()
    out = []
    for a in rows:
        ppsf = market.latest_metric(db, a.id, MetricKind.avg_price_sqft)
        gy = market.latest_metric(db, a.id, MetricKind.gross_yield_pct)
        out.append({
            "id": str(a.id), "slug": a.slug, "name": a.name, "latitude": a.latitude, "longitude": a.longitude,
            "image_url": a.image_url,
            "avg_price_sqft": ppsf, "gross_yield_pct": gy,
        })
    return out


def _area_or_404(db, slug: str) -> Area:
    a = db.scalar(select(Area).where(Area.slug == slug))
    if a is None:
        raise HTTPException(404, "Area not found")
    return a


@router.get("/areas/{slug}")
def area_detail(slug: Annotated[str, Path(pattern=r"^[a-z0-9-]{1,80}$")], db: DB) -> dict:
    a = _area_or_404(db, slug)
    series = {
        m.value: market.metric_series(db, a.id, m)
        for m in (MetricKind.avg_price_sqft, MetricKind.avg_annual_rent, MetricKind.transactions, MetricKind.gross_yield_pct)
    }
    type_mix = db.execute(
        select(Property.property_type, func.count()).where(Property.area_id == a.id, Property.is_active.is_(True))
        .group_by(Property.property_type)
    ).all()
    return {
        "id": str(a.id), "slug": a.slug, "name": a.name, "description": a.description,
        "latitude": a.latitude, "longitude": a.longitude, "boundary_geojson": a.boundary_geojson,
        "image_url": a.image_url, "amenities": a.amenities, "transport": a.transport,
        "business_districts": a.business_districts, "infrastructure": a.infrastructure,
        "indicators": market.area_overview(db, a),
        "series": series,
        "price_change_12m": market.price_change_pct(series["avg_price_sqft"]),
        "rent_change_12m": market.price_change_pct(series["avg_annual_rent"]),
        "property_type_mix": [{"type": t.value, "count": c} for t, c in type_mix],
        "note": "Historical data. Not a forecast.",
    }


@router.get("/market/overview")
def market_overview(db: DB) -> dict:
    """Dubai-wide headline indicators: averages across areas for the latest common period, with sources."""
    areas = db.scalars(select(Area)).all()
    collected: dict[str, list] = {"avg_price_sqft": [], "gross_yield_pct": [], "transactions": []}
    sources: dict[str, dict] = {}
    periods = set()
    for a in areas:
        for key in collected:
            m = market.latest_metric(db, a.id, MetricKind(key))
            if m:
                collected[key].append(m["value"])
                sources[m["source"]["source_id"]] = m["source"]
                periods.add(m["period"])
    def avg(vals):
        return (sum(Decimal(v) for v in vals) / len(vals)).quantize(Decimal("0.01")) if vals else None

    price_changes = [
        c["change_pct"] for a in areas
        if (c := market.price_change_pct(market.metric_series(db, a.id, MetricKind.avg_price_sqft)))
    ]
    new_listings = db.scalar(select(func.count()).select_from(Property).where(Property.is_active.is_(True))) or 0
    return {
        "average_price_per_sqft": {"value": avg(collected["avg_price_sqft"]), "method": "simple average across covered areas"},
        "average_gross_yield_pct": {"value": avg(collected["gross_yield_pct"]), "method": "simple average across covered areas"},
        "price_movement_12m_pct": {"value": avg(price_changes), "method": "average of area 12-month price-per-sq-ft changes"},
        "monthly_transactions": {"value": sum(collected["transactions"]) if collected["transactions"] else None,
                                 "method": "sum across covered areas, latest month"},
        "active_opportunities": {"value": new_listings, "method": "active listings on platform"},
        "geographic_scope": f"{len(areas)} Dubai areas covered on the platform",
        "periods": sorted(periods),
        "sources": list(sources.values()),
    }


@router.get("/market/compare-areas")
def compare_areas(db: DB, user: CurrentUser, areas: Annotated[list[str], Query(min_length=2, max_length=4)]) -> dict:
    entitlements.require_feature(db, user, "market_intelligence_advanced")
    result = []
    for slug in areas:
        a = _area_or_404(db, slug)
        price = market.metric_series(db, a.id, MetricKind.avg_price_sqft)
        rent = market.metric_series(db, a.id, MetricKind.avg_annual_rent)
        result.append({
            "slug": a.slug, "name": a.name,
            "indicators": market.area_overview(db, a),
            "price_series": price, "rent_series": rent,
            "transactions_series": market.metric_series(db, a.id, MetricKind.transactions),
            "supply_series": market.metric_series(db, a.id, MetricKind.new_supply_units),
            "price_change_12m": market.price_change_pct(price),
            "rent_change_12m": market.price_change_pct(rent),
            "risks": _area_risks(db, a),
        })
    return {"areas": result, "note": "Historical data with sources per series. No forecast is implied."}


def _area_risks(db, a: Area) -> list[str]:
    risks = []
    supply = market.metric_series(db, a.id, MetricKind.new_supply_units, limit=12)
    if supply and sum(float(s["value"]) for s in supply) > 3000:
        risks.append("Significant recorded new supply in the last 12 months may pressure rents and prices.")
    offplan = db.scalar(
        select(func.count()).select_from(Project).where(Project.area_id == a.id, Project.status != "completed")
    ) or 0
    if offplan >= 3:
        risks.append(f"{offplan} projects under construction or announced: delivery and supply risk.")
    if market.latest_metric(db, a.id, MetricKind.avg_price_sqft) is None:
        risks.append("Limited market data for this area.")
    return risks


@router.get("/market/reports")
def list_reports(db: DB, area: Annotated[str | None, Query(max_length=80)] = None, limit: int = Query(20, le=50)) -> list[dict]:
    q = select(MarketReport).where(MarketReport.status == ReportStatus.published)
    if area:
        q = q.join(Area, MarketReport.area_id == Area.id).where(Area.slug == area)
    rows = db.scalars(q.order_by(MarketReport.published_at.desc()).limit(limit)).all()
    return [_report_out(r, full=False) for r in rows]


@router.get("/market/reports/{report_id}")
def get_report(report_id: uuid.UUID, db: DB, user: CurrentUser) -> dict:
    r = db.get(MarketReport, report_id)
    if r is None or r.status != ReportStatus.published:
        raise HTTPException(404, "Report not found")
    return _report_out(r, full=True)


def _report_out(r: MarketReport, full: bool) -> dict:
    out = {
        "id": str(r.id), "title": r.title, "summary": r.summary,
        "area": r.area.name if r.area else None,
        "period_start": r.period_start, "period_end": r.period_end,
        "geographic_coverage": r.geographic_coverage, "methodology": r.methodology,
        "published_at": r.published_at, "source": market.source_ref(r.source),
    }
    if full:
        out["body"] = r.body
    return out


@router.get("/developers")
def list_developers(db: DB) -> list[dict]:
    rows = db.scalars(select(Developer).order_by(Developer.name)).all()
    return [{"id": str(d.id), "slug": d.slug, "name": d.name, "logo_url": d.logo_url,
             "verification_status": d.verification_status.value} for d in rows]


@router.get("/developers/{slug}")
def developer_detail(slug: str, db: DB) -> dict:
    d = db.scalar(select(Developer).where(Developer.slug == slug))
    if d is None:
        raise HTTPException(404, "Developer not found")
    projects = db.scalars(select(Project).where(Project.developer_id == d.id).order_by(Project.name)).all()
    return {
        "id": str(d.id), "slug": d.slug, "name": d.name, "description": d.description, "website": d.website,
        "logo_url": d.logo_url, "established_year": d.established_year,
        "verification_status": d.verification_status.value,
        "projects": [{"id": str(p.id), "name": p.name, "status": p.status.value, "area": p.area.name,
                      "expected_completion": p.expected_completion, "actual_completion": p.actual_completion,
                      "verified": p.verification_status == VerificationStatus.verified} for p in projects],
        "note": "Projects listed are those recorded on the platform and may not be a complete track record.",
    }
