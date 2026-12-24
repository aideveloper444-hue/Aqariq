"""Property query & serialisation helpers shared by the REST API and the AI tools."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import Area, CompletionStatus, Developer, Project, Property, PropertyType, SourceKind
from app.services import finance

SORTS = {
    "price_asc": Property.asking_price.asc(),
    "price_desc": Property.asking_price.desc(),
    "newest": Property.listed_at.desc(),
    # Gross yield on listing rent. Properties without rent sort last.
    "yield_desc": (Property.annual_rent / Property.asking_price).desc().nulls_last(),
    "relevance": Property.listed_at.desc(),
}


def base_query() -> Select:
    return (
        select(Property)
        .options(
            joinedload(Property.area),
            joinedload(Property.developer),
            joinedload(Property.project),
            joinedload(Property.source),
        )
        .where(Property.is_active.is_(True))
    )


def apply_filters(
    q: Select,
    *,
    text: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    area_slugs: list[str] | None = None,
    property_types: list[PropertyType] | None = None,
    bedrooms: list[int] | None = None,
    min_bathrooms: int | None = None,
    min_size: Decimal | None = None,
    max_size: Decimal | None = None,
    completion: CompletionStatus | None = None,
    developer_slugs: list[str] | None = None,
    completion_before: str | None = None,
    furnished: bool | None = None,
    verified_only: bool = False,
    bbox: tuple[float, float, float, float] | None = None,
) -> Select:
    if text:
        like = f"%{text.strip()[:100].replace('%', '').replace('_', '')}%"
        q = (
            q.outerjoin(Project, Property.project_id == Project.id)
            .join(Area, Property.area_id == Area.id)
            .outerjoin(Developer, Property.developer_id == Developer.id)
            .where(
                or_(
                    Property.title.ilike(like), Area.name.ilike(like), Project.name.ilike(like),
                    Developer.name.ilike(like),
                )
            )
        )
    if min_price is not None:
        q = q.where(Property.asking_price >= min_price)
    if max_price is not None:
        q = q.where(Property.asking_price <= max_price)
    if area_slugs:
        q = q.where(Property.area_id.in_(select(Area.id).where(Area.slug.in_(area_slugs))))
    if property_types:
        q = q.where(Property.property_type.in_(property_types))
    if bedrooms:
        q = q.where(Property.bedrooms.in_(bedrooms))
    if min_bathrooms is not None:
        q = q.where(Property.bathrooms >= min_bathrooms)
    if min_size is not None:
        q = q.where(Property.size_sqft >= min_size)
    if max_size is not None:
        q = q.where(Property.size_sqft <= max_size)
    if completion is not None:
        q = q.where(Property.completion_status == completion)
    if developer_slugs:
        q = q.where(Property.developer_id.in_(select(Developer.id).where(Developer.slug.in_(developer_slugs))))
    if completion_before:
        q = q.where(Property.completion_date <= completion_before)
    if furnished is not None:
        q = q.where(Property.furnished.is_(furnished))
    if verified_only:
        q = q.where(Property.verification_status == "verified")
    if bbox:
        south, west, north, east = bbox
        q = q.where(
            Property.latitude.between(south, north), Property.longitude.between(west, east)
        )
    return q


def count(db: Session, q: Select) -> int:
    return db.scalar(select(func.count()).select_from(q.order_by(None).subquery())) or 0


def card(p: Property) -> dict:
    rent_basis = "unavailable" if p.annual_rent is None else ("verified" if p.annual_rent_is_verified else "estimate")
    return {
        "id": p.id,
        "title": p.title,
        "project_name": p.project.name if p.project else None,
        "developer": p.developer,
        "area": p.area,
        "property_type": p.property_type,
        "bedrooms": p.bedrooms,
        "bathrooms": p.bathrooms,
        "size_sqft": p.size_sqft,
        "asking_price": p.asking_price,
        "currency": p.currency,
        "price_per_sqft": (Decimal(p.asking_price) / Decimal(p.size_sqft)).quantize(Decimal("0.01")),
        "completion_status": p.completion_status,
        "image": (p.images or [None])[0],
        "latitude": p.latitude,
        "longitude": p.longitude,
        "annual_rent": p.annual_rent,
        "annual_rent_basis": rent_basis,
        "gross_yield_pct": finance.gross_yield_pct(p.asking_price, p.annual_rent),
        "verification_status": p.verification_status,
        "is_demo_data": p.source.kind == SourceKind.demo,
        "listed_at": p.listed_at,
    }


def ai_summary(p: Property) -> dict:
    """Compact, JSON-safe representation for the AI tool layer."""
    c = card(p)
    return {
        "id": str(p.id),
        "title": p.title,
        "project": c["project_name"],
        "developer": p.developer.name if p.developer else None,
        "developer_verified": bool(p.developer and p.developer.verification_status.value == "verified"),
        "area": p.area.name,
        "area_slug": p.area.slug,
        "type": p.property_type.value,
        "bedrooms": p.bedrooms,
        "bathrooms": p.bathrooms,
        "size_sqft": str(p.size_sqft),
        "asking_price_aed": str(p.asking_price),
        "price_per_sqft_aed": str(c["price_per_sqft"]),
        "completion_status": p.completion_status.value,
        "completion_date": p.completion_date.isoformat() if p.completion_date else None,
        "annual_rent_aed": str(p.annual_rent) if p.annual_rent is not None else None,
        "annual_rent_basis": c["annual_rent_basis"],
        "gross_yield_pct": str(c["gross_yield_pct"]) if c["gross_yield_pct"] is not None else None,
        "service_charge_per_sqft": str(p.service_charge_per_sqft) if p.service_charge_per_sqft else None,
        "listing_verification": p.verification_status.value,
        "listed_at": p.listed_at.date().isoformat(),
        "source": {"name": p.source.name, "kind": p.source.kind.value},
    }


def get_active(db: Session, property_id: uuid.UUID) -> Property | None:
    return db.scalar(base_query().where(Property.id == property_id))
