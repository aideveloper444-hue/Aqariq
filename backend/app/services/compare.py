"""Property comparison with identical assumptions and explicit comparability limitations."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.services import finance, market, scoring
from app.services import properties as props


def build_comparison(db: Session, property_ids: list[uuid.UUID]) -> dict:
    ids = list(dict.fromkeys(property_ids))
    if not 2 <= len(ids) <= 4:
        raise HTTPException(422, "Select between 2 and 4 distinct properties")
    loaded = []
    for pid in ids:
        p = props.get_active(db, pid)
        if p is None:
            raise HTTPException(404, f"Property {pid} not found")
        loaded.append(p)

    rows, sources, limitations = [], {}, []
    for p in loaded:
        rent, rent_basis = p.annual_rent, None
        if rent is not None:
            rent_basis = "verified" if p.annual_rent_is_verified else "listing estimate"
        else:
            est = market.rental_estimate(db, p.area_id, p.property_type.value, p.bedrooms)
            if est:
                rent, rent_basis = est["annual_rent"], f"comparable evidence median (n={est['sample_size']})"
                for s in est["sources"]:
                    sources[s["source_id"]] = s
        calc = finance.quick_net_estimate(p.asking_price, rent, p.size_sqft, p.service_charge_per_sqft) if rent else None
        score = scoring.score_property(db, p)
        ref = market.source_ref(p.source, scope=f"listing {p.id}")
        sources[ref["source_id"]] = ref
        rows.append({
            "id": str(p.id),
            "title": p.title,
            "image": (p.images or [None])[0],
            "location": p.area.name,
            "developer": p.developer.name if p.developer else None,
            "property_type": p.property_type.value,
            "bedrooms": p.bedrooms,
            "completion_status": p.completion_status.value,
            "price": p.asking_price,
            "size_sqft": p.size_sqft,
            "price_per_sqft": (Decimal(p.asking_price) / Decimal(p.size_sqft)).quantize(Decimal("0.01")),
            "annual_rent": rent,
            "rent_basis": rent_basis or "unavailable",
            "gross_yield_pct": calc.gross_rental_yield_pct if calc else None,
            "net_yield_pct": calc.net_rental_yield_pct if calc else None,
            "total_acquisition_cost": calc.total_purchase_cost if calc else
            finance.calculate(finance.InvestmentInputs(purchase_price=p.asking_price, expected_annual_rent=0,
                                                       holding_years=1)).total_purchase_cost,
            "monthly_cash_flow": calc.monthly_cash_flow if calc else None,
            "investment_score": score["overall"],
            "risk_level": _risk_level(score),
            "data_confidence": score["confidence_level"],
            "verification_status": p.verification_status.value,
            "is_demo_data": ref["is_demo"],
        })

    types = {r["property_type"] for r in rows}
    if len(types) > 1:
        limitations.append(f"Mixed property types ({', '.join(sorted(types))}); yields and price per sq ft are not directly comparable.")
    statuses = {r["completion_status"] for r in rows}
    if len(statuses) > 1:
        limitations.append("Mix of ready and off-plan properties: off-plan rent is hypothetical until completion and carries delivery risk.")
    missing_rent = [r["title"] for r in rows if r["annual_rent"] is None]
    if missing_rent:
        limitations.append(f"No rent data for: {', '.join(missing_rent)}. Yield and cash flow are not shown for these.")
    est_rent = [r["title"] for r in rows if r["rent_basis"] not in ("verified", "unavailable")]
    if est_rent:
        limitations.append(f"Rent is estimated (not verified) for: {', '.join(est_rent)}.")
    if any(r["is_demo_data"] for r in rows):
        limitations.append("Includes demo data that does not represent real market listings.")
    if any(r["investment_score"] is None for r in rows):
        limitations.append("At least one property lacks enough data for an investment score.")

    rankable = not limitations or all(
        not lim.startswith(("Mixed property types", "No rent data")) for lim in limitations
    )
    return {
        "properties": rows,
        "assumptions": finance.STANDARD_ASSUMPTIONS,
        "limitations": limitations,
        "ranking_appropriate": rankable,
        "highlights": _highlights(rows) if rankable else {},
        "sources": list(sources.values()),
    }


def _risk_level(score: dict) -> str:
    dev = score["components"]["developer_project_risk"]
    conf = score["confidence_level"]
    if not dev["available"] or conf == "low":
        return "elevated"
    return "lower" if dev["score"] >= 70 and conf == "high" else "moderate"


def _highlights(rows: list[dict]) -> dict:
    def best(key: str, highest: bool = True):
        vals = [(r[key], r["id"]) for r in rows if r[key] is not None]
        if len(vals) < 2:
            return None
        return (max if highest else min)(vals)[1]

    return {
        "lowest_price_per_sqft": best("price_per_sqft", highest=False),
        "highest_gross_yield": best("gross_yield_pct"),
        "highest_net_yield": best("net_yield_pct"),
        "highest_monthly_cash_flow": best("monthly_cash_flow"),
        "highest_investment_score": best("investment_score"),
    }
