from fastapi import APIRouter
from sqlalchemy import select

from app.api.areas import market_overview
from app.core.deps import DB, CurrentUser
from app.models import AISession, Area, Comparison, MetricKind, WatchlistItem, WatchType
from app.schemas import PropertyCard
from app.services import market
from app.services import properties as props

router = APIRouter(tags=["home"])


def _insight(db) -> dict | None:
    """Pick the area with the largest recorded 12-month rent change. Only evidence-backed, never a forecast."""
    best = None
    for a in db.scalars(select(Area)).all():
        ch = market.price_change_pct(market.metric_series(db, a.id, MetricKind.avg_annual_rent))
        if ch and (best is None or ch["change_pct"] > best[1]["change_pct"]):
            best = (a, ch)
    if best is None:
        return None
    a, ch = best
    latest = market.latest_metric(db, a.id, MetricKind.avg_annual_rent)
    return {
        "area_slug": a.slug,
        "headline": f"{a.name} recorded the largest change in average rents among covered areas",
        "detail": f"Average annual rent changed {ch['change_pct']}% between {ch['from_period']} and {ch['to_period']}.",
        "evidence": ch,
        "source": latest["source"] if latest else None,
        "kind": "historical",
    }


@router.get("/home")
def home(user: CurrentUser, db: DB) -> dict:
    recent_watch = db.scalars(
        select(WatchlistItem).where(WatchlistItem.user_id == user.id, WatchlistItem.item_type == WatchType.property)
        .order_by(WatchlistItem.created_at.desc()).limit(6)
    ).all()
    saved = []
    for w in recent_watch:
        p = props.get_active(db, w.item_id)
        if p:
            saved.append(PropertyCard.model_validate(props.card(p)).model_dump(mode="json"))
    comparisons = db.scalars(select(Comparison).where(Comparison.user_id == user.id).order_by(Comparison.updated_at.desc()).limit(3)).all()
    sessions = db.scalars(select(AISession).where(AISession.user_id == user.id).order_by(AISession.updated_at.desc()).limit(3)).all()

    from app.api.properties import recommended

    rec = recommended(db, user, 8)
    opportunities = sorted(
        [c for c in rec if c["gross_yield_pct"] is not None], key=lambda c: c["gross_yield_pct"], reverse=True
    )[:4]
    return {
        "greeting_name": user.full_name.split(" ")[0],
        "market_overview": market_overview(db),
        "ai_insight": _insight(db),
        "recommended": [PropertyCard.model_validate(c).model_dump(mode="json") for c in rec],
        "opportunities": [PropertyCard.model_validate(c).model_dump(mode="json") for c in opportunities],
        "continue_research": {
            "saved_properties": saved,
            "comparisons": [{"id": str(c.id), "name": c.name, "count": len(c.property_ids)} for c in comparisons],
            "ai_sessions": [{"id": str(s.id), "title": s.title} for s in sessions],
        },
    }
