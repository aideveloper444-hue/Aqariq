"""AI assistant tests with a fake Claude client (no network). Verifies grounding plumbing:
tools run against platform data, sources are collected, limits and failures are handled."""

import json
from types import SimpleNamespace

import pytest

from app.services.ai import assistant
from app.services.ai.tools import ToolContext, ToolError
from tests.conftest import any_property_ids

API = "/api/v1"


def _block(**kw):
    return SimpleNamespace(**kw)


def _resp(content, stop):
    return SimpleNamespace(content=content, stop_reason=stop, usage=SimpleNamespace(input_tokens=10, output_tokens=5))


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})
        return self.script.pop(0)


@pytest.fixture
def fake_ai(monkeypatch):
    def install(script):
        fc = FakeClient(script)
        monkeypatch.setattr(assistant, "_get_client", lambda: fc)
        return fc
    return install


def test_tool_loop_collects_sources_and_properties(client, user_headers, fake_ai):
    fc = fake_ai([
        _resp([_block(type="tool_use", id="t1", name="search_properties", input={"max_price": 1500000, "limit": 3})], "tool_use"),
        _resp([_block(type="tool_use", id="t2", name="get_area_insights", input={"area_slug": "dubai-marina"})], "tool_use"),
        _resp([_block(type="text", text="Here are three options under AED 1.5M (demo data).")], "end_turn"),
    ])
    r = client.post(f"{API}/ai/chat", json={"message": "Find properties under 1.5M"}, headers=user_headers)
    assert r.status_code == 200, r.text
    msg = r.json()["message"]
    assert msg["content"].startswith("Here are")
    assert msg["sources"] and any(s["is_demo"] for s in msg["sources"])
    assert 1 <= len(msg["properties"]) <= 3
    # the second request must include the tool_result for t1
    second = fc.calls[1]["messages"]
    assert second[-1]["content"][0]["tool_use_id"] == "t1"
    assert fc.calls[0]["thinking"] == {"type": "adaptive"}
    assert fc.calls[0]["model"] == "claude-opus-5-5"
    # conversation is persisted
    sid = r.json()["session_id"]
    hist = client.get(f"{API}/ai/sessions/{sid}", headers=user_headers).json()
    assert [m["role"] for m in hist["messages"]] == ["user", "assistant"]


def test_tool_errors_are_returned_to_model(client, user_headers, fake_ai):
    fc = fake_ai([
        _resp([_block(type="tool_use", id="t1", name="get_area_insights", input={"area_slug": "atlantis"})], "tool_use"),
        _resp([_block(type="text", text="The platform has no data for that area.")], "end_turn"),
    ])
    r = client.post(f"{API}/ai/chat", json={"message": "Tell me about Atlantis"}, headers=user_headers)
    assert r.status_code == 200
    tr = fc.calls[1]["messages"][-1]["content"][0]
    assert tr["is_error"] is True and "Unknown area" in tr["content"]


def test_refusal_handled(client, user_headers, fake_ai):
    fake_ai([_resp([], "refusal")])
    r = client.post(f"{API}/ai/chat", json={"message": "something off-topic"}, headers=user_headers)
    assert r.json()["message"]["status"] == "refused"


def test_ai_not_configured_returns_503(client, user_headers):
    from datetime import UTC, datetime

    from app.core.db import SessionLocal
    from app.models import UsageCounter

    def used() -> int:
        with SessionLocal() as db:
            return sum(c.count for c in db.query(UsageCounter).filter_by(metric="ai_questions",
                                                                        day=datetime.now(UTC).date()))

    before = used()
    r = client.post(f"{API}/ai/chat", json={"message": "hi"}, headers=user_headers)
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "ai_unavailable"
    assert used() == before  # a failed answer must not use up the daily quota


def test_daily_ai_limit_enforced(client, user_headers, fake_ai):
    fake_ai([_resp([_block(type="text", text="ok")], "end_turn") for _ in range(10)])
    codes = [client.post(f"{API}/ai/chat", json={"message": f"q{i}"}, headers=user_headers).status_code for i in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 402


def test_cannot_post_to_another_users_session(client, user_headers, fake_ai):
    from tests.conftest import login, make_user

    fake_ai([_resp([_block(type="text", text="ok")], "end_turn")])
    sid = client.post(f"{API}/ai/chat", json={"message": "q"}, headers=user_headers).json()["session_id"]
    _, other = make_user()
    oh = login(client, other)
    assert client.post(f"{API}/ai/chat", json={"message": "q", "session_id": sid}, headers=oh).status_code == 404
    assert client.get(f"{API}/ai/sessions/{sid}", headers=oh).status_code == 404


def test_calculator_tool_uses_engine(db):
    ctx = ToolContext(db)
    out = json.loads(ctx.run("calculate_investment", {"purchase_price": 1000000, "expected_annual_rent": 70000,
                                                      "vacancy_pct": 5, "service_charges_annual": 15000}))
    assert out["gross_rental_yield_pct"] == "7.00"
    assert out["net_rental_yield_pct"] == "4.86"
    assert "formulas" in out


def test_tools_validate_input(db):
    ctx = ToolContext(db)
    with pytest.raises(ToolError):
        ctx.run("search_properties", {"limit": 500})
    with pytest.raises(ToolError):
        ctx.run("drop_tables", {})
    with pytest.raises(ToolError):
        ctx.run("get_property_details", {"property_id": "not-a-uuid"})


def test_property_details_tool_includes_score(db):
    ctx = ToolContext(db)
    out = json.loads(ctx.run("get_property_details", {"property_id": any_property_ids(1)[0]}))
    s = out["investment_score"]
    assert s["confidence_level"] == "low"  # demo data is capped
    assert "rule" in s["components"]["price_competitiveness"]
    assert ctx.sources


def test_history_alternates_roles():
    rows = [SimpleNamespace(role="user", content="a", status="ok"), SimpleNamespace(role="user", content="b", status="ok"),
            SimpleNamespace(role="assistant", content="c", status="ok"), SimpleNamespace(role="assistant", content="err", status="error")]
    h = assistant.history_from_messages(rows)
    assert [m["role"] for m in h] == ["user", "assistant"]
    assert h[0]["content"] == "b"
