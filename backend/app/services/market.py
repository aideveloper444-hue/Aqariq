"""Read-side helpers for market data. Every figure leaves here with its provenance attached."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Area, AreaMetric, DataSource, MetricKind, Property, RentalEvidence


def source_ref(src: DataSource, published: date | None = None, scope: str | None = None) -> dict:
    return {
        "source_id": str(src.id),
        "name": src.name,
        "kind": src.kind.value,
        "url": src.url,
        "published": published.isoformat() if published else None,
        "scope": scope,
        "is_demo": src.kind.value == "demo",
    }


def latest_metric(
    db: Session, area_id: uuid.UUID, metric: MetricKind, property_type: str = "all"
) -> dict | None:
    row = db.execute(
        select(AreaMetric, DataSource)
        .join(DataSource, AreaMetric.source_id == DataSource.id)
        .where(
            AreaMetric.area_id == area_id,
            AreaMetric.metric == metric,
            AreaMetric.property_type == property_type,
            DataSource.is_active.is_(True),
        )
        .order_by(AreaMetric.period.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    m, src = row
    return {
        "metric": metric.value,
        "value": m.value,
        "period": m.period.isoformat(),
        "source": source_ref(src, m.published_at),
    }


def metric_series(
    db: Session, area_id: uuid.UUID, metric: MetricKind, property_type: str = "all", limit: int = 36
) -> list[dict]:
    rows = db.execute(
        select(AreaMetric, DataSource)
        .join(DataSource, AreaMetric.source_id == DataSource.id)
        .where(
            AreaMetric.area_id == area_id,
            AreaMetric.metric == metric,
            AreaMetric.property_type == property_type,
            DataSource.is_active.is_(True),
        )
        .order_by(AreaMetric.period.desc())
        .limit(limit)
    ).all()
    return [
        {"period": m.period.isoformat(), "value": m.value, "source_id": str(src.id), "source_name": src.name}
        for m, src in reversed(rows)
    ]


def listing_price_per_sqft_median(db: Session, area_id: uuid.UUID, property_type: str | None = None) -> Decimal | None:
    q = select(Property.asking_price, Property.size_sqft).where(
        Property.area_id == area_id, Property.is_active.is_(True), Property.size_sqft > 0
    )
    if property_type:
        q = q.where(Property.property_type == property_type)
    values = sorted(Decimal(p) / Decimal(s) for p, s in db.execute(q).all())
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def rental_estimate(
    db: Session, area_id: uuid.UUID, property_type: str, bedrooms: int
) -> dict | None:
    """Median of rental evidence for comparable units (same area, type and bedrooms)."""
    rows = db.execute(
        select(RentalEvidence.annual_rent, RentalEvidence.observed_on, DataSource)
        .join(DataSource, RentalEvidence.source_id == DataSource.id)
        .where(
            RentalEvidence.area_id == area_id,
            RentalEvidence.property_type == property_type,
            RentalEvidence.bedrooms == bedrooms,
            DataSource.is_active.is_(True),
        )
        .order_by(RentalEvidence.observed_on.desc())
        .limit(50)
    ).all()
    if not rows:
        return None
    rents = sorted(Decimal(r[0]) for r in rows)
    mid = len(rents) // 2
    median = rents[mid] if len(rents) % 2 else (rents[mid - 1] + rents[mid]) / 2
    sources = {r[2].id: r[2] for r in rows}
    return {
        "annual_rent": median.quantize(Decimal("1")),
        "sample_size": len(rents),
        "latest_observation": max(r[1] for r in rows).isoformat(),
        "sources": [source_ref(s) for s in sources.values()],
        "method": "median of comparable rental evidence (same area, property type and bedrooms)",
    }


def area_overview(db: Session, area: Area) -> dict:
    out = {}
    for metric in (
        MetricKind.avg_price_sqft,
        MetricKind.avg_annual_rent,
        MetricKind.gross_yield_pct,
        MetricKind.transactions,
        MetricKind.avg_price,
    ):
        out[metric.value] = latest_metric(db, area.id, metric)
    out["active_listings"] = db.scalar(
        select(func.count()).select_from(Property).where(Property.area_id == area.id, Property.is_active.is_(True))
    )
    return out


def price_change_pct(series: list[dict], months: int = 12) -> dict | None:
    """Change between the latest point and the point `months` earlier (or the earliest available)."""
    if len(series) < 2:
        return None
    latest = series[-1]
    base = series[-1 - months] if len(series) > months else series[0]
    if Decimal(base["value"]) == 0:
        return None
    change = (Decimal(latest["value"]) - Decimal(base["value"])) / Decimal(base["value"]) * 100
    return {
        "change_pct": change.quantize(Decimal("0.01")),
        "from_period": base["period"],
        "to_period": latest["period"],
    }
