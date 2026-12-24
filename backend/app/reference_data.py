"""Real reference data: remove the synthetic demo dataset and load real area profiles.

    python -m app.reference_data --purge-demo   # delete everything attributed to the "demo" data source
    python -m app.reference_data --areas        # create/update the real area profiles below

Area text is factual, general description only. Market figures are NOT set here: they come from
official data via `python -m app.import_dld` (Dubai Land Department open data).
Area photos are Wikimedia Commons images stored in backend/static/areas, credited per their licence.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import (
    Area,
    AreaMetric,
    Broker,
    Calculation,
    DataSource,
    Developer,
    Holding,
    Lead,
    MarketReport,
    PriceHistory,
    Project,
    Property,
    RentalEvidence,
    SourceKind,
    User,
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

# DLD names each area by its official community ("area_name_en") and, for branded developments,
# a master project. The importer matches either. Extend these lists if the import report shows
# unmatched names that belong to an area.
AREAS: list[dict] = [
    dict(
        slug="downtown-dubai", name="Downtown Dubai", latitude=25.1972, longitude=55.2744,
        description=("Downtown Dubai is a mixed-use district developed by Emaar Properties around the Burj Khalifa, "
                     "the world's tallest building, and The Dubai Mall. It combines high-rise apartments, hotels, "
                     "offices and the Dubai Fountain, and is one of the city's most established prime residential areas."),
        amenities=["The Dubai Mall", "Burj Khalifa", "Dubai Opera", "Dubai Fountain", "Burj Park"],
        transport=["Burj Khalifa/Dubai Mall Metro station (Red Line)", "Sheikh Zayed Road", "Financial Centre Road"],
        business_districts=["DIFC", "Business Bay"],
        dld_areas=["Burj Khalifa", "Downtown Dubai"], dld_master_projects=["Downtown Dubai"],
    ),
    dict(
        slug="dubai-marina", name="Dubai Marina", latitude=25.0805, longitude=55.1403,
        description=("Dubai Marina is a waterfront community built along a man-made canal lined with residential "
                     "towers, with the Marina Walk promenade and the JBR beachfront next door. It is one of Dubai's "
                     "most popular rental markets."),
        amenities=["Marina Walk", "Dubai Marina Mall", "JBR Beach", "The Walk at JBR"],
        transport=["Dubai Metro (Red Line)", "Dubai Tram", "Sheikh Zayed Road"],
        business_districts=["Jumeirah Lake Towers (DMCC)", "Dubai Media City", "Dubai Internet City"],
        dld_areas=["Marsa Dubai", "Dubai Marina"], dld_master_projects=["Dubai Marina"],
    ),
    dict(
        slug="business-bay", name="Business Bay", latitude=25.1850, longitude=55.2650,
        description=("Business Bay is a central business and residential district on the Dubai Water Canal, next to "
                     "Downtown Dubai. It mixes office towers, hotels and apartment buildings."),
        amenities=["Dubai Water Canal boardwalk", "Bay Avenue", "Marasi Drive"],
        transport=["Business Bay Metro station (Red Line)", "Al Khail Road", "Sheikh Zayed Road"],
        business_districts=["Downtown Dubai", "DIFC"],
        dld_areas=["Business Bay"], dld_master_projects=["Business Bay"],
    ),
    dict(
        slug="palm-jumeirah", name="Palm Jumeirah", latitude=25.1124, longitude=55.1390,
        description=("Palm Jumeirah is a palm-shaped artificial island developed by Nakheel, with beachfront villas on "
                     "the fronds, apartment buildings along the trunk and resort hotels on the crescent, including "
                     "Atlantis The Palm."),
        amenities=["Beaches", "Nakheel Mall", "The Pointe", "Atlantis The Palm"],
        transport=["The Palm Monorail", "Road link to Sheikh Zayed Road"],
        business_districts=["Dubai Media City", "Dubai Internet City"],
        dld_areas=["Palm Jumeirah"], dld_master_projects=["Palm Jumeirah"],
    ),
    dict(
        slug="dubai-hills-estate", name="Dubai Hills Estate", latitude=25.1050, longitude=55.2450,
        description=("Dubai Hills Estate is a master-planned community by Emaar and Meraas within Mohammed Bin Rashid "
                     "City, built around an 18-hole championship golf course. It offers villas, townhouses and "
                     "apartments, with Dubai Hills Park and Dubai Hills Mall."),
        amenities=["Dubai Hills Mall", "Dubai Hills Park", "Dubai Hills Golf Club"],
        transport=["Al Khail Road", "Umm Suqeim Street"],
        business_districts=["Al Barsha", "Downtown Dubai"],
        dld_areas=["Hadaeq Sheikh Mohammed Bin Rashid", "Dubai Hills"], dld_master_projects=["Dubai Hills Estate", "Dubai Hills"],
    ),
    dict(
        slug="jumeirah-village-circle", name="Jumeirah Village Circle", latitude=25.0590, longitude=55.2060,
        description=("Jumeirah Village Circle (JVC) is a family-oriented community laid out in a circular plan of "
                     "low- and mid-rise apartment buildings, townhouses and villas around landscaped parks. It is "
                     "known for comparatively affordable prices and strong rental demand."),
        amenities=["Circle Mall", "Community parks"],
        transport=["Al Khail Road", "Sheikh Mohammed Bin Zayed Road", "Hessa Street"],
        business_districts=["Dubai Production City", "Dubai Sports City", "Al Barsha"],
        dld_areas=["Al Barsha South Fourth", "Jumeirah Village Circle"], dld_master_projects=["Jumeirah Village Circle", "Jumeirah Village"],
    ),
    dict(
        slug="dubai-creek-harbour", name="Dubai Creek Harbour", latitude=25.2010, longitude=55.3460,
        description=("Dubai Creek Harbour is a waterfront development by Emaar on Dubai Creek, next to the Ras Al Khor "
                     "Wildlife Sanctuary, with apartment towers overlooking the creek and the Downtown skyline."),
        amenities=["Creek Marina", "Creek Beach", "Ras Al Khor Wildlife Sanctuary"],
        transport=["Ras Al Khor Road", "Al Khail Road"],
        business_districts=["Downtown Dubai", "Dubai Festival City"],
        dld_areas=["Al Khairan First", "Dubai Creek Harbour"], dld_master_projects=["Dubai Creek Harbour", "Dubai Creek Harbour (The Lagoons)"],
    ),
    dict(
        slug="jumeirah-lake-towers", name="Jumeirah Lake Towers", latitude=25.0700, longitude=55.1450,
        description=("Jumeirah Lake Towers (JLT) is a mixed-use community of residential and office towers grouped in "
                     "clusters around artificial lakes, and home to the DMCC free zone. It sits beside Dubai Marina "
                     "across Sheikh Zayed Road."),
        amenities=["Lakeside walks", "JLT Park", "Cafés and restaurants"],
        transport=["Dubai Metro (Red Line)", "Sheikh Zayed Road"],
        business_districts=["DMCC Free Zone", "Dubai Marina", "Dubai Media City"],
        dld_areas=["Al Thanyah Fifth", "Jumeirah Lakes Towers"], dld_master_projects=["Jumeirah Lakes Towers", "Jumeirah Lake Towers"],
    ),
]

# Area photos: 1280px copies from Wikimedia Commons, served from backend/static/areas/<slug>.jpg.
# Each licence requires the credit below to be shown with the photo (it is appended to the area description).
PHOTOS: dict[str, dict] = {
    "downtown-dubai": dict(artist="Jimmy Baikovicius", license="CC BY-SA 2.0",
                           page="https://commons.wikimedia.org/wiki/File:Skyline_Downtown_Dubai_140514-2096-jikatu_(14167168656).jpg"),
    "dubai-marina": dict(artist="Norlando Pobre", license="CC BY 2.0",
                         page="https://commons.wikimedia.org/wiki/File:Dubai_Marina_Skyline.jpg"),
    "business-bay": dict(artist="Kyle Joy P. Canete", license="CC BY-SA 4.0",
                         page="https://commons.wikimedia.org/wiki/File:Dubai_Business_Bay.jpg"),
    "palm-jumeirah": dict(artist="Alec Wilson", license="CC BY-SA 2.0",
                          page="https://commons.wikimedia.org/wiki/File:Palm_Jumeirah,Dubai_(15048707596).jpg"),
    "dubai-hills-estate": dict(artist="Emirateshills777", license="CC BY-SA 4.0",
                               page="https://commons.wikimedia.org/wiki/File:Dubai_hills_sunset.jpg"),
    "dubai-creek-harbour": dict(artist="Sajitkk", license="CC BY-SA 4.0",
                                page="https://commons.wikimedia.org/wiki/File:Dubai_creek_harbour_skyline.jpg"),
    "jumeirah-lake-towers": dict(artist="Molochmeditates", license="CC BY-SA 4.0",
                                 page="https://commons.wikimedia.org/wiki/File:JLT_at_Night.jpg"),
}


def _photo_url(slug: str) -> str | None:
    if slug not in PHOTOS or not (STATIC_DIR / "areas" / f"{slug}.jpg").exists():
        return None
    return f"{get_settings().public_base_url.rstrip('/')}/static/areas/{slug}.jpg"


def purge_demo(db: Session) -> dict:
    """Delete all rows attributed to demo data sources and the fictional entities they describe."""
    demo_ids = list(db.scalars(select(DataSource.id).where(DataSource.kind == SourceKind.demo)))
    if not demo_ids:
        return {"demo_sources": 0}
    prop_ids = list(db.scalars(select(Property.id).where(Property.source_id.in_(demo_ids))))
    proj_ids = list(db.scalars(select(Project.id).where(Project.source_id.in_(demo_ids))))
    dev_ids = set(db.scalars(select(Project.developer_id).where(Project.id.in_(proj_ids))))
    dev_ids |= {d for d in db.scalars(select(Property.developer_id).where(Property.id.in_(prop_ids))) if d}
    broker_ids = {b for b in db.scalars(select(Property.broker_id).where(Property.id.in_(prop_ids))) if b}
    # Only delete developers/brokers no real (non-demo) row still points at.
    dev_ids -= set(db.scalars(select(Property.developer_id).where(Property.source_id.notin_(demo_ids))))
    dev_ids -= set(db.scalars(select(Project.developer_id).where(
        (Project.source_id.is_(None)) | (Project.source_id.notin_(demo_ids)))))
    broker_ids -= set(db.scalars(select(Property.broker_id).where(Property.source_id.notin_(demo_ids))))

    counts = {"properties": len(prop_ids), "projects": len(proj_ids), "developers": len(dev_ids),
              "brokers": len(broker_ids), "demo_sources": len(demo_ids)}
    if prop_ids:
        for model in (Calculation, Holding, Lead):
            db.execute(update(model).where(model.property_id.in_(prop_ids)).values(property_id=None))
        db.execute(delete(PriceHistory).where(PriceHistory.property_id.in_(prop_ids)))
    db.execute(delete(PriceHistory).where(PriceHistory.source_id.in_(demo_ids)))
    db.execute(delete(Property).where(Property.id.in_(prop_ids)))
    if proj_ids:
        db.execute(update(Lead).where(Lead.project_id.in_(proj_ids)).values(project_id=None))
        db.execute(delete(Project).where(Project.id.in_(proj_ids)))
    if dev_ids:
        db.execute(update(User).where(User.developer_id.in_(dev_ids)).values(developer_id=None))
        db.execute(update(Lead).where(Lead.developer_id.in_(dev_ids)).values(developer_id=None))
        db.execute(delete(Developer).where(Developer.id.in_(dev_ids)))
    if broker_ids:
        db.execute(update(User).where(User.broker_id.in_(broker_ids)).values(broker_id=None))
        db.execute(update(Lead).where(Lead.broker_id.in_(broker_ids)).values(broker_id=None))
        db.execute(delete(Broker).where(Broker.id.in_(broker_ids)))
    counts["area_metrics"] = db.execute(delete(AreaMetric).where(AreaMetric.source_id.in_(demo_ids))).rowcount
    counts["rental_evidence"] = db.execute(delete(RentalEvidence).where(RentalEvidence.source_id.in_(demo_ids))).rowcount
    counts["market_reports"] = db.execute(delete(MarketReport).where(MarketReport.source_id.in_(demo_ids))).rowcount
    db.execute(delete(DataSource).where(DataSource.id.in_(demo_ids)))
    db.commit()
    return counts


def _credit(slug: str) -> str:
    p = PHOTOS.get(slug)
    if not p:
        return ""
    return f"\n\nPhoto: {p['artist']}, {p['license']}, via Wikimedia Commons ({p['page']})."


def load_areas(db: Session) -> int:
    n = 0
    for a in AREAS:
        row = db.scalar(select(Area).where(Area.slug == a["slug"])) or Area(slug=a["slug"])
        row.name, row.emirate = a["name"], "Dubai"
        row.latitude, row.longitude = a["latitude"], a["longitude"]
        row.description = a["description"] + _credit(a["slug"])
        row.amenities, row.transport = a["amenities"], a["transport"]
        row.business_districts, row.infrastructure = a["business_districts"], []
        row.image_url = _photo_url(a["slug"])
        db.add(row)
        n += 1
    db.commit()
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--purge-demo", action="store_true")
    ap.add_argument("--areas", action="store_true")
    args = ap.parse_args()
    if not (args.purge_demo or args.areas):
        ap.error("nothing to do: pass --purge-demo and/or --areas")
    with SessionLocal() as db:
        if args.purge_demo:
            print("purged demo data:", purge_demo(db))
        if args.areas:
            print(f"loaded {load_areas(db)} area profiles")


if __name__ == "__main__":
    main()
