"""Import official Dubai Land Department (DLD) open data into monthly area market metrics.

Download the CSVs in a browser from the DLD open-data page
(https://dubailand.gov.ae/en/open-data/real-estate-data/) or Dubai Pulse, then run:

    python -m app.import_dld --transactions Transactions.csv [--rents Rent_Contracts.csv] [--since 2024-01] [--until 2026-10] [--dry-run]

Files of any size are streamed. Both the Dubai Pulse column names (instance_date, actual_worth,
procedure_area, area_name_en ...) and the DLD website export names (Transaction Date, Amount,
Property Size (sq.m), Area ...) are recognised.

Metrics written per area and month (property_type "all", residential only):
  transactions       count of residential sales
  avg_price          median sale price (AED)
  avg_price_sqft     median sale price per sq ft (AED)
  avg_annual_rent    median annual rent of residential Ejari contracts (AED)       [--rents]
  avg_rent_sqft      median annual rent per sq ft (AED)                            [--rents]
  gross_yield_pct    avg_rent_sqft / avg_price_sqft x 100 for the same month       [--rents]
Medians need at least MIN_SAMPLE records in the month; counts are always written.
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Area, AreaMetric, DataSource, MetricKind, SourceKind
from app.reference_data import AREAS

SQM_TO_SQFT = 10.7639
MIN_SAMPLE = 5
SOURCE_NAME = "Dubai Land Department — Open Data"
SOURCE_URL = "https://dubailand.gov.ae/en/open-data/real-estate-data/"
METHODOLOGY = (
    "Monthly aggregates computed by Aqariq from DLD open data. Sales: registered residential sale transactions "
    "(transaction group 'Sales'); values are medians of the registered price and price per sq ft (size converted "
    "from sq m). Rents: residential Ejari contracts by start month; medians of annual amount and annual amount per "
    f"sq ft. Months with fewer than {MIN_SAMPLE} records are not priced. Gross yield = median rent per sq ft / "
    "median price per sq ft for the same area and month. Areas are matched by DLD area name or master project."
)

# canonical field -> accepted (normalised) header names, first match wins
TX_FIELDS = {
    "date": ["instance_date", "transaction_date", "date"],
    "group": ["trans_group_en", "group_en", "transaction_type", "trans_group"],
    "usage": ["property_usage_en", "usage_en", "usage", "property_usage"],
    "prop_type": ["property_type_en", "prop_type_en", "property_type"],
    "prop_subtype": ["property_sub_type_en", "prop_sb_type_en", "property_sub_type"],
    "area": ["area_name_en", "area_en", "area", "area_name"],
    "master": ["master_project_en", "master_project"],
    "worth": ["actual_worth", "amount", "trans_value", "transaction_value"],
    "size_sqm": ["procedure_area", "property_size_sq_m", "transaction_size_sq_m", "size_sq_m"],
}
RENT_FIELDS = {
    "date": ["contract_start_date", "start_date", "registration_date"],
    "usage": ["property_usage_en", "usage_en", "usage", "property_usage"],
    "area": ["area_name_en", "area_en", "area", "area_name"],
    "master": ["master_project_en", "master_project"],
    "annual": ["annual_amount", "annual_rent"],
    "size_sqm": ["actual_area", "property_size_sq_m", "size_sq_m"],
}
DATE_FORMATS = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y", "%d-%m-%Y %H:%M:%S",
                "%d-%m-%Y %H:%M", "%d/%m/%Y", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"]


def _norm(h: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", h.strip().lower())).strip("_")


def _key(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _parse_date(s: str) -> date | None:
    s = (s or "").strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def _num(s: str | None) -> float | None:
    try:
        v = float((s or "").replace(",", "").strip())
    except ValueError:
        return None
    return v if v > 0 else None


def _resolve(headers: list[str], spec: dict, required: set[str], path: str) -> dict[str, str]:
    by_norm = {_norm(h): h for h in headers}
    out = {}
    for field, names in spec.items():
        hit = next((by_norm[n] for n in names if n in by_norm), None)
        if hit:
            out[field] = hit
    missing = required - out.keys()
    if missing:
        sys.exit(f"{path}: cannot find column(s) for {sorted(missing)}. Headers seen: {headers}")
    return out


def _matchers() -> tuple[dict[str, str], dict[str, str]]:
    by_area, by_master = {}, {}
    for a in AREAS:
        for n in a["dld_areas"]:
            by_area[_key(n)] = a["slug"]
        for n in a["dld_master_projects"]:
            by_master[_key(n)] = a["slug"]
    return by_area, by_master


def _slug_for(row: dict, cols: dict, by_area: dict, by_master: dict) -> str | None:
    if "master" in cols and (s := by_master.get(_key(row.get(cols["master"])))):
        return s
    return by_area.get(_key(row.get(cols["area"])))


RESIDENTIAL_SUBTYPES = ("flat", "villa", "residential", "townhouse", "apartment")
NON_RESIDENTIAL_HINTS = ("hotel", "commercial", "office", "shop", "industrial", "labor", "government")


def _residential(row: dict, cols: dict) -> bool:
    """Residential units/villas only. Uses the usage column when filled, else the property (sub)type."""
    usage = (row.get(cols["usage"]) or "").strip().lower() if "usage" in cols else ""
    ptype = (row.get(cols["prop_type"]) or "").strip().lower() if "prop_type" in cols else ""
    sub = (row.get(cols["prop_subtype"]) or "").strip().lower() if "prop_subtype" in cols else ""
    # land plots and whole-building sales distort price per sq ft
    if ptype == "land" or (ptype == "building" and "villa" not in sub):
        return False
    if usage:
        return "resid" in usage
    if sub:
        return any(h in sub for h in RESIDENTIAL_SUBTYPES) and not any(h in sub for h in NON_RESIDENTIAL_HINTS)
    return "usage" not in cols and "prop_subtype" not in cols


def scan_transactions(paths: list[str], since: date, stats: Counter, unmatched: Counter):
    by_area, by_master = _matchers()
    prices, ppsf = defaultdict(list), defaultdict(list)
    for path in paths:
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
            rd = csv.DictReader(fh)
            cols = _resolve(rd.fieldnames or [], TX_FIELDS, {"date", "area", "worth", "size_sqm"}, path)
            for row in rd:
                stats["tx_rows"] += 1
                if "group" in cols and "sale" not in (row.get(cols["group"]) or "").lower():
                    continue
                if not _residential(row, cols):
                    continue
                d = _parse_date(row.get(cols["date"]))
                if d is None:
                    stats["tx_bad_date"] += 1
                    continue
                if d < since:
                    continue
                slug = _slug_for(row, cols, by_area, by_master)
                if slug is None:
                    unmatched[(row.get(cols["area"]) or "").strip()] += 1
                    continue
                worth, sqm = _num(row.get(cols["worth"])), _num(row.get(cols["size_sqm"]))
                if not worth or not sqm:
                    stats["tx_missing_value"] += 1
                    continue
                psf = worth / (sqm * SQM_TO_SQFT)
                if not 100 <= psf <= 30000:  # drop obvious data-entry outliers
                    stats["tx_outlier"] += 1
                    continue
                k = (slug, d.replace(day=1))
                prices[k].append(worth)
                ppsf[k].append(psf)
                stats["tx_used"] += 1
    return prices, ppsf


def scan_rents(paths: list[str], since: date, stats: Counter, unmatched: Counter):
    by_area, by_master = _matchers()
    rents, rpsf = defaultdict(list), defaultdict(list)
    for path in paths:
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
            rd = csv.DictReader(fh)
            cols = _resolve(rd.fieldnames or [], RENT_FIELDS, {"date", "area", "annual"}, path)
            for row in rd:
                stats["rent_rows"] += 1
                if not _residential(row, cols):
                    continue
                d = _parse_date(row.get(cols["date"]))
                if d is None:
                    stats["rent_bad_date"] += 1
                    continue
                if d < since:
                    continue
                slug = _slug_for(row, cols, by_area, by_master)
                if slug is None:
                    unmatched[(row.get(cols["area"]) or "").strip()] += 1
                    continue
                annual = _num(row.get(cols["annual"]))
                if not annual or not 5_000 <= annual <= 20_000_000:
                    stats["rent_outlier"] += 1
                    continue
                k = (slug, d.replace(day=1))
                rents[k].append(annual)
                sqm = _num(row.get(cols["size_sqm"])) if "size_sqm" in cols else None
                if sqm:
                    psf = annual / (sqm * SQM_TO_SQFT)
                    if 5 <= psf <= 2000:
                        rpsf[k].append(psf)
                stats["rent_used"] += 1
    return rents, rpsf


def build_metrics(prices, ppsf, rents, rpsf) -> list[tuple[str, date, MetricKind, Decimal]]:
    out = []
    q = lambda v, p="0.01": Decimal(str(v)).quantize(Decimal(p))  # noqa: E731
    for k, vals in prices.items():
        out.append((*k, MetricKind.transactions, Decimal(len(vals))))
        if len(vals) >= MIN_SAMPLE:
            out.append((*k, MetricKind.avg_price, q(statistics.median(vals), "1")))
            out.append((*k, MetricKind.avg_price_sqft, q(statistics.median(ppsf[k]))))
    for k, vals in rents.items():
        if len(vals) >= MIN_SAMPLE:
            out.append((*k, MetricKind.avg_annual_rent, q(statistics.median(vals), "1")))
        if len(rpsf.get(k, [])) >= MIN_SAMPLE:
            r = statistics.median(rpsf[k])
            out.append((*k, MetricKind.avg_rent_sqft, q(r)))
            if len(ppsf.get(k, [])) >= MIN_SAMPLE:
                y = r / statistics.median(ppsf[k]) * 100
                if 0 < y <= 30:
                    out.append((*k, MetricKind.gross_yield_pct, q(y)))
    return out


def write(metrics, dry_run: bool) -> int:
    with SessionLocal() as db:
        areas = {a.slug: a.id for a in db.scalars(select(Area)).all()}
        missing = {m[0] for m in metrics} - areas.keys()
        if missing:
            sys.exit(f"areas not in database: {sorted(missing)}. Run: python -m app.reference_data --areas")
        if dry_run:
            return 0
        src = db.scalar(select(DataSource).where(DataSource.name == SOURCE_NAME))
        if src is None:
            src = DataSource(name=SOURCE_NAME, kind=SourceKind.official, url=SOURCE_URL)
            db.add(src)
        src.kind, src.url, src.methodology, src.is_active = SourceKind.official, SOURCE_URL, METHODOLOGY, True
        src.licence_notes = ("Dubai Land Department open data. Attribute 'Source: Dubai Land Department'. "
                             "Review the current DLD / Dubai Pulse open-data terms before commercial launch.")
        db.flush()
        existing = {(m.area_id, m.metric, m.period): m for m in db.scalars(
            select(AreaMetric).where(AreaMetric.source_id == src.id, AreaMetric.property_type == "all"))}
        today = date.today()
        for slug, period, metric, value in metrics:
            aid = areas[slug]
            if (row := existing.get((aid, metric, period))) is not None:
                row.value, row.published_at = value, today
            else:
                db.add(AreaMetric(area_id=aid, metric=metric, period=period, value=value, property_type="all",
                                  source_id=src.id, published_at=today))
        db.commit()
        return len(metrics)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--transactions", action="append", default=[], metavar="CSV")
    ap.add_argument("--rents", action="append", default=[], metavar="CSV")
    ap.add_argument("--since", default=None, help="first month to import, YYYY-MM (default: 36 months ago)")
    ap.add_argument("--until", default=None, help="last month to import, YYYY-MM (use to skip a partial month)")
    ap.add_argument("--dry-run", action="store_true", help="parse and report without writing")
    args = ap.parse_args()
    if not args.transactions and not args.rents:
        ap.error("pass --transactions and/or --rents")
    if args.since:
        since = date.fromisoformat(args.since + "-01")
    else:
        t = date.today()
        since = date(t.year - 3, t.month, 1)

    stats, unmatched = Counter(), Counter()
    prices, ppsf = scan_transactions(args.transactions, since, stats, unmatched) if args.transactions else ({}, {})
    rents, rpsf = scan_rents(args.rents, since, stats, unmatched) if args.rents else ({}, {})
    metrics = build_metrics(prices, ppsf, rents, rpsf)
    if args.until:
        last = date.fromisoformat(args.until + "-01")
        metrics = [m for m in metrics if m[1] <= last]

    print("rows:", dict(stats))
    per_area = Counter(m[0] for m in metrics)
    months = sorted({m[1] for m in metrics})
    print(f"metrics: {len(metrics)} across {len(per_area)} areas, "
          f"{months[0]:%Y-%m} to {months[-1]:%Y-%m}" if months else "metrics: 0")
    for slug, n in sorted(per_area.items()):
        print(f"  {slug}: {n}")
    if unmatched:
        print("top unmatched DLD area names (add to dld_areas in app/reference_data.py if they belong to an area):")
        for name, n in unmatched.most_common(15):
            print(f"  {n:>8}  {name}")
    written = write(metrics, args.dry_run)
    print("dry run: nothing written" if args.dry_run else f"written: {written} metric values")


if __name__ == "__main__":
    main()
