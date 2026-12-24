from decimal import Decimal

from app.api.tools import _csv_safe
from app.models import Role
from tests.conftest import any_property_ids, login, make_user, upgrade

API = "/api/v1"


# ---------------------------------------------------------------- discovery
def test_property_search_filters_and_sort(client):
    r = client.get(f"{API}/properties", params={"max_price": 2_000_000, "sort": "price_asc", "page_size": 50})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and all(Decimal(i["asking_price"]) <= 2_000_000 for i in items)
    prices = [Decimal(i["asking_price"]) for i in items]
    assert prices == sorted(prices)
    assert all(i["is_demo_data"] for i in items)  # demo data is labelled
    r = client.get(f"{API}/properties", params={"area": "dubai-marina", "completion": "ready"})
    assert all(i["area"]["slug"] == "dubai-marina" and i["completion_status"] == "ready" for i in r.json()["items"])


def test_search_text_is_safe(client):
    r = client.get(f"{API}/properties", params={"q": "%' OR 1=1 --"})
    assert r.status_code == 200 and r.json()["total"] == 0


def test_bbox_and_map(client):
    bbox = "25.05,55.10,25.10,55.20"  # Marina / JLT
    r = client.get(f"{API}/properties/map", params={"bbox": bbox})
    assert r.status_code == 200
    assert all(25.05 <= p["lat"] <= 25.10 for p in r.json())
    assert client.get(f"{API}/properties/map", params={"bbox": "drop table"}).status_code == 422


def test_property_detail_labels_estimates(client):
    pid = any_property_ids(1)[0]
    r = client.get(f"{API}/properties/{pid}")
    assert r.status_code == 200
    d = r.json()
    assert d["source"]["is_demo"] is True
    if d["financials"]:
        assert d["financials"]["net_yield_pct"]["basis"].startswith("estimate")
    assert client.get(f"{API}/properties/00000000-0000-0000-0000-000000000000").status_code == 404


def test_area_and_market(client):
    r = client.get(f"{API}/areas/dubai-marina")
    assert r.status_code == 200
    ind = r.json()["indicators"]["avg_price_sqft"]
    assert ind["source"]["is_demo"] and ind["period"]
    m = client.get(f"{API}/market/overview").json()
    assert m["sources"] and m["geographic_scope"]
    assert client.get(f"{API}/areas/NOT_VALID").status_code == 422


# ---------------------------------------------------------------- entitlements
def test_free_plan_limits_and_upgrade(client, user_headers):
    ids = any_property_ids(3)
    r = client.post(f"{API}/compare", json={"property_ids": ids}, headers=user_headers)
    assert r.status_code == 402
    assert client.post(f"{API}/compare", json={"property_ids": ids[:2]}, headers=user_headers).status_code == 200
    calc = {"inputs": {"purchase_price": 1000000, "expected_annual_rent": 70000, "mortgage_amount": 500000,
                       "interest_rate_pct": 4, "mortgage_years": 25}}
    assert client.post(f"{API}/calculator", json=calc, headers=user_headers).status_code == 402
    r = client.get(f"{API}/properties/{ids[0]}/analysis", headers=user_headers)
    assert r.json()["locked"] is True
    upgrade(client, user_headers, "premium")
    assert client.post(f"{API}/compare", json={"property_ids": ids}, headers=user_headers).status_code == 200
    r = client.post(f"{API}/calculator", json=calc, headers=user_headers)
    assert r.status_code == 200
    body = r.json()
    assert set(body["scenarios"]) == {"conservative", "base", "optimistic"}
    assert body["result"]["monthly_mortgage_payment"] == "2639.18"
    assert client.get(f"{API}/properties/{ids[0]}/analysis", headers=user_headers).json()["locked"] is False
    # cancellation keeps access until period end
    assert client.post(f"{API}/subscription/cancel", headers=user_headers).json()["status"] == "cancelled"
    assert client.get(f"{API}/me/entitlements", headers=user_headers).json()["plan"] == "premium"


def test_basic_calculator_on_free(client, user_headers):
    r = client.post(f"{API}/calculator", json={"inputs": {"purchase_price": 1000000, "expected_annual_rent": 70000,
                                                          "service_charges_annual": 15000}}, headers=user_headers)
    assert r.status_code == 200
    assert r.json()["result"]["gross_rental_yield_pct"] == "7.00"


def test_comparison_limitations(client, user_headers):
    upgrade(client, user_headers, "premium")
    r = client.post(f"{API}/compare", json={"property_ids": any_property_ids(4)}, headers=user_headers)
    d = r.json()
    assert len(d["properties"]) == 4
    assert any("demo data" in lim for lim in d["limitations"])
    assert d["assumptions"]


# ---------------------------------------------------------------- watchlist / alerts / notifications
def test_watchlist_is_idempotent(client, user_headers):
    pid = any_property_ids(1)[0]
    for _ in range(2):
        assert client.post(f"{API}/watchlist", json={"item_type": "property", "item_id": pid}, headers=user_headers).status_code == 201
    ids = client.get(f"{API}/watchlist/ids", headers=user_headers).json()
    assert ids.count({"item_type": "property", "item_id": pid}) == 1
    assert client.delete(f"{API}/watchlist/property/{pid}", headers=user_headers).status_code == 204


def test_verified_listing_alert_no_duplicates(client, user_headers, admin_headers):
    pid = any_property_ids(1)[0]
    d = client.get(f"{API}/properties/{pid}").json()
    client.post(f"{API}/alerts", json={"alert_type": "new_match", "criteria": {"area_slugs": [d["area"]["slug"]]}}, headers=user_headers)
    client.post(f"{API}/admin/properties/{pid}/verify", json={"status": "pending"}, headers=admin_headers)
    r1 = client.post(f"{API}/admin/properties/{pid}/verify", json={"status": "verified"}, headers=admin_headers)
    assert r1.json()["alerts_sent"] >= 1
    client.post(f"{API}/admin/properties/{pid}/verify", json={"status": "pending"}, headers=admin_headers)
    client.post(f"{API}/admin/properties/{pid}/verify", json={"status": "verified"}, headers=admin_headers)
    notes = client.get(f"{API}/notifications", headers=user_headers).json()["items"]
    assert len([n for n in notes if n["data"].get("property_id") == pid]) == 1


def test_alert_criteria_whitelist(client, user_headers):
    r = client.post(f"{API}/alerts", json={"alert_type": "new_match", "criteria": {"$where": "1"}}, headers=user_headers)
    assert r.status_code == 422


# ---------------------------------------------------------------- portfolio & IDOR
def test_portfolio_actuals_vs_estimates_and_isolation(client, user_headers):
    p = client.post(f"{API}/portfolios", json={"name": "Main"}, headers=user_headers).json()
    h = client.post(f"{API}/portfolios/{p['id']}/holdings", headers=user_headers, json={
        "name": "Marina 1BR", "location": "Dubai Marina", "purchase_price": 1000000, "purchase_date": "2023-01-15",
        "ownership_pct": 50, "acquisition_costs": 60000, "annual_rent": 80000, "annual_service_charges": 12000,
    }).json()
    assert h["recorded"]["acquisition_value"] == "500000.00"
    assert h["recorded"]["net_operating_income"] == "34000.00"     # (80,000 − 12,000) × 50%
    assert h["estimated"]["current_value"] is None
    client.post(f"{API}/portfolios/holdings/{h['id']}/valuations", headers=user_headers,
                json={"value": 1200000, "valued_on": "2024-06-01", "basis": "user_estimate"})
    s = client.get(f"{API}/portfolios/{p['id']}", headers=user_headers).json()
    assert s["estimated"]["portfolio_value"] == "600000.00"
    assert s["recorded"]["capital_invested"] == "530000.00"

    _, other = make_user()
    other_h = login(client, other)
    assert client.get(f"{API}/portfolios/{p['id']}", headers=other_h).status_code == 404
    assert client.get(f"{API}/portfolios/holdings/{h['id']}/performance", headers=other_h).status_code == 404
    assert client.delete(f"{API}/portfolios/holdings/{h['id']}", headers=other_h).status_code == 404
    # free plan: one portfolio only
    assert client.post(f"{API}/portfolios", json={"name": "Second"}, headers=user_headers).status_code == 402
    # reports need Pro
    assert client.get(f"{API}/portfolios/{p['id']}/report", headers=user_headers).status_code == 402


def test_future_purchase_date_rejected(client, user_headers):
    p = client.post(f"{API}/portfolios", json={"name": "P"}, headers=user_headers).json()
    r = client.post(f"{API}/portfolios/{p['id']}/holdings", headers=user_headers, json={
        "name": "X", "location": "Y", "purchase_price": 1, "purchase_date": "2999-01-01"})
    assert r.status_code == 422


# ---------------------------------------------------------------- leads & consent
def test_lead_requires_explicit_consent(client, user_headers):
    pid = any_property_ids(1)[0]
    r = client.post(f"{API}/leads", json={"property_id": pid, "contact_preference": "email",
                                          "consent_to_share_contact": False}, headers=user_headers)
    assert r.status_code == 422
    opts = client.get(f"{API}/properties/{pid}/contact-options").json()
    assert "full name" in opts["shared_fields"]
    r = client.post(f"{API}/leads", json={"property_id": pid, "contact_preference": "email",
                                          "consent_to_share_contact": True}, headers=user_headers)
    assert r.status_code == 201
    consents = client.get(f"{API}/me/consents", headers=user_headers).json()
    assert any(c["consent_type"] == "lead_sharing" and c["granted"] for c in consents)


# ---------------------------------------------------------------- RBAC
def test_rbac(client, user_headers):
    assert client.get(f"{API}/admin/overview", headers=user_headers).status_code == 403
    _, support = make_user(Role.customer_support)
    sh = login(client, support)
    assert client.get(f"{API}/admin/overview", headers=sh).status_code == 200
    assert client.get(f"{API}/admin/support/tickets", headers=sh).status_code == 200
    assert client.put(f"{API}/admin/plans/premium", headers=sh, json={"name": "P", "price_monthly": 1}).status_code == 403
    assert client.get(f"{API}/admin/payments", headers=sh).status_code == 403
    assert client.get(f"{API}/admin/audit-logs", headers=sh).status_code == 403
    _, fin = make_user(Role.finance_manager)
    fh = login(client, fin)
    assert client.get(f"{API}/admin/payments", headers=fh).status_code == 200
    assert client.post(f"{API}/admin/properties/{any_property_ids(1)[0]}/verify", headers=fh,
                       json={"status": "verified"}).status_code == 403


def test_only_super_admin_assigns_roles(client, admin_headers):
    u, _ = make_user()
    _, ops = make_user(Role.operations_admin)
    oh = login(client, ops)
    assert client.patch(f"{API}/admin/users/{u.id}", json={"role": "super_admin"}, headers=oh).status_code == 403
    assert client.patch(f"{API}/admin/users/{u.id}", json={"role": "content_editor"}, headers=admin_headers).status_code == 200
    logs = client.get(f"{API}/admin/audit-logs", params={"entity_type": "user"}, headers=admin_headers).json()
    assert any(entry["action"] == "admin.user.update" for entry in logs)


def test_plan_prices_configurable(client, admin_headers):
    r = client.put(f"{API}/admin/plans/premium", headers=admin_headers, json={
        "name": "Premium", "price_monthly": "59.00", "features": ["x"], "limits": {"ai_questions_per_day": 50,
        "max_compare": 4, "advanced_analysis": True, "advanced_calculator": True}, "sort_order": 1})
    assert r.status_code == 200
    plans = {p["code"]: p for p in client.get(f"{API}/plans").json()}
    assert plans["premium"]["price_monthly"] == "59.00"
    bad = client.put(f"{API}/admin/plans/premium", headers=admin_headers, json={"name": "P", "price_monthly": 1, "limits": {"evil": 1}})
    assert bad.status_code == 422


def test_partner_sees_only_own_leads(client, db):
    from app.models import Broker, VerificationStatus

    b1, b2 = Broker(company_name="B1", verification_status=VerificationStatus.verified), Broker(company_name="B2")
    db.add_all([b1, b2])
    db.commit()
    _, e1 = make_user(Role.broker, broker_id=b1.id)
    _, e2 = make_user(Role.broker, broker_id=b2.id)
    h1, h2 = login(client, e1), login(client, e2)
    area_id = client.get(f"{API}/areas").json()[0]["id"]
    r = client.post(f"{API}/partner/inventory", headers=h1, json={
        "title": "Partner listing", "area_id": area_id, "property_type": "apartment", "bedrooms": 1, "bathrooms": 1,
        "size_sqft": 800, "asking_price": 1200000, "completion_status": "ready"})
    assert r.status_code == 201 and r.json()["verification_status"] == "pending"
    assert any(p["id"] == r.json()["id"] for p in client.get(f"{API}/partner/inventory", headers=h1).json())
    assert not any(p["id"] == r.json()["id"] for p in client.get(f"{API}/partner/inventory", headers=h2).json())
    assert client.put(f"{API}/partner/inventory/{r.json()['id']}", headers=h2, json={
        "title": "Hijack", "area_id": area_id, "property_type": "apartment", "bedrooms": 1, "bathrooms": 1,
        "size_sqft": 800, "asking_price": 1, "completion_status": "ready"}).status_code == 404


def test_admin_import_validates(client, admin_headers):
    src = client.get(f"{API}/admin/data-sources", headers=admin_headers).json()[0]["id"]
    bad = "area_slug,metric,period,value\nnowhere,avg_price_sqft,2024-01-01,100\ndubai-marina,avg_price_sqft,2024-01-15,100\n"
    r = client.post(f"{API}/admin/import/area-metrics", params={"source_id": src, "dry_run": False}, headers=admin_headers,
                    files={"file": ("m.csv", bad, "text/csv")})
    assert r.json()["error_count"] == 2 and r.json()["written"] == 0
    good = "area_slug,metric,period,value\ndubai-marina,transactions,2020-01-01,321\n"
    r = client.post(f"{API}/admin/import/area-metrics", params={"source_id": src, "dry_run": False}, headers=admin_headers,
                    files={"file": ("m.csv", good, "text/csv")})
    assert r.json()["written"] == 1


def test_csv_formula_injection_neutralised():
    assert _csv_safe("=HYPERLINK(\"x\")").startswith("'")
    assert _csv_safe("-12.5") == "-12.5"
    assert _csv_safe("Normal") == "Normal"


def test_account_deletion(client):
    _, email = make_user()
    h = login(client, email)
    assert client.post(f"{API}/me/delete-request", json={"password": "wrong"}, headers=h).status_code == 400
    from tests.conftest import PASSWORD

    assert client.post(f"{API}/me/delete-request", json={"password": PASSWORD}, headers=h).status_code == 200
    assert client.get(f"{API}/me", headers=h).status_code == 401


def test_ops_admin_cannot_relink_partner_org(client):
    u, _ = make_user(Role.broker)
    _, ops = make_user(Role.operations_admin)
    oh = login(client, ops)
    r = client.patch(f"{API}/admin/users/{u.id}", json={"broker_id": "00000000-0000-0000-0000-000000000001"}, headers=oh)
    assert r.status_code == 403


def test_unverified_listing_price_not_labelled_verified(client, db):
    from app.models import Property, VerificationStatus

    p = db.query(Property).filter(Property.verification_status != VerificationStatus.verified, Property.is_active.is_(True),
                                  Property.annual_rent.is_not(None)).first()
    fin = client.get(f"{API}/properties/{p.id}").json()["financials"]
    assert fin["asking_price"]["basis"] == "listing (unverified)"
