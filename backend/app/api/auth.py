from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DB, CurrentUser, client_ip
from app.core.ratelimit import limiter
from app.core.security import hash_password, password_needs_rehash, utcnow, verify_password
from app.models import ConsentRecord, User, UserPreference
from app.schemas import (
    ChangePasswordIn,
    EmailIn,
    LoginIn,
    OtpVerifyIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
)
from app.services import auth as auth_svc

router = APIRouter(prefix="/auth", tags=["auth"])
_s = get_settings()

_GENERIC_SENT = {"detail": "If the account exists, a code has been sent."}


def _find_user(db, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


@router.post("/register", status_code=201)
@limiter.limit(_s.rate_limit_auth)
def register(request: Request, body: RegisterIn, db: DB) -> dict:
    email = body.email.lower()
    existing = _find_user(db, email)
    if existing is not None:
        # Do not reveal account existence; re-send verification if unverified.
        if not existing.email_verified:
            code = auth_svc.create_otp(db, existing, "verify_email")
            db.commit()
            auth_svc.deliver_otp(existing.email, code, "verify_email")
        return {"detail": "Check your email for a verification code."}
    user = User(
        email=email,
        full_name=body.full_name,
        phone_country_code=body.phone_country_code,
        phone=body.phone,
        password_hash=hash_password(body.password),
    )
    user.preferences = UserPreference(country=body.country, objectives=[], locations=[], notification_prefs={})
    db.add(user)
    db.flush()
    ip = client_ip(request)
    db.add(ConsentRecord(user_id=user.id, consent_type="terms_privacy", granted=True, ip_address=ip))
    db.add(ConsentRecord(user_id=user.id, consent_type="marketing", granted=body.marketing_opt_in, ip_address=ip))
    code = auth_svc.create_otp(db, user, "verify_email")
    audit(db, user.id, "user.register", "user", user.id, ip=ip)
    db.commit()
    auth_svc.deliver_otp(user.email, code, "verify_email")
    return {"detail": "Check your email for a verification code."}


@router.post("/verify-email", response_model=TokenOut)
@limiter.limit(_s.rate_limit_auth)
def verify_email(request: Request, body: OtpVerifyIn, db: DB) -> dict:
    user = _find_user(db, body.email)
    if user is None or not auth_svc.verify_otp(db, user, "verify_email", body.code):
        db.commit()  # persist attempt counter
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")
    user.email_verified = True
    user.last_login_at = utcnow()
    tokens = auth_svc.issue_tokens(db, user, user_agent=request.headers.get("user-agent"))
    audit(db, user.id, "user.verify_email", "user", user.id, ip=client_ip(request))
    db.commit()
    return tokens


@router.post("/resend-code")
@limiter.limit("3/minute")
def resend_code(request: Request, body: EmailIn, db: DB) -> dict:
    user = _find_user(db, body.email)
    if user is not None and not user.email_verified:
        code = auth_svc.create_otp(db, user, "verify_email")
        db.commit()
        auth_svc.deliver_otp(user.email, code, "verify_email")
    return _GENERIC_SENT


@router.post("/login", response_model=TokenOut)
@limiter.limit(_s.rate_limit_auth)
def login(request: Request, body: LoginIn, db: DB) -> dict:
    user = _find_user(db, body.email)
    now = utcnow()
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if user is not None and user.locked_until and user.locked_until > now:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Account temporarily locked. Try again later.")
    if not verify_password(body.password, user.password_hash if user else None):
        if user is not None:
            user.failed_logins += 1
            if user.failed_logins >= _s.max_failed_logins:
                user.locked_until = now + timedelta(minutes=_s.lockout_minutes)
                user.failed_logins = 0
                audit(db, user.id, "user.locked", "user", user.id, ip=client_ip(request))
            db.commit()
        raise invalid
    if not user.is_active:
        raise invalid
    if not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "email_unverified", "message": "Verify your email first."})
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    tokens = auth_svc.issue_tokens(db, user, user_agent=request.headers.get("user-agent"))
    audit(db, user.id, "user.login", "user", user.id, ip=client_ip(request))
    db.commit()
    return tokens


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("30/minute")
def refresh(request: Request, body: RefreshIn, db: DB) -> dict:
    tokens = auth_svc.rotate_refresh(db, body.refresh_token, request.headers.get("user-agent"))
    db.commit()
    if tokens is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return tokens


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: DB) -> None:
    auth_svc.revoke_token(db, body.refresh_token)
    db.commit()


@router.post("/forgot-password")
@limiter.limit("3/minute")
def forgot_password(request: Request, body: EmailIn, db: DB) -> dict:
    user = _find_user(db, body.email)
    if user is not None and user.is_active:
        code = auth_svc.create_otp(db, user, "reset_password")
        db.commit()
        auth_svc.deliver_otp(user.email, code, "reset_password")
    return _GENERIC_SENT


@router.post("/reset-password")
@limiter.limit(_s.rate_limit_auth)
def reset_password(request: Request, body: ResetPasswordIn, db: DB) -> dict:
    user = _find_user(db, body.email)
    if user is None or not auth_svc.verify_otp(db, user, "reset_password", body.code):
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")
    user.password_hash = hash_password(body.new_password)
    user.failed_logins = 0
    user.locked_until = None
    user.email_verified = True  # possession of the inbox is proven
    auth_svc.revoke_all_for_user(db, user.id)
    audit(db, user.id, "user.reset_password", "user", user.id, ip=client_ip(request))
    db.commit()
    return {"detail": "Password updated. Please sign in."}


@router.post("/change-password")
@limiter.limit(_s.rate_limit_auth)
def change_password(request: Request, body: ChangePasswordIn, user: CurrentUser, db: DB) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    auth_svc.revoke_all_for_user(db, user.id)
    audit(db, user.id, "user.change_password", "user", user.id, ip=client_ip(request))
    db.commit()
    return {"detail": "Password changed. Other sessions have been signed out."}


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
