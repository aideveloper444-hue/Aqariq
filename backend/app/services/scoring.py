"""Transparent, rule-based investment scoring.

The score is a weighted average of component scores (0-100). A component with no supporting
data is excluded rather than guessed, and the overall data-confidence level drops accordingly.
Every component returns the inputs and the rule that produced it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import MetricKind, Project, ProjectStatus, Property, VerificationStatus
from app.services import finance, market

SCORING_VERSION = "1.0"

WEIGHTS = {
    "rental_potential": Decimal("0.30"),
    "price_competitiveness": Decimal("0.25"),
    "location": Decimal("0.15"),
    "developer_project_risk": Decimal("0.15"),
    "data_confidence": Decimal("0.15"),
}


def _clamp(v: Decimal, lo: int = 0, hi: int = 100) -> int:
    return int(max(Decimal(lo), min(Decimal(hi), v)).quantize(Decimal("1")))


def _rental_component(db: Session, p: Property) -> dict:
    rent = p.annual_rent
    basis = "listing rent (verified)" if p.annual_rent_is_verified else "listing rent (estimate)"
    if rent is None:
        est = market.rental_estimate(db, p.area_id, p.property_type.value, p.bedrooms)
        if est:
            rent = est["annual_rent"]
            basis = f"comparable rental evidence (n={est['sample_size']})"
    if rent is None:
        return {"available": False, "reason": "No rent data for this property or comparable units."}
    gy = finance.gross_yield_pct(p.asking_price, rent)
    area_yield = market.latest_metric(db, p.area_id, MetricKind.gross_yield_pct)
    if area_yield:
        diff = gy - Decimal(area_yield["value"])
        score = _clamp(Decimal(60) + diff * Decimal(15))
        rule = "60 + 15 × (property gross yield − area average gross yield), clamped to 0–100"
    else:
        score = _clamp((gy - Decimal(2)) * Decimal(15))
        rule = "15 × (gross yield − 2%), clamped to 0–100 (no area benchmark available)"
    return {
        "available": True,
        "score": score,
        "inputs": {
            "gross_yield_pct": str(gy),
            "annual_rent": str(rent),
            "rent_basis": basis,
            "area_avg_gross_yield_pct": str(area_yield["value"]) if area_yield else None,
        },
        "rule": rule,
    }


def _price_component(db: Session, p: Property) -> dict:
    ppsf = Decimal(p.asking_price) / Decimal(p.size_sqft)
    bench = market.latest_metric(db, p.area_id, MetricKind.avg_price_sqft)
    bench_val = Decimal(bench["value"]) if bench else market.listing_price_per_sqft_median(db, p.area_id)
    if not bench_val:
        return {"available": False, "reason": "No price-per-sq-ft benchmark for this area."}
    discount_pct = (bench_val - ppsf) / bench_val * 100
    return {
        "available": True,
        "score": _clamp(Decimal(60) + discount_pct * Decimal(2)),
        "inputs": {
            "price_per_sqft": str(ppsf.quantize(Decimal("0.01"))),
            "benchmark_price_per_sqft": str(Decimal(bench_val).quantize(Decimal("0.01"))),
            "benchmark_basis": "area average (market data)" if bench else "median of active listings in area",
            "discount_to_benchmark_pct": str(discount_pct.quantize(Decimal("0.01"))),
        },
        "rule": "60 + 2 × discount to benchmark (%), clamped to 0–100",
    }


def _location_component(p: Property) -> dict:
    a = p.area
    signals = len(a.transport or []) + len(a.business_districts or []) + len(a.amenities or [])
    if signals == 0:
        return {"available": False, "reason": "No location attributes recorded for this area."}
    return {
        "available": True,
        "score": _clamp(Decimal(40) + Decimal(signals) * Decimal(6)),
        "inputs": {
            "transport_links": len(a.transport or []),
            "business_districts_nearby": len(a.business_districts or []),
            "amenities": len(a.amenities or []),
        },
        "rule": "40 + 6 × number of recorded transport, business-district and amenity attributes, max 100",
    }


def _developer_component(db: Session, p: Property) -> dict:
    if p.developer is None:
        return {"available": False, "reason": "No developer linked to this property."}
    completed = db.scalar(
        select(func.count()).select_from(Project).where(
            Project.developer_id == p.developer_id,
            Project.status == ProjectStatus.completed,
            Project.verification_status == VerificationStatus.verified,
        )
    ) or 0
    score = Decimal(30)
    if p.developer.verification_status == VerificationStatus.verified:
        score += 30
    score += min(Decimal(completed) * 8, Decimal(32))
    if p.completion_status.value == "ready":
        score += 8  # completion risk removed
    return {
        "available": True,
        "score": _clamp(score),
        "inputs": {
            "developer": p.developer.name,
            "developer_verified": p.developer.verification_status == VerificationStatus.verified,
            "verified_completed_projects": completed,
            "completion_status": p.completion_status.value,
        },
        "rule": "30 base + 30 if developer verified + 8 per verified completed project (max 32) + 8 if ready",
    }


def _confidence_component(p: Property) -> dict:
    score = Decimal(20)
    notes = []
    if p.verification_status == VerificationStatus.verified:
        score += 40
    else:
        notes.append(f"listing is {p.verification_status.value}")
    if p.annual_rent_is_verified:
        score += 15
    else:
        notes.append("rent is an estimate")
    age_days = (datetime.now(UTC) - p.listed_at).days if p.listed_at else 9999
    if age_days <= 90:
        score += 15
    else:
        notes.append("listing older than 90 days")
    if p.source.kind.value in ("official", "licensed"):
        score += 10
    if p.source.kind.value == "demo":
        score = min(score, Decimal(20))
        notes.append("demo data — not real market information")
    return {
        "available": True,
        "score": _clamp(score),
        "inputs": {"source_kind": p.source.kind.value, "listing_age_days": age_days, "notes": notes},
        "rule": "20 base + 40 verified listing + 15 verified rent + 15 if listed ≤90 days + 10 official/licensed "
        "source; capped at 20 for demo data",
    }


def score_property(db: Session, p: Property) -> dict:
    components = {
        "rental_potential": _rental_component(db, p),
        "price_competitiveness": _price_component(db, p),
        "location": _location_component(p),
        "developer_project_risk": _developer_component(db, p),
        "data_confidence": _confidence_component(p),
    }
    available = {k: v for k, v in components.items() if v["available"]}
    weight_sum = sum(WEIGHTS[k] for k in available)
    overall = None
    if weight_sum >= Decimal("0.5"):
        overall = _clamp(sum(Decimal(v["score"]) * WEIGHTS[k] for k, v in available.items()) / weight_sum)
    coverage = (weight_sum * 100).quantize(Decimal("1"))
    conf = components["data_confidence"]["score"]
    level = "high" if conf >= 75 and coverage == 100 else "medium" if conf >= 45 and coverage >= 70 else "low"
    return {
        "version": SCORING_VERSION,
        "overall": overall,
        "overall_note": None if overall is not None else "Not enough data to produce a reliable score.",
        "data_coverage_pct": int(coverage),
        "confidence_level": level,
        "weights": {k: str(v) for k, v in WEIGHTS.items()},
        "components": components,
        "method": "Weighted average of available components; missing components are excluded and the "
        "remaining weights re-normalised. A score is withheld if under 50% of weight is available.",
        "disclaimer": "Analytical indicator only — not financial advice or a guarantee of returns.",
    }
