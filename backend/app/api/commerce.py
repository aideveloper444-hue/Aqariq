"""Leads (with explicit consent), subscriptions/payments, and support tickets."""

import secrets
import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DB, CurrentUser, client_ip
from app.core.ratelimit import limiter
from app.core.security import utcnow
from app.models import (
    Broker,
    ConsentRecord,
    Lead,
    Payment,
    PaymentStatus,
    Plan,
    Project,
    Property,
    Subscription,
    SubscriptionStatus,
    SupportTicket,
    VerificationStatus,
)
from app.schemas import CheckoutIn, LeadIn, TicketIn
from app.services import entitlements

router = APIRouter(tags=["commerce"])


# ---------------------------------------------------------------- leads
@router.get("/properties/{property_id}/contact-options")
def contact_options(property_id: uuid.UUID, db: DB) -> dict:
    """Who would receive an enquiry — shown to the user before they consent."""
    p = db.get(Property, property_id)
    if p is None or not p.is_active:
        raise HTTPException(404, "Property not found")
    broker = p.broker if p.broker and p.broker.verification_status == VerificationStatus.verified else None
    return {
        "property": {"id": str(p.id), "title": p.title},
        "recipient": (
            {"type": "broker", "name": broker.company_name, "verified": True,
             "licence_number": broker.licence_number, "licence_authority": broker.licence_authority}
            if broker else
            {"type": "developer", "name": p.developer.name,
             "verified": p.developer.verification_status == VerificationStatus.verified}
            if p.developer else None
        ),
        "shared_fields": ["full name", "email", "phone (if provided)", "your message", "the property of interest"],
    }


@router.post("/leads", status_code=201)
@limiter.limit("10/hour")
def create_lead(request: Request, body: LeadIn, user: CurrentUser, db: DB) -> dict:
    if not body.consent_to_share_contact:
        raise HTTPException(422, "Explicit consent is required to share your contact details")
    if not (body.property_id or body.project_id):
        raise HTTPException(422, "property_id or project_id is required")
    broker_id = developer_id = None
    if body.property_id:
        p = db.get(Property, body.property_id)
        if p is None or not p.is_active:
            raise HTTPException(404, "Property not found")
        if p.broker and p.broker.verification_status == VerificationStatus.verified:
            broker_id = p.broker_id
        elif p.developer_id:
            developer_id = p.developer_id
    if body.project_id:
        pr = db.get(Project, body.project_id)
        if pr is None:
            raise HTTPException(404, "Project not found")
        developer_id = developer_id or pr.developer_id
    if not (broker_id or developer_id):
        raise HTTPException(422, "No licensed partner is available for this listing yet")
    if body.contact_preference in ("phone", "whatsapp") and not user.phone:
        raise HTTPException(422, "Add a phone number to your profile to be contacted by phone")

    consent = ConsentRecord(
        user_id=user.id, consent_type="lead_sharing", granted=True, ip_address=client_ip(request),
        context={"property_id": str(body.property_id) if body.property_id else None,
                 "project_id": str(body.project_id) if body.project_id else None,
                 "broker_id": str(broker_id) if broker_id else None,
                 "developer_id": str(developer_id) if developer_id else None},
    )
    db.add(consent)
    db.flush()
    lead = Lead(user_id=user.id, property_id=body.property_id, project_id=body.project_id, broker_id=broker_id,
                developer_id=developer_id, consent_id=consent.id, contact_preference=body.contact_preference,
                message=body.message)
    db.add(lead)
    audit(db, user.id, "lead.create", "lead", lead.id, ip=client_ip(request))
    db.commit()
    return {"id": str(lead.id), "status": lead.status.value}


@router.get("/leads/mine")
def my_leads(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Lead).where(Lead.user_id == user.id).order_by(Lead.created_at.desc())).all()
    return [{"id": str(lead.id), "property_id": str(lead.property_id) if lead.property_id else None,
             "status": lead.status.value, "created_at": lead.created_at} for lead in rows]


@router.get("/brokers/{broker_id}")
def broker_public(broker_id: uuid.UUID, db: DB) -> dict:
    b = db.get(Broker, broker_id)
    if b is None or b.verification_status != VerificationStatus.verified:
        raise HTTPException(404, "Broker not found")
    return {"id": str(b.id), "company_name": b.company_name, "licence_number": b.licence_number,
            "licence_authority": b.licence_authority, "verified": True}


# ---------------------------------------------------------------- subscriptions
@router.get("/plans")
def list_plans(db: DB) -> list[dict]:
    rows = db.scalars(select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.sort_order)).all()
    return [{"code": p.code, "name": p.name, "price_monthly": p.price_monthly, "currency": p.currency,
             "features": p.features, "limits": p.limits} for p in rows]


@router.get("/subscription")
def my_subscription(user: CurrentUser, db: DB) -> dict:
    sub = entitlements.active_subscription(db, user)
    plan = entitlements.current_plan(db, user)
    payments = db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(50)).all()
    return {
        "plan": {"code": plan.code, "name": plan.name, "price_monthly": plan.price_monthly} if plan else None,
        "status": sub.status.value if sub else "free",
        "current_period_end": sub.current_period_end if sub else None,
        "cancel_at_period_end": sub.cancel_at_period_end if sub else False,
        "payments": [{"id": str(p.id), "amount": p.amount, "currency": p.currency, "status": p.status.value,
                      "receipt_number": p.receipt_number, "description": p.description, "created_at": p.created_at}
                     for p in payments],
    }


@router.post("/subscription/checkout")
@limiter.limit("10/hour")
def checkout(request: Request, body: CheckoutIn, user: CurrentUser, db: DB) -> dict:
    """Start a plan change. The sandbox provider activates immediately (development only).

    Production requires a payment-gateway adapter (e.g. a UAE-licensed PSP) that confirms
    payment via a signed webhook before activating the subscription.
    """
    s = get_settings()
    plan = db.scalar(select(Plan).where(Plan.code == body.plan, Plan.is_active.is_(True)))
    if plan is None:
        raise HTTPException(404, "Plan not found")
    if s.payment_provider != "sandbox":
        raise HTTPException(503, "Payments are not available yet")
    now = utcnow()
    current = entitlements.active_subscription(db, user)
    if current:
        if current.plan_id == plan.id and not current.cancel_at_period_end:
            raise HTTPException(409, "You are already on this plan")
        current.status = SubscriptionStatus.expired
        current.current_period_end = now
    if plan.price_monthly == 0:
        audit(db, user.id, "subscription.downgrade_free", "subscription", current.id if current else None)
        db.commit()
        return {"status": "free"}
    sub = Subscription(user_id=user.id, plan_id=plan.id, status=SubscriptionStatus.active, current_period_start=now,
                       current_period_end=now + timedelta(days=30), provider="sandbox")
    db.add(sub)
    db.flush()
    db.add(Payment(user_id=user.id, subscription_id=sub.id, amount=plan.price_monthly, currency=plan.currency,
                   status=PaymentStatus.succeeded, provider="sandbox", receipt_number=f"AQ-{secrets.token_hex(6).upper()}",
                   description=f"{plan.name} plan — 1 month (sandbox)"))
    audit(db, user.id, "subscription.activate", "subscription", sub.id, {"plan": plan.code}, ip=client_ip(request))
    db.commit()
    return {"status": "active", "plan": plan.code, "current_period_end": sub.current_period_end}


@router.post("/subscription/cancel")
def cancel(user: CurrentUser, db: DB) -> dict:
    sub = entitlements.active_subscription(db, user)
    if sub is None or sub.status != SubscriptionStatus.active:
        raise HTTPException(404, "No active paid subscription")
    sub.cancel_at_period_end = True
    sub.status = SubscriptionStatus.cancelled
    audit(db, user.id, "subscription.cancel", "subscription", sub.id)
    db.commit()
    return {"status": "cancelled", "access_until": sub.current_period_end}


@router.post("/subscription/resume")
def resume(user: CurrentUser, db: DB) -> dict:
    sub = entitlements.active_subscription(db, user)
    if sub is None or not sub.cancel_at_period_end:
        raise HTTPException(404, "No cancelled subscription to resume")
    sub.cancel_at_period_end = False
    sub.status = SubscriptionStatus.active
    db.commit()
    return {"status": "active"}


# ---------------------------------------------------------------- support
@router.post("/support/tickets", status_code=201)
@limiter.limit("10/hour")
def create_ticket(request: Request, body: TicketIn, user: CurrentUser, db: DB) -> dict:
    t = SupportTicket(user_id=user.id, **body.model_dump())
    db.add(t)
    db.commit()
    return {"id": str(t.id), "status": t.status.value}


@router.get("/support/tickets")
def my_tickets(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(select(SupportTicket).where(SupportTicket.user_id == user.id).order_by(SupportTicket.created_at.desc())).all()
    return [{"id": str(t.id), "category": t.category.value, "subject": t.subject, "status": t.status.value,
             "resolution": t.resolution, "created_at": t.created_at} for t in rows]


FAQS = [
    {"q": "Where does Aqariq's data come from?",
     "a": "Each figure shows its source, period and publication date. Listings come from licensed partners; "
          "market indicators come from the data sources listed under each chart."},
    {"q": "Is the AI giving financial advice?",
     "a": "No. The AI analyst provides research based on platform data and the deterministic calculator. "
          "It does not provide regulated financial advice or guarantee returns."},
    {"q": "When is my contact information shared?",
     "a": "Only when you submit an enquiry and explicitly consent. You can see who will receive it before you confirm."},
    {"q": "How are yields calculated?",
     "a": "Gross yield = annual rent ÷ price. Net yield = (rent after vacancy − operating costs) ÷ total "
          "purchase cost. Assumptions are shown next to every figure."},
    {"q": "How do I delete my account?",
     "a": "Settings → Privacy → Request account deletion. Your account is deactivated immediately."},
]


@router.get("/support/faqs")
def faqs() -> list[dict]:
    return FAQS
