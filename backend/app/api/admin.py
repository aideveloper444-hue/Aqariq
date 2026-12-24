"""Web admin API. Every route is gated by an explicit permission and every write is audited."""

import csv
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select

from app.core.audit import audit
from app.core.deps import DB, client_ip, require
from app.core.permissions import ADMIN_ROLES, ROLE_PERMISSIONS, Perm
from app.core.security import utcnow
from app.models import (
    AIMessage,
    AISession,
    Area,
    AreaMetric,
    AuditLog,
    Broker,
    DataSource,
    Developer,
    Lead,
    MarketReport,
    MetricKind,
    Payment,
    Plan,
    PriceHistory,
    Project,
    ProjectStatus,
    Property,
    ReportStatus,
    Role,
    Setting,
    SourceKind,
    Subscription,
    SubscriptionStatus,
    SupportTicket,
    TicketStatus,
    User,
    VerificationStatus,
)
from app.schemas import PropertyIn, TicketUpdateIn
from app.services import notifications
from app.services.ai.assistant import ai_config

router = APIRouter(prefix="/admin", tags=["admin"])


def P(perm: Perm):  # noqa: N802 - reads as a type annotation
    return Annotated[User, Depends(require(perm))]


def _get(db, model, oid):
    obj = db.get(model, oid)
    if obj is None:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


# ---------------------------------------------------------------- overview
@router.get("/overview")
def overview(user: P(Perm.dashboard_read), db: DB) -> dict:
    since = utcnow() - timedelta(days=30)
    count = lambda q: db.scalar(q) or 0  # noqa: E731
    return {
        "users_total": count(select(func.count()).select_from(User).where(User.role == Role.user)),
        "users_new_30d": count(select(func.count()).select_from(User).where(User.created_at >= since)),
        "properties_active": count(select(func.count()).select_from(Property).where(Property.is_active.is_(True))),
        "properties_pending": count(select(func.count()).select_from(Property).where(
            Property.verification_status == VerificationStatus.pending)),
        "leads_30d": count(select(func.count()).select_from(Lead).where(Lead.created_at >= since)),
        "active_subscriptions": count(select(func.count()).select_from(Subscription).where(
            Subscription.status == SubscriptionStatus.active, Subscription.current_period_end > utcnow())),
        "ai_messages_30d": count(select(func.count()).select_from(AIMessage).where(
            AIMessage.role == "assistant", AIMessage.created_at >= since)),
        "open_tickets": count(select(func.count()).select_from(SupportTicket).where(
            SupportTicket.status.in_([TicketStatus.open, TicketStatus.in_progress]))),
        "my_permissions": sorted(p.value for p in ROLE_PERMISSIONS[user.role]),
    }


# ---------------------------------------------------------------- users
class UserAdminUpdate(BaseModel):
    is_active: bool | None = None
    role: Role | None = None
    broker_id: uuid.UUID | None = None
    developer_id: uuid.UUID | None = None


@router.get("/users")
def list_users(user: P(Perm.users_read), db: DB, q: Annotated[str | None, Query(max_length=100)] = None,
               role: Role | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, le=200)) -> dict:
    query = select(User)
    if q:
        like = f"%{q.replace('%', '')}%"
        query = query.where(User.email.ilike(like) | User.full_name.ilike(like))
    if role:
        query = query.where(User.role == role)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "items": [
        {"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": u.role.value, "is_active": u.is_active,
         "email_verified": u.email_verified, "created_at": u.created_at, "last_login_at": u.last_login_at,
         "deletion_requested_at": u.deletion_requested_at} for u in rows]}


@router.patch("/users/{uid}")
def update_user(uid: uuid.UUID, body: UserAdminUpdate, request: Request, admin: P(Perm.users_write), db: DB) -> dict:
    target = _get(db, User, uid)
    changes = body.model_dump(exclude_unset=True)
    privileged = {"role", "broker_id", "developer_id"} & changes.keys()
    if privileged:
        # Linking an account to a partner organisation grants access to that organisation's lead PII,
        # so it needs the same privilege as assigning roles.
        if Perm.roles_assign not in ROLE_PERMISSIONS[admin.role]:
            raise HTTPException(403, "Only a super admin can change roles or partner linkage")
        if target.id == admin.id:
            raise HTTPException(422, "You cannot change your own role")
    if target.role == Role.super_admin and admin.role != Role.super_admin:
        raise HTTPException(403, "Cannot modify a super admin")
    if changes.get("is_active") is False and target.id == admin.id:
        raise HTTPException(422, "You cannot deactivate yourself")
    for k, v in changes.items():
        setattr(target, k, v)
    if changes.get("is_active") is False or privileged:
        from app.services.auth import revoke_all_for_user

        revoke_all_for_user(db, target.id)
    audit(db, admin.id, "admin.user.update", "user", target.id,
          {k: str(v) for k, v in changes.items()}, ip=client_ip(request))
    db.commit()
    return {"id": str(target.id), "role": target.role.value, "is_active": target.is_active}


@router.get("/roles")
def roles(user: P(Perm.dashboard_read)) -> dict:
    return {r.value: sorted(p.value for p in ROLE_PERMISSIONS[r]) for r in Role}


# ---------------------------------------------------------------- properties & verification
@router.get("/properties")
def admin_properties(user: P(Perm.properties_read), db: DB, status: VerificationStatus | None = None,
                     q: Annotated[str | None, Query(max_length=100)] = None,
                     page: int = Query(1, ge=1), page_size: int = Query(50, le=200)) -> dict:
    query = select(Property)
    if status:
        query = query.where(Property.verification_status == status)
    if q:
        query = query.where(Property.title.ilike(f"%{q.replace('%', '')}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Property.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "items": [
        {"id": str(p.id), "title": p.title, "area": p.area.name, "asking_price": p.asking_price,
         "property_type": p.property_type.value, "verification_status": p.verification_status.value,
         "is_active": p.is_active, "source": p.source.name, "source_kind": p.source.kind.value,
         "broker": p.broker.company_name if p.broker else None,
         "developer": p.developer.name if p.developer else None, "updated_at": p.updated_at} for p in rows]}


class AdminPropertyIn(PropertyIn):
    source_id: uuid.UUID
    broker_id: uuid.UUID | None = None
    annual_rent_is_verified: bool = False


@router.post("/properties", status_code=201)
def create_property(body: AdminPropertyIn, request: Request, admin: P(Perm.properties_write), db: DB) -> dict:
    _get(db, Area, body.area_id)
    _get(db, DataSource, body.source_id)
    p = Property(**body.model_dump(), verification_status=VerificationStatus.pending)
    db.add(p)
    audit(db, admin.id, "admin.property.create", "property", p.id, ip=client_ip(request))
    db.commit()
    return {"id": str(p.id)}


@router.put("/properties/{pid}")
def update_property(pid: uuid.UUID, body: AdminPropertyIn, request: Request, admin: P(Perm.properties_write), db: DB) -> dict:
    p = _get(db, Property, pid)
    old_price = Decimal(p.asking_price)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    if old_price != Decimal(p.asking_price):
        db.add(PriceHistory(property_id=p.id, price=p.asking_price, source_id=p.source_id))
        notifications.on_verified_price_change(db, p, old_price, Decimal(p.asking_price))
    audit(db, admin.id, "admin.property.update", "property", p.id, ip=client_ip(request))
    db.commit()
    return {"id": str(p.id)}


class VerifyIn(BaseModel):
    status: VerificationStatus
    note: Annotated[str, StringConstraints(max_length=1000)] | None = None
    rent_verified: bool | None = None


@router.post("/properties/{pid}/verify")
def verify_property(pid: uuid.UUID, body: VerifyIn, request: Request, admin: P(Perm.properties_verify), db: DB) -> dict:
    p = _get(db, Property, pid)
    was_verified = p.verification_status == VerificationStatus.verified
    p.verification_status = body.status
    p.verified_at = utcnow() if body.status == VerificationStatus.verified else None
    if body.rent_verified is not None:
        p.annual_rent_is_verified = body.rent_verified
    if body.status == VerificationStatus.rejected:
        p.is_active = False
    sent = 0
    if body.status == VerificationStatus.verified and not was_verified and p.is_active:
        sent = notifications.on_new_verified_listing(db, p)
    audit(db, admin.id, "admin.property.verify", "property", p.id,
          {"status": body.status.value, "note": body.note}, ip=client_ip(request))
    db.commit()
    return {"id": str(p.id), "verification_status": p.verification_status.value, "alerts_sent": sent}


# ---------------------------------------------------------------- developers / brokers / projects / areas
class DeveloperIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{2,80}$")]
    description: Annotated[str, StringConstraints(max_length=5000)] | None = None
    website: Annotated[str, StringConstraints(pattern=r"^https://", max_length=300)] | None = None
    logo_url: Annotated[str, StringConstraints(pattern=r"^https://", max_length=500)] | None = None
    established_year: int | None = Field(default=None, ge=1900, le=2100)
    licence_number: Annotated[str, StringConstraints(max_length=60)] | None = None
    verification_status: VerificationStatus = VerificationStatus.pending


class BrokerIn(BaseModel):
    company_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    licence_number: Annotated[str, StringConstraints(max_length=60)] | None = None
    licence_authority: Annotated[str, StringConstraints(max_length=80)] | None = None
    licence_expiry: date | None = None
    contact_email: Annotated[str, StringConstraints(max_length=254)] | None = None
    contact_phone: Annotated[str, StringConstraints(max_length=30)] | None = None
    verification_status: VerificationStatus = VerificationStatus.pending


class ProjectAdminIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{2,120}$")]
    developer_id: uuid.UUID
    area_id: uuid.UUID
    status: ProjectStatus
    launch_date: date | None = None
    expected_completion: date | None = None
    actual_completion: date | None = None
    description: Annotated[str, StringConstraints(max_length=10000)] | None = None
    latitude: float | None = None
    longitude: float | None = None
    verification_status: VerificationStatus = VerificationStatus.pending
    source_id: uuid.UUID | None = None


class AreaIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{2,80}$")]
    description: Annotated[str, StringConstraints(max_length=5000)] | None = None
    latitude: float | None = None
    longitude: float | None = None
    image_url: Annotated[str, StringConstraints(pattern=r"^https://", max_length=500)] | None = None
    amenities: list[Annotated[str, StringConstraints(max_length=120)]] = Field(default_factory=list, max_length=50)
    transport: list[Annotated[str, StringConstraints(max_length=120)]] = Field(default_factory=list, max_length=50)
    business_districts: list[Annotated[str, StringConstraints(max_length=120)]] = Field(default_factory=list, max_length=50)
    infrastructure: list[Annotated[str, StringConstraints(max_length=300)]] = Field(default_factory=list, max_length=50)


def _crud(name: str, model, schema, list_perm: Perm, write_perm: Perm, out):
    @router.get(f"/{name}", name=f"list_{name}")
    def _list(user: P(list_perm), db: DB) -> list[dict]:
        return [out(o) for o in db.scalars(select(model).limit(1000)).all()]

    @router.post(f"/{name}", status_code=201, name=f"create_{name}")
    def _create(body: schema, request: Request, admin: P(write_perm), db: DB) -> dict:
        data = body.model_dump()
        if "slug" in data and db.scalar(select(model).where(model.slug == data["slug"])):
            raise HTTPException(409, "Slug already in use")
        obj = model(**data)
        db.add(obj)
        audit(db, admin.id, f"admin.{name}.create", name, obj.id, ip=client_ip(request))
        db.commit()
        return out(obj)

    @router.put(f"/{name}/{{oid}}", name=f"update_{name}")
    def _update(oid: uuid.UUID, body: schema, request: Request, admin: P(write_perm), db: DB) -> dict:
        obj = _get(db, model, oid)
        data = body.model_dump()
        if "verification_status" in data and data["verification_status"] != obj.verification_status \
                and not Perm.partners_verify in ROLE_PERMISSIONS[admin.role] \
                and not Perm.properties_verify in ROLE_PERMISSIONS[admin.role]:  # noqa: E713
            raise HTTPException(403, "You cannot change verification status")
        for k, v in data.items():
            setattr(obj, k, v)
        if model is Broker and data.get("verification_status") == VerificationStatus.verified:
            obj.verified_at = utcnow()
        audit(db, admin.id, f"admin.{name}.update", name, obj.id, ip=client_ip(request))
        db.commit()
        return out(obj)


def _dev_out(d: Developer) -> dict:
    return {"id": str(d.id), "name": d.name, "slug": d.slug, "description": d.description, "website": d.website,
            "logo_url": d.logo_url, "established_year": d.established_year, "licence_number": d.licence_number,
            "verification_status": d.verification_status.value}


def _broker_out(b: Broker) -> dict:
    return {"id": str(b.id), "company_name": b.company_name, "licence_number": b.licence_number,
            "licence_authority": b.licence_authority, "licence_expiry": b.licence_expiry,
            "contact_email": b.contact_email, "contact_phone": b.contact_phone,
            "verification_status": b.verification_status.value}


def _project_out(p: Project) -> dict:
    return {"id": str(p.id), "name": p.name, "slug": p.slug, "developer_id": str(p.developer_id),
            "area_id": str(p.area_id), "status": p.status.value, "launch_date": p.launch_date,
            "expected_completion": p.expected_completion, "actual_completion": p.actual_completion,
            "description": p.description, "latitude": p.latitude, "longitude": p.longitude,
            "verification_status": p.verification_status.value,
            "source_id": str(p.source_id) if p.source_id else None}


def _area_out(a: Area) -> dict:
    return {"id": str(a.id), "name": a.name, "slug": a.slug, "description": a.description, "latitude": a.latitude,
            "longitude": a.longitude, "image_url": a.image_url, "amenities": a.amenities, "transport": a.transport,
            "business_districts": a.business_districts, "infrastructure": a.infrastructure}


_crud("developers", Developer, DeveloperIn, Perm.dashboard_read, Perm.developers_write, _dev_out)
_crud("brokers", Broker, BrokerIn, Perm.dashboard_read, Perm.brokers_write, _broker_out)
_crud("projects", Project, ProjectAdminIn, Perm.dashboard_read, Perm.projects_write, _project_out)
_crud("areas", Area, AreaIn, Perm.dashboard_read, Perm.data_sources_write, _area_out)


# ---------------------------------------------------------------- data sources & import
class DataSourceIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    kind: SourceKind
    url: Annotated[str, StringConstraints(pattern=r"^https?://", max_length=500)] | None = None
    licence_notes: Annotated[str, StringConstraints(max_length=5000)] | None = None
    methodology: Annotated[str, StringConstraints(max_length=5000)] | None = None
    is_active: bool = True


@router.get("/data-sources")
def list_sources(user: P(Perm.dashboard_read), db: DB) -> list[dict]:
    return [{"id": str(s.id), "name": s.name, "kind": s.kind.value, "url": s.url, "licence_notes": s.licence_notes,
             "methodology": s.methodology, "is_active": s.is_active} for s in db.scalars(select(DataSource)).all()]


@router.post("/data-sources", status_code=201)
def create_source(body: DataSourceIn, request: Request, admin: P(Perm.data_sources_write), db: DB) -> dict:
    if db.scalar(select(DataSource).where(DataSource.name == body.name)):
        raise HTTPException(409, "A source with this name exists")
    s = DataSource(**body.model_dump())
    db.add(s)
    audit(db, admin.id, "admin.data_source.create", "data_source", s.id, ip=client_ip(request))
    db.commit()
    return {"id": str(s.id)}


@router.put("/data-sources/{sid}")
def update_source(sid: uuid.UUID, body: DataSourceIn, request: Request, admin: P(Perm.data_sources_write), db: DB) -> dict:
    s = _get(db, DataSource, sid)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    audit(db, admin.id, "admin.data_source.update", "data_source", s.id, ip=client_ip(request))
    db.commit()
    return {"id": str(s.id)}


MAX_IMPORT_BYTES = 2_000_000


@router.post("/import/area-metrics")
async def import_area_metrics(request: Request, admin: P(Perm.data_import), db: DB,
                              source_id: uuid.UUID = Query(...), dry_run: bool = Query(True),
                              file: UploadFile = File(...)) -> dict:
    """CSV columns: area_slug,metric,period(YYYY-MM-01),value[,property_type][,published_at].

    Validates every row; nothing is written unless all rows are valid and dry_run is false.
    """
    src = _get(db, DataSource, source_id)
    raw = await file.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(413, "File too large (max 2 MB)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "File must be UTF-8 CSV") from None
    reader = csv.DictReader(io.StringIO(text))
    required = {"area_slug", "metric", "period", "value"}
    if not reader.fieldnames or not required <= set(reader.fieldnames):
        raise HTTPException(422, f"CSV must include columns: {sorted(required)}")
    areas = {a.slug: a.id for a in db.scalars(select(Area)).all()}
    errors, rows = [], []
    for i, r in enumerate(reader, start=2):
        if i > 20001:
            errors.append({"row": i, "error": "too many rows (max 20,000)"})
            break
        try:
            area_id = areas[r["area_slug"].strip()]
        except KeyError:
            errors.append({"row": i, "error": f"unknown area {r['area_slug']!r}"})
            continue
        try:
            metric = MetricKind(r["metric"].strip())
            period = date.fromisoformat(r["period"].strip())
            value = Decimal(r["value"].strip())
            published = date.fromisoformat(r["published_at"].strip()) if r.get("published_at") else None
        except (ValueError, InvalidOperation) as e:
            errors.append({"row": i, "error": str(e)[:200]})
            continue
        if period.day != 1:
            errors.append({"row": i, "error": "period must be the first day of a month"})
            continue
        if value < 0 or (metric == MetricKind.gross_yield_pct and value > 30):
            errors.append({"row": i, "error": "value out of plausible range"})
            continue
        rows.append(dict(area_id=area_id, metric=metric, period=period, value=value,
                         property_type=(r.get("property_type") or "all").strip()[:20], published_at=published))
    result = {"valid_rows": len(rows), "errors": errors[:200], "error_count": len(errors), "written": 0}
    if errors or dry_run:
        return result
    for row in rows:
        existing = db.scalar(select(AreaMetric).where(
            AreaMetric.area_id == row["area_id"], AreaMetric.metric == row["metric"],
            AreaMetric.period == row["period"], AreaMetric.property_type == row["property_type"],
            AreaMetric.source_id == src.id))
        if existing:
            existing.value, existing.published_at = row["value"], row["published_at"]
        else:
            db.add(AreaMetric(source_id=src.id, **row))
    audit(db, admin.id, "admin.import.area_metrics", "data_source", src.id, {"rows": len(rows)}, ip=client_ip(request))
    db.commit()
    result["written"] = len(rows)
    return result


# ---------------------------------------------------------------- AI configuration & analytics
class AIConfigIn(BaseModel):
    enabled: bool
    model: Annotated[str, StringConstraints(pattern=r"^claude-[a-z0-9-]{2,60}$")]
    effort: Annotated[str, StringConstraints(pattern=r"^(low|medium|high|xhigh|max)$")]
    extra_instructions: Annotated[str, StringConstraints(max_length=2000)] = ""


@router.get("/ai/config")
def get_ai_config(user: P(Perm.ai_config), db: DB) -> dict:
    return ai_config(db)


@router.put("/ai/config")
def put_ai_config(body: AIConfigIn, request: Request, admin: P(Perm.ai_config), db: DB) -> dict:
    row = db.get(Setting, "ai_config") or Setting(key="ai_config", value={})
    row.value = body.model_dump()
    row.updated_by = admin.id
    db.add(row)
    audit(db, admin.id, "admin.ai_config.update", "setting", "ai_config", body.model_dump(), ip=client_ip(request))
    db.commit()
    return row.value


@router.get("/ai/analytics")
def ai_analytics(user: P(Perm.ai_analytics), db: DB, days: int = Query(30, ge=1, le=365)) -> dict:
    since = utcnow() - timedelta(days=days)
    base = select(AIMessage).where(AIMessage.role == "assistant", AIMessage.created_at >= since)
    msgs = db.scalars(base).all()
    n = len(msgs)
    by_status: dict[str, int] = {}
    for m in msgs:
        by_status[m.status] = by_status.get(m.status, 0) + 1
    with_sources = sum(1 for m in msgs if m.sources)
    rated = [m.feedback for m in msgs if m.feedback is not None]
    tools: dict[str, int] = {}
    for m in msgs:
        for t in m.tool_calls or []:
            tools[t.get("tool", "?")] = tools.get(t.get("tool", "?"), 0) + 1
    return {
        "period_days": days,
        "answers": n,
        "by_status": by_status,
        "answers_with_sources_pct": round(with_sources / n * 100, 1) if n else None,
        "avg_latency_ms": round(sum(m.latency_ms for m in msgs) / n) if n else None,
        "tokens": {"input": sum(m.input_tokens for m in msgs), "output": sum(m.output_tokens for m in msgs)},
        "feedback": {"positive": rated.count(1), "negative": rated.count(-1)},
        "tool_usage": tools,
        "sessions": db.scalar(select(func.count()).select_from(AISession).where(AISession.created_at >= since)) or 0,
    }


@router.get("/ai/flagged")
def ai_flagged(user: P(Perm.ai_analytics), db: DB) -> list[dict]:
    rows = db.scalars(select(AIMessage).where((AIMessage.feedback == -1) | (AIMessage.status != "ok"))
                      .order_by(AIMessage.created_at.desc()).limit(100)).all()
    return [{"id": str(m.id), "status": m.status, "feedback": m.feedback, "content": m.content[:1000],
             "sources": len(m.sources or []), "tool_calls": m.tool_calls, "created_at": m.created_at} for m in rows]


# ---------------------------------------------------------------- plans & payments
class PlanIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
    price_monthly: Decimal = Field(ge=0, le=100000, max_digits=10, decimal_places=2)
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "AED"
    features: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default_factory=list, max_length=30)
    limits: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    sort_order: int = 0


@router.get("/plans")
def admin_plans(user: P(Perm.dashboard_read), db: DB) -> list[dict]:
    return [{"id": str(p.id), "code": p.code, "name": p.name, "price_monthly": p.price_monthly, "currency": p.currency,
             "features": p.features, "limits": p.limits, "is_active": p.is_active, "sort_order": p.sort_order}
            for p in db.scalars(select(Plan).order_by(Plan.sort_order)).all()]


@router.put("/plans/{code}")
def update_plan(code: str, body: PlanIn, request: Request, admin: P(Perm.plans_write), db: DB) -> dict:
    plan = db.scalar(select(Plan).where(Plan.code == code))
    if plan is None:
        raise HTTPException(404, "Plan not found")
    allowed = {"ai_questions_per_day", "max_compare", "max_portfolios", "max_holdings", "max_watchlist",
               "advanced_analysis", "advanced_calculator", "reports", "market_intelligence_advanced"}
    if set(body.limits) - allowed:
        raise HTTPException(422, f"Unknown limit keys: {sorted(set(body.limits) - allowed)}")
    before = {"price_monthly": str(plan.price_monthly)}
    for k, v in body.model_dump().items():
        setattr(plan, k, v)
    audit(db, admin.id, "admin.plan.update", "plan", plan.id,
          {"before": before, "after": {"price_monthly": str(plan.price_monthly)}}, ip=client_ip(request))
    db.commit()
    return {"code": plan.code, "price_monthly": plan.price_monthly}


@router.get("/payments")
def admin_payments(user: P(Perm.payments_read), db: DB, page: int = Query(1, ge=1)) -> dict:
    rows = db.scalars(select(Payment).order_by(Payment.created_at.desc()).offset((page - 1) * 100).limit(100)).all()
    revenue = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "succeeded"))
    return {"total_revenue": revenue, "items": [
        {"id": str(p.id), "user_id": str(p.user_id), "amount": p.amount, "currency": p.currency,
         "status": p.status.value, "provider": p.provider, "receipt_number": p.receipt_number,
         "created_at": p.created_at} for p in rows]}


# ---------------------------------------------------------------- leads
@router.get("/leads")
def admin_leads(user: P(Perm.leads_read_all), db: DB) -> list[dict]:
    rows = db.scalars(select(Lead).order_by(Lead.created_at.desc()).limit(500)).all()
    return [{"id": str(lead.id), "status": lead.status.value, "created_at": lead.created_at,
             "broker_id": str(lead.broker_id) if lead.broker_id else None,
             "developer_id": str(lead.developer_id) if lead.developer_id else None,
             "property_id": str(lead.property_id) if lead.property_id else None,
             "first_response_at": lead.first_response_at} for lead in rows]


# ---------------------------------------------------------------- market reports
class ReportIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    summary: Annotated[str, StringConstraints(min_length=3, max_length=1000)]
    body: Annotated[str, StringConstraints(min_length=3, max_length=100000)]
    area_id: uuid.UUID | None = None
    period_start: date
    period_end: date
    geographic_coverage: Annotated[str, StringConstraints(min_length=2, max_length=160)]
    methodology: Annotated[str, StringConstraints(min_length=10, max_length=10000)]
    source_id: uuid.UUID


@router.get("/reports")
def admin_reports(user: P(Perm.reports_write), db: DB) -> list[dict]:
    return [{"id": str(r.id), "title": r.title, "status": r.status.value, "period_end": r.period_end,
             "published_at": r.published_at} for r in db.scalars(select(MarketReport).order_by(MarketReport.updated_at.desc())).all()]


@router.post("/reports", status_code=201)
def create_report(body: ReportIn, request: Request, admin: P(Perm.reports_write), db: DB) -> dict:
    if body.period_end < body.period_start:
        raise HTTPException(422, "period_end must be after period_start")
    _get(db, DataSource, body.source_id)
    r = MarketReport(**body.model_dump(), author_id=admin.id)
    db.add(r)
    audit(db, admin.id, "admin.report.create", "report", r.id, ip=client_ip(request))
    db.commit()
    return {"id": str(r.id)}


@router.post("/reports/{rid}/publish")
def publish_report(rid: uuid.UUID, request: Request, admin: P(Perm.reports_write), db: DB) -> dict:
    r = _get(db, MarketReport, rid)
    r.status = ReportStatus.published
    r.published_at = utcnow()
    audit(db, admin.id, "admin.report.publish", "report", r.id, ip=client_ip(request))
    db.commit()
    return {"id": str(r.id), "status": r.status.value}


# ---------------------------------------------------------------- notifications broadcast
class BroadcastIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    kind: Annotated[str, StringConstraints(pattern=r"^(area_report|rental_market|system)$")] = "system"
    campaign_key: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{3,60}$")]


@router.post("/notifications/broadcast", status_code=202)
def broadcast(body: BroadcastIn, request: Request, admin: P(Perm.notifications_send), db: DB) -> dict:
    users = db.scalars(select(User).where(User.is_active.is_(True), User.role == Role.user)).all()
    sent = 0
    for u in users:
        prefs = (u.preferences.notification_prefs if u.preferences else None) or {}
        if prefs.get(body.kind, True):
            sent += notifications.notify(db, u.id, body.kind, body.title, body.body, f"broadcast:{body.campaign_key}")
    audit(db, admin.id, "admin.notifications.broadcast", "campaign", body.campaign_key, {"sent": sent}, ip=client_ip(request))
    db.commit()
    return {"sent": sent}


# ---------------------------------------------------------------- support
@router.get("/support/tickets")
def admin_tickets(user: P(Perm.support_manage), db: DB, status: TicketStatus | None = None) -> list[dict]:
    q = select(SupportTicket)
    if status:
        q = q.where(SupportTicket.status == status)
    rows = db.scalars(q.order_by(SupportTicket.created_at.desc()).limit(500)).all()
    return [{"id": str(t.id), "user_id": str(t.user_id), "category": t.category.value, "subject": t.subject,
             "body": t.body, "related_type": t.related_type, "related_id": t.related_id, "status": t.status.value,
             "resolution": t.resolution, "created_at": t.created_at} for t in rows]


@router.patch("/support/tickets/{tid}")
def update_ticket(tid: uuid.UUID, body: TicketUpdateIn, request: Request, admin: P(Perm.support_manage), db: DB) -> dict:
    t = _get(db, SupportTicket, tid)
    t.status = body.status
    t.assignee_id = admin.id
    if body.resolution is not None:
        t.resolution = body.resolution
    if body.status == TicketStatus.resolved:
        notifications.notify(db, t.user_id, "support", "Your support request was resolved", t.subject, f"ticket:{t.id}:resolved")
    audit(db, admin.id, "admin.ticket.update", "ticket", t.id, {"status": body.status.value}, ip=client_ip(request))
    db.commit()
    return {"id": str(t.id), "status": t.status.value}


# ---------------------------------------------------------------- audit
@router.get("/audit-logs")
def audit_logs(user: P(Perm.audit_read), db: DB, entity_type: str | None = Query(None, max_length=40),
               actor_id: uuid.UUID | None = None, page: int = Query(1, ge=1)) -> list[dict]:
    q = select(AuditLog)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    rows = db.scalars(q.order_by(AuditLog.created_at.desc()).offset((page - 1) * 100).limit(100)).all()
    return [{"id": str(a.id), "actor_id": str(a.actor_id) if a.actor_id else None, "action": a.action,
             "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details,
             "ip_address": a.ip_address, "created_at": a.created_at} for a in rows]


__all__ = ["router", "ADMIN_ROLES"]
