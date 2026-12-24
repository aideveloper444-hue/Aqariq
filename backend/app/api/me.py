from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from app.core.audit import audit
from app.core.deps import DB, CurrentUser, client_ip
from app.core.security import utcnow, verify_password
from app.models import ConsentRecord, User, UserPreference
from app.schemas import ConsentIn, PreferencesIO, UserOut, UserUpdateIn
from app.services import auth as auth_svc
from app.services import entitlements

router = APIRouter(prefix="/me", tags=["profile"])


@router.get("", response_model=UserOut)
def get_profile(user: CurrentUser) -> User:
    return user


@router.patch("", response_model=UserOut)
def update_profile(body: UserUpdateIn, user: CurrentUser, db: DB) -> User:
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    db.commit()
    return user


@router.get("/preferences", response_model=PreferencesIO)
def get_preferences(user: CurrentUser, db: DB) -> UserPreference:
    if user.preferences is None:
        user.preferences = UserPreference(objectives=[], locations=[], notification_prefs={})
        db.commit()
    return user.preferences


@router.put("/preferences", response_model=PreferencesIO)
def put_preferences(body: PreferencesIO, user: CurrentUser, db: DB) -> UserPreference:
    if body.budget_min is not None and body.budget_max is not None and body.budget_min > body.budget_max:
        raise HTTPException(422, "budget_min cannot exceed budget_max")
    prefs = user.preferences or UserPreference(user_id=user.id)
    for k, v in body.model_dump().items():
        setattr(prefs, k, v)
    user.preferences = prefs
    db.commit()
    return prefs


@router.get("/entitlements")
def get_entitlements(user: CurrentUser, db: DB) -> dict:
    plan = entitlements.current_plan(db, user)
    sub = entitlements.active_subscription(db, user)
    return {
        "plan": plan.code if plan else "free",
        "limits": entitlements.limits_for(db, user),
        "renews_at": sub.current_period_end if sub and not sub.cancel_at_period_end else None,
        "ends_at": sub.current_period_end if sub and sub.cancel_at_period_end else None,
    }


@router.get("/consents")
def list_consents(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(
        select(ConsentRecord).where(ConsentRecord.user_id == user.id).order_by(ConsentRecord.created_at.desc())
    ).all()
    latest: dict[str, ConsentRecord] = {}
    for r in rows:
        latest.setdefault(r.consent_type, r)
    return [
        {"consent_type": r.consent_type, "granted": r.granted, "updated_at": r.created_at, "policy_version": r.policy_version}
        for r in latest.values()
    ]


@router.post("/consents", status_code=201)
def set_consent(body: ConsentIn, request: Request, user: CurrentUser, db: DB) -> dict:
    db.add(ConsentRecord(user_id=user.id, consent_type=body.consent_type, granted=body.granted, ip_address=client_ip(request)))
    db.commit()
    return {"consent_type": body.consent_type, "granted": body.granted}


class DeleteRequestIn(BaseModel):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


@router.post("/delete-request")
def request_deletion(request: Request, body: DeleteRequestIn, user: CurrentUser, db: DB) -> dict:
    """Account deletion request: deactivates immediately; data purge is handled by the retention job."""
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Password is incorrect")
    user.deletion_requested_at = utcnow()
    user.is_active = False
    auth_svc.revoke_all_for_user(db, user.id)
    audit(db, user.id, "user.deletion_requested", "user", user.id, ip=client_ip(request))
    db.commit()
    return {"detail": "Your account has been deactivated and is scheduled for deletion within 30 days."}


@router.get("/export")
def export_my_data(user: CurrentUser, db: DB) -> dict:
    """Data-subject access: returns the personal data held for the user."""
    from app.models import AISession, Lead, Portfolio, WatchlistItem

    return {
        "profile": UserOut.model_validate(user).model_dump(mode="json"),
        "consents": list_consents(user, db),
        "watchlist": [
            {"type": w.item_type.value, "id": str(w.item_id), "added": w.created_at.isoformat()}
            for w in db.scalars(select(WatchlistItem).where(WatchlistItem.user_id == user.id))
        ],
        "portfolios": [p.name for p in db.scalars(select(Portfolio).where(Portfolio.user_id == user.id))],
        "ai_sessions": [s.title for s in db.scalars(select(AISession).where(AISession.user_id == user.id))],
        "leads": [
            {"id": str(lead.id), "status": lead.status.value, "created": lead.created_at.isoformat()}
            for lead in db.scalars(select(Lead).where(Lead.user_id == user.id))
        ],
    }
