"""Token issuance with refresh-token rotation and reuse detection, plus OTP handling."""

from __future__ import annotations

import logging
import smtplib
import uuid
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_token,
    new_opaque_token,
    new_otp_code,
    utcnow,
)
from app.models import OtpCode, RefreshToken, User

log = logging.getLogger("aqariq.auth")


def issue_tokens(db: Session, user: User, family_id: uuid.UUID | None = None, user_agent: str | None = None) -> dict:
    s = get_settings()
    raw = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            family_id=family_id or uuid.uuid4(),
            expires_at=utcnow() + timedelta(days=s.refresh_token_days),
            user_agent=(user_agent or "")[:200] or None,
        )
    )
    return {
        "access_token": create_access_token(user.id, user.role.value),
        "refresh_token": raw,
        "token_type": "bearer",  # nosec B105
        "expires_in": s.access_token_minutes * 60,
    }


def rotate_refresh(db: Session, raw: str, user_agent: str | None = None) -> dict | None:
    """Exchange a refresh token. Re-use of a revoked token revokes the whole family (theft signal)."""
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if token is None:
        return None
    now = utcnow()
    if token.revoked_at is not None:
        revoke_family(db, token.family_id)
        log.warning("refresh token reuse detected for user %s", token.user_id)
        return None
    if token.expires_at <= now:
        return None
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        return None
    token.revoked_at = now
    return issue_tokens(db, user, family_id=token.family_id, user_agent=user_agent)


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def revoke_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def revoke_token(db: Session, raw: str) -> None:
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if token is not None and token.revoked_at is None:
        token.revoked_at = utcnow()


# ---------------------------------------------------------------- OTP
def create_otp(db: Session, user: User, purpose: str) -> str:
    s = get_settings()
    # Invalidate earlier unused codes for the same purpose.
    db.execute(
        update(OtpCode)
        .where(OtpCode.user_id == user.id, OtpCode.purpose == purpose, OtpCode.consumed_at.is_(None))
        .values(consumed_at=utcnow())
    )
    code = new_otp_code()
    db.add(
        OtpCode(
            user_id=user.id,
            purpose=purpose,
            code_hash=hash_token(f"{purpose}:{code}"),
            expires_at=utcnow() + timedelta(minutes=s.otp_ttl_minutes),
        )
    )
    return code


def verify_otp(db: Session, user: User, purpose: str, code: str) -> bool:
    s = get_settings()
    otp = db.scalar(
        select(OtpCode)
        .where(OtpCode.user_id == user.id, OtpCode.purpose == purpose, OtpCode.consumed_at.is_(None))
        .order_by(OtpCode.created_at.desc())
        .limit(1)
    )
    if otp is None or otp.expires_at <= utcnow() or otp.attempts >= s.otp_max_attempts:
        return False
    otp.attempts += 1
    if otp.code_hash != hash_token(f"{purpose}:{code}"):
        return False
    otp.consumed_at = utcnow()
    return True


def deliver_otp(email: str, code: str, purpose: str) -> None:
    s = get_settings()
    subject = "Your Aqariq verification code" if purpose == "verify_email" else "Your Aqariq password reset code"
    if s.otp_delivery == "console":
        # Development only (blocked in production by Settings validation).
        log.warning("DEV OTP for %s (%s): %s", email, purpose, code)
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = s.smtp_from
    msg["To"] = email
    msg.set_content(
        f"Your code is {code}. It expires in {s.otp_ttl_minutes} minutes.\n"
        "If you did not request this, you can ignore this email."
    )
    try:
        with smtplib.SMTP(s.smtp_host or "localhost", s.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password or "")
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError):
        log.exception("failed to send OTP email")
