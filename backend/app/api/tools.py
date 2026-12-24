"""Investment calculator and property comparison endpoints."""

import csv
import io
import uuid
from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.core.deps import DB, CurrentUser
from app.models import Calculation, Comparison
from app.schemas import CalculateRequest, CompareIn, ComparisonSaveIn
from app.services import entitlements, finance
from app.services.compare import build_comparison

router = APIRouter(tags=["tools"])

_BASIC_FIELDS = {"purchase_price", "expected_annual_rent", "acquisition_charges_pct", "agency_commission_pct",
                 "other_acquisition_costs", "service_charges_annual", "vacancy_pct"}


def _result_dict(r: finance.InvestmentResult) -> dict:
    d = asdict(r)
    return d


@router.post("/calculator")
def calculate(body: CalculateRequest, user: CurrentUser, db: DB) -> dict:
    inputs = body.inputs.model_dump()
    advanced = entitlements.limits_for(db, user).get("advanced_calculator")
    if not advanced:
        defaults = finance.InvestmentInputs(purchase_price=1, expected_annual_rent=0)
        used_advanced = [k for k, v in inputs.items() if k not in _BASIC_FIELDS and v != getattr(defaults, k)]
        if used_advanced or body.scenario_overrides:
            raise HTTPException(402, {"code": "upgrade_required", "feature": "advanced_calculator",
                                      "message": "Mortgage, projections and scenario editing require Premium.",
                                      "fields": used_advanced})
    try:
        base_in = finance.InvestmentInputs(**inputs)
        base = finance.calculate(base_in)
        scenarios = {}
        if body.include_scenarios:
            overrides = body.scenario_overrides.model_dump() if body.scenario_overrides else {}
            for name in ("conservative", "base", "optimistic"):
                s_in = finance.scenario_inputs(base_in, name, overrides.get(name))
                res = finance.calculate(s_in)
                scenarios[name] = {
                    "assumptions": {k: str(v) for k, v in asdict(s_in).items()},
                    "result": _result_dict(res),
                }
    except finance.CalculationError as e:
        raise HTTPException(422, str(e)) from None

    out = {
        "engine_version": finance.ENGINE_VERSION,
        "result": _result_dict(base),
        "scenarios": scenarios,
        "formulas": finance.FORMULAS,
        "scenario_rules": {k: {kk: str(vv) for kk, vv in v.items()} for k, v in finance.SCENARIO_PRESETS.items()},
        "disclaimer": "Estimates based on your inputs and stated assumptions. Not financial advice.",
    }
    if body.save_as:
        db.add(Calculation(
            user_id=user.id, property_id=body.property_id, name=body.save_as,
            inputs={k: str(v) for k, v in inputs.items()},
            outputs={k: str(v) for k, v in asdict(base).items() if k != "projections" and k != "warnings"},
            engine_version=finance.ENGINE_VERSION,
        ))
        db.commit()
    return out


@router.get("/calculator/saved")
def saved_calculations(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Calculation).where(Calculation.user_id == user.id).order_by(Calculation.created_at.desc()).limit(50)).all()
    return [{"id": str(c.id), "name": c.name, "property_id": str(c.property_id) if c.property_id else None,
             "inputs": c.inputs, "outputs": c.outputs, "created_at": c.created_at} for c in rows]


@router.post("/compare")
def compare(body: CompareIn, user: CurrentUser, db: DB) -> dict:
    entitlements.check_limit(db, user, "max_compare", len(set(body.property_ids)) - 1)
    return build_comparison(db, body.property_ids)


@router.get("/comparisons")
def list_comparisons(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Comparison).where(Comparison.user_id == user.id).order_by(Comparison.updated_at.desc())).all()
    return [{"id": str(c.id), "name": c.name, "property_ids": c.property_ids, "updated_at": c.updated_at} for c in rows]


@router.post("/comparisons", status_code=201)
def save_comparison(body: ComparisonSaveIn, user: CurrentUser, db: DB) -> dict:
    entitlements.check_limit(db, user, "max_compare", len(set(body.property_ids)) - 1)
    n = db.scalar(select(func.count()).select_from(Comparison).where(Comparison.user_id == user.id)) or 0
    if n >= 50:
        raise HTTPException(422, "Too many saved comparisons; delete some first")
    c = Comparison(user_id=user.id, name=body.name, property_ids=[str(i) for i in dict.fromkeys(body.property_ids)])
    db.add(c)
    db.commit()
    return {"id": str(c.id), "name": c.name, "property_ids": c.property_ids}


def _own_comparison(db, user, cid: uuid.UUID) -> Comparison:
    c = db.get(Comparison, cid)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Comparison not found")
    return c


@router.delete("/comparisons/{cid}", status_code=204)
def delete_comparison(cid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    db.delete(_own_comparison(db, user, cid))
    db.commit()


@router.get("/comparisons/{cid}/export")
def export_comparison(cid: uuid.UUID, user: CurrentUser, db: DB) -> StreamingResponse:
    c = _own_comparison(db, user, cid)
    data = build_comparison(db, [uuid.UUID(i) for i in c.property_ids])
    cols = ["title", "location", "developer", "property_type", "price", "size_sqft", "price_per_sqft",
            "annual_rent", "rent_basis", "gross_yield_pct", "net_yield_pct", "total_acquisition_cost",
            "monthly_cash_flow", "investment_score", "risk_level", "data_confidence", "verification_status"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for row in data["properties"]:
        w.writerow([_csv_safe(row.get(k)) for k in cols])
    w.writerow([])
    w.writerow(["Assumptions"] + [f"{k}: {v}" for k, v in data["assumptions"].items()])
    for lim in data["limitations"]:
        w.writerow(["Limitation", _csv_safe(lim)])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="comparison-{c.id}.csv"'},
    )


def _csv_safe(v) -> str:
    """Neutralise spreadsheet formula injection."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") and not _is_number(s) else s


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False
