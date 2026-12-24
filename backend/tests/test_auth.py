import pytest

from app.core.config import Settings
from tests.conftest import PASSWORD, login, make_user

API = "/api/v1"


def test_register_verify_login_flow(client, otp_outbox):
    email = "newuser@example.com"
    r = client.post(f"{API}/auth/register", json={"full_name": "New User", "email": email, "password": PASSWORD,
                                                   "accept_terms": True, "country": "GB"})
    assert r.status_code == 201
    # cannot log in before verification
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 403
    code = otp_outbox[f"verify_email:{email}"]
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": "000000" if code != "000000" else "111111"}).status_code == 400
    r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    assert r.status_code == 200
    tokens = r.json()
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == email
    assert "password_hash" not in me.text
    # OTP is single-use
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": code}).status_code == 400


def test_register_does_not_reveal_existing_accounts(client, otp_outbox):
    _, email = make_user()
    r = client.post(f"{API}/auth/register", json={"full_name": "X", "email": email, "password": PASSWORD, "accept_terms": True})
    assert r.status_code == 201


@pytest.mark.parametrize("pw", ["short1!A", "alllowercaseletters", "NoDigitsOrSymbols"])
def test_weak_passwords_rejected(client, pw):
    r = client.post(f"{API}/auth/register", json={"full_name": "X", "email": "weak@example.com", "password": pw, "accept_terms": True})
    assert r.status_code == 422


def test_terms_must_be_accepted(client):
    r = client.post(f"{API}/auth/register", json={"full_name": "X", "email": "t@example.com", "password": PASSWORD, "accept_terms": False})
    assert r.status_code == 422


def test_lockout_after_failed_logins(client):
    _, email = make_user()
    for _ in range(5):
        assert client.post(f"{API}/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    # correct password is now refused while locked
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 429


def test_unknown_email_same_error(client):
    r = client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "whatever"})
    assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"


def test_refresh_rotation_and_reuse_detection(client):
    _, email = make_user()
    t1 = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).json()
    t2 = client.post(f"{API}/auth/refresh", json={"refresh_token": t1["refresh_token"]}).json()
    assert "access_token" in t2 and t2["refresh_token"] != t1["refresh_token"]
    # replaying the old token fails and revokes the whole family (including t2)
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t1["refresh_token"]}).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 401


def test_password_reset_revokes_sessions(client, otp_outbox):
    _, email = make_user()
    t = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).json()
    assert client.post(f"{API}/auth/forgot-password", json={"email": email}).status_code == 200
    code = otp_outbox[f"reset_password:{email}"]
    new = "N3w!Password99"
    r = client.post(f"{API}/auth/reset-password", json={"email": email, "code": code, "new_password": new})
    assert r.status_code == 200
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401
    login(client, email, new)


def test_invalid_and_tampered_tokens(client):
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/auth/me", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    import jwt

    forged = jwt.encode({"sub": "00000000-0000-0000-0000-000000000000", "type": "access", "exp": 9999999999},
                        "wrong-key-wrong-key-wrong-key-wrong-key", algorithm="HS256")
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    none_alg = jwt.encode({"sub": "x", "type": "access", "exp": 9999999999}, None, algorithm="none")
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401


def test_deactivated_user_cannot_use_token(client, db):
    from app.models import User

    u, email = make_user()
    headers = login(client, email)
    obj = db.get(User, u.id)
    obj.is_active = False
    db.commit()
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401


def test_production_settings_guardrails():
    with pytest.raises(ValueError):
        Settings(env="production")  # default secret, sqlite, sandbox payments
    with pytest.raises(ValueError):
        Settings(env="production", secret_key="x" * 40, database_url="postgresql+psycopg://u:p@h/db",
                 cors_origins=["*"], payment_provider="disabled", otp_delivery="smtp")
    ok = Settings(env="production", secret_key="x" * 40, database_url="postgresql+psycopg://u:p@h/db",
                  cors_origins=["https://admin.aqariq.ai"], payment_provider="disabled", otp_delivery="smtp")
    assert ok.is_production


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in r.headers


def test_body_size_limit(client):
    r = client.post(f"{API}/auth/login", content=b"x" * 1_100_000, headers={"Content-Type": "application/json"})
    assert r.status_code == 413
