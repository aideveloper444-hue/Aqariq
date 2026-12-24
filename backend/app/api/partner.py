"""Broker & developer portal. Partners only ever see their own inventory and leads."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, or_, select

from app.core.audit import audit
from app.core.deps import DB, client_ip, require
from app.core.permissions import Perm
from app.core.security import utcnow
from app.models import (
    DataSource,
    Lead,
    LeadStatus,
    Project,
    ProjectStatus,
    Property,
    Role,
    SourceKind,
    User,
    VerificationStatus,
    WatchlistItem,
    WatchType,
)
from app.schemas import LeadUpdateIn, PropertyIn
from app.services import notifications

router = APIRouter(prefix="/partner", tags=["partner"])

PartnerUser = Annotated[User, Depends(require(Perm.partner_inventory))]
DeveloperUser = Annotated[User, Depends(require(Perm.developer_projects))]


def _org_filter(user: User, model):
    if user.role == Role.broker and user.broker_id:
        return model.broker_id == user.broker_id
    if user.role == Role.developer and user.developer_id:
        return model.developer_id == user.developer_id
    raise HTTPException(403, "Partner account is not linked to a verified organisation")


def _partner_source(db) -> DataSource:
    src = db.scalar(select(DataSource).where(DataSource.name == "Partner submissions"))
    if src is None:
        src = DataSource(name="Partner submissions", kind=SourceKind.partner,
                         licence_notes="Listings submitted by licensed partners; subject to verification.")
        db.add(src)
        db.flush()
    return src


@router.get("/profile")
def profile(user: PartnerUser, db: DB) -> dict:
    org = user.broker_id and {"type": "broker", "id": str(user.broker_id)} or \
        user.developer_id and {"type": "developer", "id": str(user.developer_id)}
    return {"user": {"id": str(user.id), "name": user.full_name, "email": user.email, "role": user.role.value},
            "organisation": org or None}


@router.get("/inventory")
def inventory(user: PartnerUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Property).where(_org_filter(user, Property)).order_by(Property.updated_at.desc()).limit(500)).all()
    return [{"id": str(p.id), "title": p.title, "asking_price": p.asking_price, "verification_status": p.verification_status.value,
             "is_active": p.is_active, "updated_at": p.updated_at} for p in rows]


@router.post("/inventory", status_code=201)
def submit_property(body: PropertyIn, request: Request, user: PartnerUser, db: DB) -> dict:
    _org_filter(user, Property)  # validates linkage
    p = Property(**body.model_dump(), source_id=_partner_source(db).id,
                 verification_status=VerificationStatus.pending, annual_rent_is_verified=False)
    if user.role == Role.broker:
        p.broker_id = user.broker_id
    else:
        p.developer_id = user.developer_id
    db.add(p)
    audit(db, user.id, "partner.property.submit", "property", p.id, ip=client_ip(request))
    db.commit()
    return {"id": str(p.id), "verification_status": p.verification_status.value}


@router.put("/inventory/{pid}")
def update_property(pid: uuid.UUID, body: PropertyIn, request: Request, user: PartnerUser, db: DB) -> dict:
    p = db.scalar(select(Property).where(Property.id == pid, _org_filter(user, Property)))
    if p is None:
        raise HTTPException(404, "Property not found")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    p.verification_status = VerificationStatus.pending  # any partner edit requires re-verification
    p.annual_rent_is_verified = False
    audit(db, user.id, "partner.property.update", "property", p.id, ip=client_ip(request))
    db.commit()
    return {"id": str(p.id), "verification_status": p.verification_status.value}


@router.post("/inventory/{pid}/deactivate")
def deactivate(pid: uuid.UUID, user: PartnerUser, db: DB) -> dict:
    p = db.scalar(select(Property).where(Property.id == pid, _org_filter(user, Property)))
    if p is None:
        raise HTTPException(404, "Property not found")
    p.is_active = False
    db.commit()
    return {"id": str(p.id), "is_active": False}


@router.get("/leads")
def leads(user: Annotated[User, Depends(require(Perm.partner_leads))], db: DB,
          status: LeadStatus | None = None) -> list[dict]:
    q = select(Lead).where(_org_filter(user, Lead))
    if status:
        q = q.where(Lead.status == status)
    rows = db.scalars(q.order_by(Lead.created_at.desc()).limit(500)).all()
    out = []
    for lead in rows:
        u = db.get(User, lead.user_id)
        prop = db.get(Property, lead.property_id) if lead.property_id else None
        out.append({
            "id": str(lead.id), "status": lead.status.value, "created_at": lead.created_at,
            "first_response_at": lead.first_response_at, "contact_preference": lead.contact_preference,
            "message": lead.message, "partner_notes": lead.partner_notes,
            "property": {"id": str(prop.id), "title": prop.title} if prop else None,
            # contact details exist here only because the user consented to share them with this partner
            "contact": {"name": u.full_name, "email": u.email,
                        "phone": f"{u.phone_country_code or ''}{u.phone or ''}" or None} if u and u.is_active else None,
        })
    return out


@router.patch("/leads/{lid}")
def update_lead(lid: uuid.UUID, body: LeadUpdateIn, request: Request,
                user: Annotated[User, Depends(require(Perm.partner_leads))], db: DB) -> dict:
    lead = db.scalar(select(Lead).where(Lead.id == lid, _org_filter(user, Lead)))
    if lead is None:
        raise HTTPException(404, "Lead not found")
    lead.status = body.status
    if body.partner_notes is not None:
        lead.partner_notes = body.partner_notes
    if lead.first_response_at is None and body.status != LeadStatus.new:
        lead.first_response_at = utcnow()
    audit(db, user.id, "partner.lead.update", "lead", lead.id, {"status": body.status.value}, ip=client_ip(request))
    db.commit()
    return {"id": str(lead.id), "status": lead.status.value}


@router.get("/analytics")
def analytics(user: PartnerUser, db: DB) -> dict:
    flt = _org_filter(user, Lead)
    by_status = dict(db.execute(select(Lead.status, func.count()).where(flt).group_by(Lead.status)).all())
    responded = db.scalars(select(Lead).where(flt, Lead.first_response_at.is_not(None))).all()
    hours = [(lead.first_response_at - lead.created_at).total_seconds() / 3600 for lead in responded]
    inv = db.execute(select(Property.verification_status, func.count()).where(_org_filter(user, Property))
                     .group_by(Property.verification_status)).all()
    saves = db.scalar(select(func.count()).select_from(WatchlistItem).join(Property, WatchlistItem.item_id == Property.id)
                      .where(WatchlistItem.item_type == WatchType.property, _org_filter(user, Property))) or 0
    return {
        "leads_by_status": {k.value: v for k, v in by_status.items()},
        "total_leads": sum(by_status.values()),
        "avg_first_response_hours": round(sum(hours) / len(hours), 1) if hours else None,
        "inventory_by_verification": {k.value: v for k, v in inv},
        "property_saves": saves,
    }


# ---------------------------------------------------------------- developer-only
class ProjectIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{2,120}$")]
    area_id: uuid.UUID
    status: ProjectStatus
    launch_date: date | None = None
    expected_completion: date | None = None
    description: Annotated[str, StringConstraints(max_length=10000)] | None = None
    latitude: float | None = None
    longitude: float | None = None


class AnnouncementIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    project_id: uuid.UUID | None = None


@router.get("/projects")
def my_projects(user: DeveloperUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Project).where(Project.developer_id == user.developer_id)).all()
    return [{"id": str(p.id), "name": p.name, "status": p.status.value, "verification_status": p.verification_status.value,
             "expected_completion": p.expected_completion} for p in rows]


@router.post("/projects", status_code=201)
def submit_project(body: ProjectIn, request: Request, user: DeveloperUser, db: DB) -> dict:
    if not user.developer_id:
        raise HTTPException(403, "Account not linked to a developer")
    if db.scalar(select(Project).where(Project.slug == body.slug)):
        raise HTTPException(409, "Slug already in use")
    p = Project(**body.model_dump(), developer_id=user.developer_id, verification_status=VerificationStatus.pending)
    db.add(p)
    audit(db, user.id, "developer.project.submit", "project", p.id, ip=client_ip(request))
    db.commit()
    return {"id": str(p.id), "verification_status": "pending"}


@router.post("/announcements", status_code=202)
def announce(body: AnnouncementIn, request: Request, user: DeveloperUser, db: DB) -> dict:
    """Sends to users watching this developer/project. Only verified developers may announce."""
    from app.models import Developer

    dev = db.get(Developer, user.developer_id) if user.developer_id else None
    if dev is None or dev.verification_status != VerificationStatus.verified:
        raise HTTPException(403, "Only verified developers can send announcements")
    if body.project_id:
        pr = db.get(Project, body.project_id)
        if pr is None or pr.developer_id != dev.id:
            raise HTTPException(404, "Project not found")
    targets = [(WatchType.developer, dev.id)] + ([(WatchType.project, body.project_id)] if body.project_id else [])
    watchers = set(db.scalars(select(WatchlistItem.user_id).where(
        or_(*[(WatchlistItem.item_type == t) & (WatchlistItem.item_id == i) for t, i in targets]))).all())
    key = f"announce:{dev.id}:{body.title[:80]}"
    sent = sum(notifications.notify(db, uid, "developer_announcement", f"{dev.name}: {body.title}", body.body, key,
                                    {"developer_id": str(dev.id)}) for uid in watchers)
    audit(db, user.id, "developer.announce", "developer", dev.id, {"recipients": sent}, ip=client_ip(request))
    db.commit()
    return {"recipients": sent}
