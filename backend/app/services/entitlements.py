"""Backend-enforced subscription entitlements."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Plan, Subscription, SubscriptionStatus, UsageCounter, User

DEFAULT_FREE_LIMITS = {
    "ai_questions_per_day": 5,
    "max_compare": 2,
    "max_portfolios": 1,
    "max_holdings": 3,
    "max_watchlist": 20,
    "advanced_analysis": False,
    "advanced_calculator": False,
    "reports": False,
    "market_intelligence_advanced": False,
}


def active_subscription(db: Session, user: User) -> Subscription | None:
    now = datetime.now(UTC)
    return db.scalar(
        select(Subscription)
        .where(
            Subscription.user_id == user.id,
            Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.cancelled]),
            Subscription.current_period_end > now,
        )
        .order_by(Subscription.current_period_end.desc())
        .limit(1)
    )


def current_plan(db: Session, user: User) -> Plan | None:
    sub = active_subscription(db, user)
    if sub:
        return sub.plan
    return db.scalar(select(Plan).where(Plan.code == "free"))


def limits_for(db: Session, user: User) -> dict:
    plan = current_plan(db, user)
    limits = dict(DEFAULT_FREE_LIMITS)
    if plan:
        limits.update(plan.limits or {})
    return limits


def require_feature(db: Session, user: User, feature: str) -> None:
    if not limits_for(db, user).get(feature):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "upgrade_required", "feature": feature, "message": "Upgrade your plan to use this feature."},
        )


def check_limit(db: Session, user: User, limit_key: str, current_count: int) -> None:
    limit = limits_for(db, user).get(limit_key)
    if limit is not None and current_count >= int(limit):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "limit_reached", "limit": limit_key, "max": limit,
                    "message": "You have reached your plan limit."},
        )


def consume_daily(db: Session, user: User, metric: str, limit_key: str) -> int:
    """Increment today's usage counter; raise 402 if the plan's daily limit is reached. Returns remaining."""
    today = datetime.now(UTC).date()
    counter = db.scalar(
        select(UsageCounter)
        .where(UsageCounter.user_id == user.id, UsageCounter.metric == metric, UsageCounter.day == today)
        .with_for_update()
    )
    if counter is None:
        counter = UsageCounter(user_id=user.id, metric=metric, day=today, count=0)
        db.add(counter)
    limit = int(limits_for(db, user).get(limit_key, 0))
    if counter.count >= limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "daily_limit_reached", "limit": limit_key, "max": limit,
                    "message": "Daily limit reached. Upgrade your plan or try again tomorrow."},
        )
    counter.count += 1
    db.flush()
    return limit - counter.count


def refund_daily(db: Session, user: User, metric: str) -> None:
    """Give back one unit of today's usage, e.g. when the request failed before delivering anything."""
    today = datetime.now(UTC).date()
    counter = db.scalar(
        select(UsageCounter)
        .where(UsageCounter.user_id == user.id, UsageCounter.metric == metric, UsageCounter.day == today)
        .with_for_update()
    )
    if counter is not None and counter.count > 0:
        counter.count -= 1
