import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["AQARIQ_ENV"] = "test"
os.environ["AQARIQ_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["AQARIQ_SECRET_KEY"] = "test-secret-key-test-secret-key-test-secret-key"
os.environ.pop("AQARIQ_ANTHROPIC_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User, UserPreference  # noqa: E402
from app.seed import seed_demo, seed_plans  # noqa: E402
from app.services import auth as auth_svc  # noqa: E402

PASSWORD = "Str0ng!Passw0rd"


@pytest.fixture(scope="session", autouse=True)
def _db():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_plans(db)
        seed_demo(db)
    yield
    engine.dispose()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def otp_outbox(monkeypatch):
    box: dict[str, str] = {}
    monkeypatch.setattr(auth_svc, "deliver_otp", lambda email, code, purpose: box.__setitem__(f"{purpose}:{email}", code))
    return box


_counter = {"n": 0}


def make_user(role: Role = Role.user, **kw) -> tuple[User, str]:
    _counter["n"] += 1
    email = f"user{_counter['n']}_{role.value}@example.com"
    with SessionLocal() as db:
        u = User(email=email, full_name="Test User", password_hash=hash_password(PASSWORD), role=role,
                 email_verified=True, **kw)
        u.preferences = UserPreference(objectives=[], locations=[], notification_prefs={})
        db.add(u)
        db.commit()
        db.refresh(u)
        return u, email


def login(client, email: str, password: str = PASSWORD) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def user_headers(client):
    _, email = make_user()
    return login(client, email)


@pytest.fixture
def admin_headers(client):
    _, email = make_user(Role.super_admin)
    return login(client, email)


def any_property_ids(n: int = 2) -> list[str]:
    from app.models import Property

    with SessionLocal() as db:
        return [str(i) for i in db.scalars(select(Property.id).where(Property.is_active.is_(True)).limit(n)).all()]


def upgrade(client, headers, plan: str = "premium"):
    r = client.post("/api/v1/subscription/checkout", json={"plan": plan}, headers=headers)
    assert r.status_code == 200, r.text
