"""Seed reference data (plans) and, optionally, a clearly-labelled DEMO dataset.

    python -m app.seed               # plans only (safe in production)
    python -m app.seed --demo        # plans + synthetic demo listings/market data (development only)
    python -m app.seed --demo-listings  # demo developers/projects/listings only, on the real areas already
                                        # loaded (keeps real market data); remove later with
                                        # python -m app.reference_data --purge-demo
    python -m app.seed --admin EMAIL # create a super admin; password read from AQARIQ_SEED_ADMIN_PASSWORD
                                     # or generated and printed once

Demo developers, projects and listings are fictional. All demo figures are attributed to a
data source of kind "demo" so the apps display them as non-real data.
"""

from __future__ import annotations

import argparse
import os
import random
import secrets
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import (
    Area,
    AreaMetric,
    Broker,
    CompletionStatus,
    DataSource,
    Developer,
    MarketReport,
    MetricKind,
    Plan,
    PriceHistory,
    Project,
    ProjectStatus,
    Property,
    PropertyType,
    RentalEvidence,
    ReportStatus,
    Role,
    SourceKind,
    User,
    UserPreference,
    VerificationStatus,
)

PLANS = [
    {"code": "free", "name": "Free", "price_monthly": Decimal("0"), "sort_order": 0,
     "features": ["Basic property search", "Compare 2 properties", "Basic calculator", "5 AI questions per day"],
     "limits": {"ai_questions_per_day": 5, "max_compare": 2, "max_portfolios": 1, "max_holdings": 3,
                "max_watchlist": 20, "advanced_analysis": False, "advanced_calculator": False, "reports": False,
                "market_intelligence_advanced": False}},
    {"code": "premium", "name": "Premium", "price_monthly": Decimal("49"), "sort_order": 1,
     "features": ["Advanced property analysis", "Compare up to 4 properties", "Full investment calculator & scenarios",
                  "Unlimited watchlist", "50 AI questions per day"],
     "limits": {"ai_questions_per_day": 50, "max_compare": 4, "max_portfolios": 1, "max_holdings": 10,
                "max_watchlist": 500, "advanced_analysis": True, "advanced_calculator": True, "reports": False,
                "market_intelligence_advanced": False}},
    {"code": "pro", "name": "Pro", "price_monthly": Decimal("149"), "sort_order": 2,
     "features": ["Advanced market intelligence & area comparison", "Multiple portfolios", "Downloadable reports",
                  "200 AI questions per day", "Everything in Premium"],
     "limits": {"ai_questions_per_day": 200, "max_compare": 4, "max_portfolios": 10, "max_holdings": 100,
                "max_watchlist": 2000, "advanced_analysis": True, "advanced_calculator": True, "reports": True,
                "market_intelligence_advanced": True}},
]

# Area attributes are general public knowledge; all numeric market figures below are synthetic.
AREAS = [
    ("downtown-dubai", "Downtown Dubai", 25.1972, 55.2744, 2350, 7.4,
     ["Dubai Mall", "Burj Khalifa", "Dubai Opera", "Burj Park"], ["Burj Khalifa/Dubai Mall Metro (Red Line)"],
     ["DIFC", "Business Bay"]),
    ("dubai-marina", "Dubai Marina", 25.0805, 55.1403, 1750, 6.9,
     ["Marina Walk", "Marina Mall", "JBR Beach"], ["DMCC & Sobha Realty Metro (Red Line)", "Dubai Tram"],
     ["Jumeirah Lakes Towers", "Dubai Media City"]),
    ("business-bay", "Business Bay", 25.1850, 55.2650, 1650, 7.1,
     ["Dubai Water Canal", "Bay Avenue"], ["Business Bay Metro (Red Line)"], ["Downtown Dubai", "DIFC"]),
    ("palm-jumeirah", "Palm Jumeirah", 25.1124, 55.1390, 3100, 5.6,
     ["Beaches", "Nakheel Mall", "The Pointe"], ["Palm Monorail"], ["Dubai Media City"]),
    ("dubai-hills-estate", "Dubai Hills Estate", 25.1050, 55.2450, 1800, 6.2,
     ["Dubai Hills Mall", "Dubai Hills Park", "Golf course"], ["Al Khail Road access"], ["Al Barsha"]),
    ("jumeirah-village-circle", "Jumeirah Village Circle", 25.0590, 55.2060, 1050, 8.1,
     ["Circle Mall", "Community parks"], ["Al Khail Road access"], ["Dubai Production City"]),
    ("dubai-creek-harbour", "Dubai Creek Harbour", 25.2010, 55.3460, 1900, 6.5,
     ["Creek Marina", "Ras Al Khor Wildlife Sanctuary views"], ["Creek Metro (Green Line) nearby"], ["Downtown Dubai"]),
    ("jumeirah-lake-towers", "Jumeirah Lake Towers", 25.0700, 55.1450, 1250, 7.6,
     ["Lakes", "Retail podiums"], ["DMCC & JLT Metro (Red Line)"], ["Dubai Marina", "DMCC Free Zone"]),
]

DEVELOPERS = [
    ("meridian-crest", "Meridian Crest Developments (demo)", VerificationStatus.verified, 2004),
    ("azure-dune", "Azure Dune Properties (demo)", VerificationStatus.verified, 2011),
    ("falcon-gate", "Falcon Gate Real Estate (demo)", VerificationStatus.pending, 2019),
    ("oasis-line", "Oasis Line Holdings (demo)", VerificationStatus.verified, 1998),
]


def seed_plans(db: Session) -> None:
    for p in PLANS:
        existing = db.scalar(select(Plan).where(Plan.code == p["code"]))
        if existing is None:
            db.add(Plan(**p))
    db.commit()


def seed_admin(db: Session, email: str) -> None:
    from email_validator import EmailNotValidError, validate_email

    try:  # same rules as the login endpoint, so the account can actually sign in
        email = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError as e:
        sys.exit(f"Invalid admin email: {e}")
    if db.scalar(select(User).where(User.email == email.lower())):
        print(f"admin {email} already exists")
        return
    password = os.environ.get("AQARIQ_SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(18) + "A1!"
    u = User(email=email.lower(), full_name="Platform Admin", password_hash=hash_password(password),
             role=Role.super_admin, email_verified=True)
    u.preferences = UserPreference(objectives=[], locations=[], notification_prefs={})
    db.add(u)
    db.commit()
    if not os.environ.get("AQARIQ_SEED_ADMIN_PASSWORD"):
        print(f"Created super admin {email} with generated password: {password}\nStore it securely now; it is not shown again.")
    else:
        print(f"Created super admin {email}")


def seed_demo(db: Session) -> None:
    if get_settings().is_production:
        sys.exit("Refusing to load demo data in production")
    if db.scalar(select(DataSource).where(DataSource.kind == SourceKind.demo)):
        print("demo data already present")
        return
    rnd = random.Random(42)  # nosec B311  # noqa: S311 - synthetic demo data only
    src = DataSource(name="Aqariq demo dataset (synthetic)", kind=SourceKind.demo,
                     licence_notes="Synthetic data generated for development and design review. Not real market data.",
                     methodology="Randomised values around illustrative levels; for UI and QA purposes only.")
    db.add(src)
    db.flush()

    areas = {}
    today = date.today().replace(day=1)
    months = [(today - timedelta(days=30 * i)).replace(day=1) for i in range(24, 0, -1)]
    for slug, name, lat, lng, ppsf, gy, amen, transport, biz in AREAS:
        a = Area(slug=slug, name=name, latitude=lat, longitude=lng, amenities=amen, transport=transport,
                 business_districts=biz, infrastructure=[],
                 description=f"{name} is one of Dubai's established residential and investment communities.")
        db.add(a)
        db.flush()
        areas[slug] = (a, ppsf, gy)
        level, rent_level = Decimal(ppsf) * Decimal("0.88"), Decimal(ppsf) * Decimal(gy) / 100 * 800
        for m in months:
            level *= Decimal(str(1 + rnd.uniform(-0.004, 0.012)))
            rent_level *= Decimal(str(1 + rnd.uniform(-0.003, 0.010)))
            vals = {
                MetricKind.avg_price_sqft: level,
                MetricKind.avg_annual_rent: rent_level,
                MetricKind.gross_yield_pct: rent_level / (level * 800) * 100,
                MetricKind.transactions: Decimal(rnd.randint(150, 900)),
                MetricKind.new_supply_units: Decimal(rnd.randint(0, 400)),
            }
            for k, v in vals.items():
                db.add(AreaMetric(area_id=a.id, metric=k, period=m, value=v.quantize(Decimal("0.0001")),
                                  source_id=src.id, published_at=m + timedelta(days=40)))
        for _ in range(12):
            beds = rnd.choice([0, 1, 1, 2, 2, 3])
            size = Decimal(400 + beds * 350 + rnd.randint(-60, 120))
            db.add(RentalEvidence(area_id=a.id, property_type=PropertyType.apartment, bedrooms=beds, size_sqft=size,
                                  annual_rent=(size * level * Decimal(gy) / 100 * Decimal(str(rnd.uniform(0.9, 1.1)))).quantize(Decimal("1")),
                                  observed_on=today - timedelta(days=rnd.randint(5, 150)), source_id=src.id))

    devs = []
    for slug, name, status, year in DEVELOPERS:
        d = Developer(slug=slug, name=name, verification_status=status, established_year=year,
                      description=f"{name} is a fictional developer used for demonstration purposes.")
        db.add(d)
        devs.append(d)
    broker = Broker(company_name="Harbourline Realty (demo)", licence_number="DEMO-0001", licence_authority="Demo authority",
                    verification_status=VerificationStatus.verified, verified_at=datetime.now(UTC))
    db.add(broker)
    db.flush()

    projects = []
    names = ["Crescent", "Horizon", "Lumen", "Seabreeze", "Atrium", "Palmyra", "Vista", "Aurum", "Cedar", "Harbour"]
    for i, (slug, (a, _, _)) in enumerate(areas.items()):
        for j in range(2):
            d = devs[(i + j) % len(devs)]
            st = rnd.choice([ProjectStatus.completed, ProjectStatus.completed, ProjectStatus.under_construction])
            pr = Project(slug=f"{slug}-{names[(i + j) % len(names)].lower()}-{j}", name=f"{names[(i + j) % len(names)]} {['Residences', 'Tower'][j]}",
                         developer_id=d.id, area_id=a.id, status=st,
                         expected_completion=today + timedelta(days=rnd.randint(200, 900)) if st != ProjectStatus.completed else None,
                         actual_completion=today - timedelta(days=rnd.randint(200, 2000)) if st == ProjectStatus.completed else None,
                         latitude=a.latitude + rnd.uniform(-0.006, 0.006), longitude=a.longitude + rnd.uniform(-0.006, 0.006),
                         verification_status=d.verification_status if d.verification_status == VerificationStatus.verified
                         else VerificationStatus.pending,
                         source_id=src.id, description="Fictional demo project.")
            db.add(pr)
            projects.append(pr)
    db.flush()

    now = datetime.now(UTC)
    for pr in projects:
        a, ppsf, gy = next(v for v in areas.values() if v[0].id == pr.area_id)
        for _ in range(4):
            beds = rnd.choice([0, 1, 1, 2, 2, 3, 4])
            ptype = PropertyType.penthouse if beds == 4 else PropertyType.apartment
            size = Decimal(420 + beds * 380 + rnd.randint(-80, 160))
            price = (size * Decimal(ppsf) * Decimal(str(rnd.uniform(0.85, 1.15)))).quantize(Decimal("1000"))
            has_rent = rnd.random() > 0.2
            rent = (price * Decimal(gy) / 100 * Decimal(str(rnd.uniform(0.85, 1.15)))).quantize(Decimal("1000")) if has_rent else None
            verified = rnd.random() > 0.25
            off_plan = pr.status != ProjectStatus.completed
            p = Property(
                title=f"{'Studio' if beds == 0 else f'{beds}-Bed'} {ptype.value.title()} in {pr.name}",
                description=f"Demo listing in {pr.name}, {a.name}. Synthetic data for development only.",
                area_id=a.id, project_id=pr.id, developer_id=pr.developer_id,
                broker_id=broker.id if rnd.random() > 0.4 else None,
                property_type=ptype, bedrooms=beds, bathrooms=max(1, beds), size_sqft=size, asking_price=price,
                completion_status=CompletionStatus.off_plan if off_plan else CompletionStatus.ready,
                completion_date=pr.expected_completion if off_plan else pr.actual_completion,
                furnished=rnd.random() > 0.5,
                latitude=(pr.latitude or a.latitude) + rnd.uniform(-0.002, 0.002),
                longitude=(pr.longitude or a.longitude) + rnd.uniform(-0.002, 0.002),
                images=[], annual_rent=None if off_plan else rent, annual_rent_is_verified=bool(rent) and verified and rnd.random() > 0.5,
                service_charge_per_sqft=Decimal(rnd.choice([14, 16, 18, 20, 22, 25])),
                verification_status=VerificationStatus.verified if verified else VerificationStatus.pending,
                verified_at=now if verified else None, source_id=src.id,
                listed_at=now - timedelta(days=rnd.randint(1, 120)),
            )
            db.add(p)
            db.flush()
            db.add(PriceHistory(property_id=p.id, price=(price * Decimal("1.03")).quantize(Decimal("1000")),
                                recorded_at=p.listed_at, source_id=src.id))
            db.add(PriceHistory(property_id=p.id, price=price, recorded_at=now - timedelta(days=1), source_id=src.id))

    db.add(MarketReport(
        title="Demo: Dubai residential rental snapshot", status=ReportStatus.published, published_at=now,
        summary="Illustrative report generated from the synthetic demo dataset.",
        body="This demo report summarises synthetic rent and price series for the covered areas. It exists to "
             "exercise the report UI and the AI report search tool and contains no real market information.",
        period_start=months[-12], period_end=months[-1], geographic_coverage="8 Dubai communities (demo)",
        methodology="Synthetic series; see data source notes.", source_id=src.id))
    db.commit()
    print("demo data loaded")



# Demo listing photos (CC0, generic; see static/CREDITS.md). They do not show the listed properties.
LISTING_PHOTOS = {
    "exterior": ["exterior-1.jpg", "exterior-2.jpg"],
    "living": ["living-1.jpg", "living-2.jpg", "living-3.jpg"],
    "kitchen": ["kitchen-1.jpg", "kitchen-2.jpg"],
    "bedroom": ["bedroom-1.jpg", "bedroom-2.jpg"],
    "extra": ["dining-1.jpg", "pool-1.jpg", "pool-2.jpg"],
}
# Illustrative gross yield (%) per area, used only to give demo listings a plausible asking rent.
DEMO_YIELD = {a[0]: a[5] for a in AREAS}
DEMO_PPSF = {a[0]: a[4] for a in AREAS}
VILLA_AREAS = {"dubai-hills-estate", "palm-jumeirah"}


def _listing_images(rnd: random.Random) -> list[str]:
    base = f"{get_settings().public_base_url.rstrip('/')}/static/listings/"
    return [base + rnd.choice(LISTING_PHOTOS[k]) for k in ("living", "kitchen", "bedroom", "exterior", "extra")]


def _round_k(x: Decimal) -> Decimal:
    """Round to the nearest AED 1,000."""
    return (x / 1000).quantize(Decimal("1")) * 1000


def seed_demo_listings(db: Session) -> None:
    """Fictional developers, projects and listings on the real areas already in the database.

    Asking prices are anchored to each area's latest stored price per sq ft (real DLD data when loaded) so the
    listings look plausible, but every row is attributed to a demo source and labelled "Demo data" in the apps.
    No area-level market data is created or changed.
    """
    if get_settings().is_production:
        sys.exit("Refusing to load demo data in production")
    if db.scalar(select(DataSource).where(DataSource.kind == SourceKind.demo)):
        print("demo data already present (remove it first with: python -m app.reference_data --purge-demo)")
        return
    areas = list(db.scalars(select(Area).order_by(Area.name)))
    if not areas:
        sys.exit("No areas found. Load them first: python -m app.reference_data --areas")
    rnd = random.Random(7)  # nosec B311  # noqa: S311 - synthetic demo data only
    src = DataSource(name="Aqariq demo listings (synthetic)", kind=SourceKind.demo,
                     licence_notes="Fictional developers, projects and listings for development and design review. "
                                   "Listing photos are generic CC0 images and do not show the listed properties.",
                     methodology="Asking prices = area's latest price per sq ft x random factor; rents from an "
                                 "illustrative yield. For UI and QA purposes only.")
    db.add(src)
    devs = []
    for slug, name, status, year in DEVELOPERS:
        d = db.scalar(select(Developer).where(Developer.slug == slug)) or Developer(slug=slug)
        d.name, d.verification_status, d.established_year = name, status, year
        d.description = f"{name} is a fictional developer used for demonstration purposes."
        db.add(d)
        devs.append(d)
    broker = Broker(company_name="Harbourline Realty (demo)", licence_number="DEMO-0001",
                    licence_authority="Demo authority", verification_status=VerificationStatus.verified,
                    verified_at=datetime.now(UTC))
    db.add(broker)
    db.flush()

    today = date.today()
    now = datetime.now(UTC)
    names = ["Crescent", "Horizon", "Lumen", "Seabreeze", "Atrium", "Palmyra", "Vista", "Aurum", "Cedar", "Harbour"]
    n_props = 0
    for i, a in enumerate(areas):
        latest = db.scalar(
            select(AreaMetric.value)
            .where(AreaMetric.area_id == a.id, AreaMetric.metric == MetricKind.avg_price_sqft)
            .order_by(AreaMetric.period.desc())
            .limit(1)
        )
        ppsf = Decimal(latest) if latest else Decimal(DEMO_PPSF.get(a.slug, 1500))
        gy = Decimal(str(DEMO_YIELD.get(a.slug, 6.5)))
        for j in range(2):
            d = devs[(i + j) % len(devs)]
            nm = names[(i + j) % len(names)]
            st = ProjectStatus.under_construction if j == 1 and rnd.random() > 0.4 else ProjectStatus.completed
            done = st == ProjectStatus.completed
            pr = Project(
                slug=f"{a.slug}-{nm.lower()}-demo-{j}", name=f"{nm} {['Residences', 'Tower'][j]} (demo)",
                developer_id=d.id, area_id=a.id, status=st,
                expected_completion=None if done else today + timedelta(days=rnd.randint(200, 900)),
                actual_completion=today - timedelta(days=rnd.randint(200, 2000)) if done else None,
                latitude=(a.latitude or 25.2) + rnd.uniform(-0.006, 0.006),
                longitude=(a.longitude or 55.27) + rnd.uniform(-0.006, 0.006),
                verification_status=VerificationStatus.verified
                if d.verification_status == VerificationStatus.verified else VerificationStatus.pending,
                source_id=src.id, description="Fictional demo project.",
            )
            db.add(pr)
            db.flush()
            for _ in range(4):
                if a.slug in VILLA_AREAS and j == 0 and rnd.random() > 0.4:
                    ptype, beds = rnd.choice([PropertyType.villa, PropertyType.townhouse]), rnd.choice([3, 4, 5])
                    size = Decimal(1800 + beds * 550 + rnd.randint(-150, 300))
                    factor = Decimal(str(rnd.uniform(0.75, 1.0)))  # villas trade lower per sq ft
                else:
                    beds = rnd.choice([0, 1, 1, 2, 2, 3, 4])
                    ptype = PropertyType.penthouse if beds == 4 else PropertyType.apartment
                    size = Decimal(420 + beds * 380 + rnd.randint(-80, 160))
                    factor = Decimal(str(rnd.uniform(0.85, 1.15)))
                price = _round_k(size * ppsf * factor)
                rent = None
                if done and rnd.random() >= 0.2:
                    rent = _round_k(price * gy / 100 * Decimal(str(rnd.uniform(0.85, 1.15))))
                verified = rnd.random() > 0.25
                label = "Studio" if beds == 0 else f"{beds}-Bed"
                p = Property(
                    title=f"{label} {ptype.value.title()} in {pr.name.removesuffix(' (demo)')}",
                    description=f"Demo listing in {pr.name}, {a.name}. Synthetic data for development only; "
                                "photos are generic and do not show this property.",
                    area_id=a.id, project_id=pr.id, developer_id=pr.developer_id,
                    broker_id=broker.id if rnd.random() > 0.4 else None,
                    property_type=ptype, bedrooms=beds, bathrooms=max(1, beds), size_sqft=size, asking_price=price,
                    completion_status=CompletionStatus.ready if done else CompletionStatus.off_plan,
                    completion_date=pr.actual_completion if done else pr.expected_completion,
                    furnished=rnd.random() > 0.5,
                    latitude=pr.latitude + rnd.uniform(-0.002, 0.002),
                    longitude=pr.longitude + rnd.uniform(-0.002, 0.002),
                    images=_listing_images(rnd), annual_rent=rent, annual_rent_is_verified=False,
                    service_charge_per_sqft=Decimal(rnd.choice([14, 16, 18, 20, 22, 25])),
                    verification_status=VerificationStatus.verified if verified else VerificationStatus.pending,
                    verified_at=now if verified else None, source_id=src.id,
                    listed_at=now - timedelta(days=rnd.randint(1, 120)),
                )
                db.add(p)
                db.flush()
                db.add(PriceHistory(property_id=p.id, price=_round_k(price * Decimal("1.03")),
                                    recorded_at=p.listed_at, source_id=src.id))
                db.add(PriceHistory(property_id=p.id, price=price, recorded_at=now - timedelta(days=1),
                                    source_id=src.id))
                n_props += 1
    db.commit()
    print(f"demo listings loaded: {n_props} properties in {len(areas)} areas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--demo-listings", action="store_true")
    ap.add_argument("--admin", metavar="EMAIL")
    args = ap.parse_args()
    with SessionLocal() as db:
        seed_plans(db)
        if args.demo:
            seed_demo(db)
        if args.demo_listings:
            seed_demo_listings(db)
        if args.admin:
            seed_admin(db, args.admin)
    print("seed complete")


if __name__ == "__main__":
    main()
