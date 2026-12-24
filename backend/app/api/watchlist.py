import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.deps import DB, CurrentUser
from app.core.security import utcnow
from app.models import (
    Alert,
    Area,
    Comparison,
    Developer,
    Notification,
    Project,
    Property,
    WatchlistItem,
    WatchType,
)
from app.schemas import AlertIn, AlertToggleIn, PropertyCard, WatchIn
from app.services import entitlements
from app.services import properties as props

router = APIRouter(tags=["watchlist"])

_MODELS = {WatchType.property: Property, WatchType.project: Project, WatchType.developer: Developer,
           WatchType.area: Area, WatchType.comparison: Comparison}


@router.get("/watchlist")
def list_watchlist(user: CurrentUser, db: DB) -> dict:
    items = db.scalars(select(WatchlistItem).where(WatchlistItem.user_id == user.id).order_by(WatchlistItem.created_at.desc())).all()
    out: dict[str, list] = {t.value: [] for t in WatchType}
    for it in items:
        if it.item_type == WatchType.property:
            p = props.get_active(db, it.item_id)
            if p:
                out["property"].append({**PropertyCard.model_validate(props.card(p)).model_dump(mode="json"), "saved_at": it.created_at})
            continue
        obj = db.get(_MODELS[it.item_type], it.item_id)
        if obj is None:
            continue
        if it.item_type == WatchType.comparison and obj.user_id != user.id:
            continue
        out[it.item_type.value].append({"id": str(obj.id), "name": getattr(obj, "name", ""),
                                        "slug": getattr(obj, "slug", None), "saved_at": it.created_at})
    return out


@router.get("/watchlist/ids")
def watchlist_ids(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.execute(select(WatchlistItem.item_type, WatchlistItem.item_id).where(WatchlistItem.user_id == user.id)).all()
    return [{"item_type": t.value, "item_id": str(i)} for t, i in rows]


@router.post("/watchlist", status_code=201)
def add_watch(body: WatchIn, user: CurrentUser, db: DB) -> dict:
    obj = db.get(_MODELS[body.item_type], body.item_id)
    if obj is None or (body.item_type == WatchType.comparison and obj.user_id != user.id):
        raise HTTPException(404, "Item not found")
    n = db.scalar(select(func.count()).select_from(WatchlistItem).where(WatchlistItem.user_id == user.id)) or 0
    entitlements.check_limit(db, user, "max_watchlist", n)
    db.add(WatchlistItem(user_id=user.id, item_type=body.item_type, item_id=body.item_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # already saved: idempotent
    return {"saved": True}


@router.delete("/watchlist/{item_type}/{item_id}", status_code=204)
def remove_watch(item_type: WatchType, item_id: uuid.UUID, user: CurrentUser, db: DB) -> None:
    it = db.scalar(select(WatchlistItem).where(WatchlistItem.user_id == user.id, WatchlistItem.item_type == item_type,
                                               WatchlistItem.item_id == item_id))
    if it:
        db.delete(it)
        db.commit()


@router.get("/alerts")
def list_alerts(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Alert).where(Alert.user_id == user.id).order_by(Alert.created_at.desc())).all()
    return [{"id": str(a.id), "alert_type": a.alert_type.value, "criteria": a.criteria, "is_active": a.is_active,
             "created_at": a.created_at} for a in rows]


@router.post("/alerts", status_code=201)
def create_alert(body: AlertIn, user: CurrentUser, db: DB) -> dict:
    n = db.scalar(select(func.count()).select_from(Alert).where(Alert.user_id == user.id)) or 0
    if n >= 50:
        raise HTTPException(422, "Alert limit reached")
    a = Alert(user_id=user.id, alert_type=body.alert_type, criteria=body.criteria)
    db.add(a)
    db.commit()
    return {"id": str(a.id)}


@router.patch("/alerts/{aid}")
def toggle_alert(aid: uuid.UUID, body: AlertToggleIn, user: CurrentUser, db: DB) -> dict:
    a = db.get(Alert, aid)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Alert not found")
    a.is_active = body.is_active
    db.commit()
    return {"id": str(a.id), "is_active": a.is_active}


@router.delete("/alerts/{aid}", status_code=204)
def delete_alert(aid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    a = db.get(Alert, aid)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Alert not found")
    db.delete(a)
    db.commit()


@router.get("/notifications")
def list_notifications(user: CurrentUser, db: DB, unread_only: bool = False) -> dict:
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = db.scalars(q.order_by(Notification.created_at.desc()).limit(100)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None))) or 0
    return {"unread": unread, "items": [
        {"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "data": n.data,
         "read": n.read_at is not None, "created_at": n.created_at} for n in rows]}


@router.post("/notifications/read-all", status_code=204)
def read_all(user: CurrentUser, db: DB) -> None:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()


@router.post("/notifications/{nid}/read", status_code=204)
def read_one(nid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    n = db.get(Notification, nid)
    if n is None or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.read_at = n.read_at or utcnow()
    db.commit()
