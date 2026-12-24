"""Notification fan-out with de-duplication. Only verified events generate alerts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import Alert, AlertType, Notification, Property, User, VerificationStatus


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str, dedupe_key: str, data: dict | None = None) -> bool:
    """Insert a notification unless one with the same dedupe key already exists. Returns True if created."""
    values = dict(
        id=uuid.uuid4(), user_id=user_id, kind=kind, title=title[:160], body=body[:1000],
        data=data or {}, dedupe_key=dedupe_key[:200], created_at=datetime.now(UTC),
    )
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        stmt = pg_insert(Notification).values(**values).on_conflict_do_nothing(constraint="uq_notification_dedupe")
    elif dialect == "sqlite":
        stmt = sqlite_insert(Notification).values(**values).on_conflict_do_nothing()
    else:  # pragma: no cover
        exists = db.scalar(select(Notification.id).where(Notification.user_id == user_id, Notification.dedupe_key == dedupe_key))
        if exists:
            return False
        db.add(Notification(**values))
        return True
    return db.execute(stmt).rowcount > 0


def _user_wants(user: User, kind: str) -> bool:
    prefs = (user.preferences.notification_prefs if user.preferences else None) or {}
    return prefs.get(kind, True)


def on_verified_price_change(db: Session, prop: Property, old_price: Decimal, new_price: Decimal) -> int:
    """Fan out a price-change alert to users who watch the property or have a matching alert."""
    if prop.verification_status != VerificationStatus.verified or old_price == new_price or old_price <= 0:
        return 0
    change_pct = (new_price - old_price) / old_price * 100
    alerts = db.scalars(
        select(Alert).where(Alert.alert_type == AlertType.price_change, Alert.is_active.is_(True))
    ).all()
    sent = 0
    for a in alerts:
        c = a.criteria or {}
        if c.get("property_id") and c["property_id"] != str(prop.id):
            continue
        if c.get("area_slugs") and prop.area.slug not in c["area_slugs"]:
            continue
        if c.get("min_change_pct") and abs(change_pct) < Decimal(str(c["min_change_pct"])):
            continue
        user = db.get(User, a.user_id)
        if user is None or not user.is_active or not _user_wants(user, "price_change"):
            continue
        direction = "decreased" if change_pct < 0 else "increased"
        if notify(
            db, user.id, "price_change", f"Price {direction}: {prop.title}",
            f"Verified asking price {direction} from AED {old_price:,.0f} to AED {new_price:,.0f} "
            f"({change_pct:+.1f}%).",
            dedupe_key=f"price:{prop.id}:{new_price}",
            data={"property_id": str(prop.id)},
        ):
            sent += 1
    return sent


def on_new_verified_listing(db: Session, prop: Property) -> int:
    if prop.verification_status != VerificationStatus.verified:
        return 0
    alerts = db.scalars(select(Alert).where(Alert.alert_type == AlertType.new_match, Alert.is_active.is_(True))).all()
    sent = 0
    for a in alerts:
        c = a.criteria or {}
        if c.get("area_slugs") and prop.area.slug not in c["area_slugs"]:
            continue
        if c.get("property_types") and prop.property_type.value not in c["property_types"]:
            continue
        if c.get("max_price") and prop.asking_price > Decimal(str(c["max_price"])):
            continue
        if c.get("min_price") and prop.asking_price < Decimal(str(c["min_price"])):
            continue
        if c.get("bedrooms") is not None and prop.bedrooms != int(c["bedrooms"]):
            continue
        user = db.get(User, a.user_id)
        if user is None or not user.is_active or not _user_wants(user, "new_match"):
            continue
        if notify(
            db, user.id, "new_match", "New property matches your alert",
            f"{prop.title} in {prop.area.name} — AED {prop.asking_price:,.0f}.",
            dedupe_key=f"newmatch:{a.id}:{prop.id}", data={"property_id": str(prop.id)},
        ):
            sent += 1
    return sent
