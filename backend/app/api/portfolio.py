"""Portfolio tracking. Recorded actuals are kept separate from estimates throughout."""

import csv
import io
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.tools import _csv_safe
from app.core.deps import DB, CurrentUser
from app.models import CashFlow, CashFlowKind, Holding, Portfolio, Valuation
from app.schemas import CashFlowIn, HoldingIn, PortfolioIn, ValuationIn
from app.services import entitlements, finance

router = APIRouter(prefix="/portfolios", tags=["portfolio"])
D0 = Decimal("0")


def _own_portfolio(db, user, pid: uuid.UUID) -> Portfolio:
    p = db.scalar(select(Portfolio).options(selectinload(Portfolio.holdings)).where(Portfolio.id == pid))
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Portfolio not found")
    return p


def _own_holding(db, user, hid: uuid.UUID) -> Holding:
    h = db.get(Holding, hid)
    if h is None or h.portfolio.user_id != user.id:
        raise HTTPException(404, "Holding not found")
    return h


def _latest_valuation(h: Holding) -> Valuation | None:
    return max(h.valuations, key=lambda v: v.valued_on) if h.valuations else None


def _holding_metrics(h: Holding) -> dict:
    share = Decimal(h.ownership_pct) / 100
    pmt = finance.monthly_payment(Decimal(h.mortgage_amount), Decimal(h.mortgage_rate_pct), h.mortgage_years)
    annual_debt = pmt * 12 * share
    rent = Decimal(h.annual_rent) * share
    expenses = (Decimal(h.annual_service_charges) + Decimal(h.annual_other_expenses)) * share
    noi = rent - expenses
    cost = (Decimal(h.purchase_price) + Decimal(h.acquisition_costs)) * share
    capital = cost - Decimal(h.mortgage_amount) * share
    val = _latest_valuation(h)
    recorded_income = sum((Decimal(c.amount) for c in h.cash_flows if c.kind == CashFlowKind.income), D0) * share
    recorded_exp = sum((Decimal(c.amount) for c in h.cash_flows if c.kind == CashFlowKind.expense), D0) * share
    return {
        "id": str(h.id), "name": h.name, "location": h.location, "property_id": str(h.property_id) if h.property_id else None,
        "purchase_date": h.purchase_date, "ownership_pct": h.ownership_pct, "is_tracking_only": h.is_tracking_only,
        "recorded": {
            "acquisition_value": finance.money(Decimal(h.purchase_price) * share),
            "total_cost": finance.money(cost),
            "capital_invested": finance.money(capital),
            "annual_rent": finance.money(rent),
            "annual_expenses": finance.money(expenses),
            "net_operating_income": finance.money(noi),
            "annual_debt_service": finance.money(annual_debt),
            "annual_cash_flow": finance.money(noi - annual_debt),
            "cash_flow_ledger_income": finance.money(recorded_income),
            "cash_flow_ledger_expenses": finance.money(recorded_exp),
        },
        "estimated": {
            "current_value": finance.money(Decimal(val.value) * share) if val else None,
            "value_basis": val.basis if val else None,
            "valued_on": val.valued_on if val else None,
            "unrealised_gain": finance.money((Decimal(val.value) - Decimal(h.purchase_price)) * share) if val else None,
        },
    }


def _summary(p: Portfolio) -> dict:
    holdings = [_holding_metrics(h) for h in p.holdings]
    def total(section: str, key: str):
        vals = [h[section][key] for h in holdings if h[section][key] is not None]
        return finance.money(sum(vals, D0)) if vals else None

    est_missing = sum(1 for h in holdings if h["estimated"]["current_value"] is None)
    capital = total("recorded", "capital_invested") or D0
    cf = total("recorded", "annual_cash_flow") or D0
    return {
        "id": str(p.id), "name": p.name,
        "recorded": {k: total("recorded", k) for k in (
            "acquisition_value", "total_cost", "capital_invested", "annual_rent", "annual_expenses",
            "net_operating_income", "annual_debt_service", "annual_cash_flow")},
        "estimated": {
            "portfolio_value": total("estimated", "current_value"),
            "holdings_without_valuation": est_missing,
            "unrealised_gain": total("estimated", "unrealised_gain"),
        },
        "performance": {
            "cash_on_cash_pct": finance.pct(cf / capital * 100) if capital > 0 else None,
            "note": "Cash-on-cash uses recorded annual cash flow and capital invested.",
        },
        "holdings": holdings,
    }


@router.get("")
def list_portfolios(user: CurrentUser, db: DB) -> list[dict]:
    rows = db.scalars(
        select(Portfolio).options(selectinload(Portfolio.holdings)).where(Portfolio.user_id == user.id).order_by(Portfolio.created_at)
    ).all()
    return [_summary(p) for p in rows]


@router.post("", status_code=201)
def create_portfolio(body: PortfolioIn, user: CurrentUser, db: DB) -> dict:
    n = db.scalar(select(func.count()).select_from(Portfolio).where(Portfolio.user_id == user.id)) or 0
    entitlements.check_limit(db, user, "max_portfolios", n)
    p = Portfolio(user_id=user.id, name=body.name)
    db.add(p)
    db.commit()
    return _summary(_own_portfolio(db, user, p.id))


@router.get("/{pid}")
def get_portfolio(pid: uuid.UUID, user: CurrentUser, db: DB) -> dict:
    return _summary(_own_portfolio(db, user, pid))


@router.delete("/{pid}", status_code=204)
def delete_portfolio(pid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    db.delete(_own_portfolio(db, user, pid))
    db.commit()


@router.post("/{pid}/holdings", status_code=201)
def add_holding(pid: uuid.UUID, body: HoldingIn, user: CurrentUser, db: DB) -> dict:
    p = _own_portfolio(db, user, pid)
    total_holdings = db.scalar(
        select(func.count()).select_from(Holding).join(Portfolio).where(Portfolio.user_id == user.id)
    ) or 0
    entitlements.check_limit(db, user, "max_holdings", total_holdings)
    if body.mortgage_amount > body.purchase_price:
        raise HTTPException(422, "Mortgage cannot exceed purchase price")
    if body.mortgage_amount > 0 and body.mortgage_years == 0:
        raise HTTPException(422, "mortgage_years is required with a mortgage")
    h = Holding(portfolio_id=p.id, **body.model_dump())
    db.add(h)
    db.commit()
    db.refresh(h)
    return _holding_metrics(h)


@router.put("/holdings/{hid}")
def update_holding(hid: uuid.UUID, body: HoldingIn, user: CurrentUser, db: DB) -> dict:
    h = _own_holding(db, user, hid)
    if body.mortgage_amount > body.purchase_price:
        raise HTTPException(422, "Mortgage cannot exceed purchase price")
    for k, v in body.model_dump().items():
        setattr(h, k, v)
    db.commit()
    return _holding_metrics(h)


@router.delete("/holdings/{hid}", status_code=204)
def delete_holding(hid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    db.delete(_own_holding(db, user, hid))
    db.commit()


@router.get("/holdings/{hid}/performance")
def holding_performance(hid: uuid.UUID, user: CurrentUser, db: DB) -> dict:
    h = _own_holding(db, user, hid)
    by_month: dict[str, dict] = {}
    for c in sorted(h.cash_flows, key=lambda c: c.occurred_on):
        key = c.occurred_on.strftime("%Y-%m")
        m = by_month.setdefault(key, {"month": key, "income": D0, "expense": D0})
        m["income" if c.kind == CashFlowKind.income else "expense"] += Decimal(c.amount)
    for m in by_month.values():
        m["net"] = m["income"] - m["expense"]
    return {
        "holding": _holding_metrics(h),
        "monthly_cash_flow": list(by_month.values()),
        "cash_flows": [{"id": str(c.id), "kind": c.kind.value, "category": c.category, "amount": c.amount,
                        "occurred_on": c.occurred_on, "note": c.note} for c in sorted(h.cash_flows, key=lambda c: c.occurred_on, reverse=True)],
        "valuation_history": [{"id": str(v.id), "value": v.value, "valued_on": v.valued_on, "basis": v.basis}
                              for v in sorted(h.valuations, key=lambda v: v.valued_on)],
        "labels": {"cash_flows": "recorded actuals", "valuations": "estimates unless basis is formal_valuation"},
    }


@router.post("/holdings/{hid}/cash-flows", status_code=201)
def add_cash_flow(hid: uuid.UUID, body: CashFlowIn, user: CurrentUser, db: DB) -> dict:
    h = _own_holding(db, user, hid)
    if body.occurred_on > date.today():
        raise HTTPException(422, "Cash flow date cannot be in the future")
    c = CashFlow(holding_id=h.id, **body.model_dump())
    db.add(c)
    db.commit()
    return {"id": str(c.id)}


@router.delete("/cash-flows/{cid}", status_code=204)
def delete_cash_flow(cid: uuid.UUID, user: CurrentUser, db: DB) -> None:
    c = db.get(CashFlow, cid)
    if c is None or c.holding.portfolio.user_id != user.id:
        raise HTTPException(404, "Cash flow not found")
    db.delete(c)
    db.commit()


@router.post("/holdings/{hid}/valuations", status_code=201)
def add_valuation(hid: uuid.UUID, body: ValuationIn, user: CurrentUser, db: DB) -> dict:
    h = _own_holding(db, user, hid)
    if body.valued_on > date.today():
        raise HTTPException(422, "Valuation date cannot be in the future")
    v = Valuation(holding_id=h.id, **body.model_dump())
    db.add(v)
    db.commit()
    return {"id": str(v.id)}


@router.get("/{pid}/report")
def portfolio_report(pid: uuid.UUID, user: CurrentUser, db: DB) -> StreamingResponse:
    entitlements.require_feature(db, user, "reports")
    s = _summary(_own_portfolio(db, user, pid))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Aqariq EstateAI portfolio report", _csv_safe(s["name"]), date.today().isoformat()])
    w.writerow([])
    w.writerow(["Holding", "Location", "Ownership %", "Acquisition value (recorded)", "Capital invested (recorded)",
                "Annual rent (recorded)", "Annual expenses (recorded)", "Annual cash flow (recorded)",
                "Current value (estimate)", "Value basis"])
    for h in s["holdings"]:
        w.writerow([_csv_safe(h["name"]), _csv_safe(h["location"]), h["ownership_pct"], h["recorded"]["acquisition_value"],
                    h["recorded"]["capital_invested"], h["recorded"]["annual_rent"], h["recorded"]["annual_expenses"],
                    h["recorded"]["annual_cash_flow"], h["estimated"]["current_value"] or "", h["estimated"]["value_basis"] or ""])
    w.writerow([])
    w.writerow(["Totals (recorded)"] + [f"{k}: {v}" for k, v in s["recorded"].items()])
    w.writerow(["Totals (estimated)"] + [f"{k}: {v}" for k, v in s["estimated"].items()])
    w.writerow(["Note", "Estimated values are user-entered or indicative and are not formal valuations unless stated."])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="portfolio-{pid}.csv"'})
