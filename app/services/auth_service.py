"""Authentication, verification, MFA, token rotation, reuse detection, and revocation."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import UserRole, can_manage_target_role
from app.core.security import (
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    decode_jwt_token,
    decrypt_field,
    encrypt_field,
    generate_backup_codes,
    generate_numeric_otp,
    generate_secure_token,
    generate_totp_secret,
    get_totp_provisioning_uri,
    hash_password,
    hash_token_hmac,
    mask_email,
    mask_phone,
    verify_password,
    verify_token_hmac,
    verify_totp_code,
)
from app.db.base import utcnow
from app.db.models.notification import NotificationChannel
from app.db.models.user import (
    RefreshToken,
    RevokedToken,
    User,
    UserSession,
    VerificationToken,
)
from app.schemas.auth import (
    CitizenRegisterRequest,
    OfficerCreateRequest,
    OTPSendRequest,
    OTPSendResponse,
    OTPVerifyRequest,
    OTPVerifyResponse,
    TokenResponse,
    UserOut,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import dispatch_notification


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def register_citizen(
    db: Session,
    payload: CitizenRegisterRequest,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[User, str]:
    """Register a citizen user and issue an email verification token."""
    existing = db.execute(
        select(User).where((User.email == payload.email.lower()) | (User.phone == payload.phone))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or phone already exists",
        )

    user = User(
        email=payload.email.lower(),
        phone=payload.phone,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.CITIZEN.value,
        preferred_language=payload.preferred_language,
        is_active=True,
        is_email_verified=False,
        is_phone_verified=False,
    )
    db.add(user)
    db.flush()

    raw_token = issue_verification_token(db, user=user, target=user.email, purpose="email_verify")
    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        details={"role": user.role},
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    db.refresh(user)
    return user, raw_token


def create_official_user(
    db: Session,
    payload: OfficerCreateRequest,
    *,
    actor: User,
    ip_address: str | None = None,
) -> User:
    """Create an officer/admin user within the actor's government-level authority."""
    if not can_manage_target_role(actor.role, payload.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Government tier for {actor.role} cannot provision role {payload.role.value}",
        )

    jurisdiction_id = payload.jurisdiction_id
    if actor.role != UserRole.SUPER_ADMIN.value:
        from app.services.gis_service import get_descendant_jurisdiction_ids

        if actor.role == UserRole.DISTRICT_COLLECTOR.value and not actor.jurisdiction_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="District Collector requires an assigned district jurisdiction",
            )
        if actor.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, actor.jurisdiction_id)
            if jurisdiction_id is None:
                jurisdiction_id = actor.jurisdiction_id
            elif jurisdiction_id not in allowed_jurs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Administrator cannot assign officers outside their jurisdiction",
                )

    existing = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    if payload.employee_code:
        dup_emp = db.execute(
            select(User).where(User.employee_code == payload.employee_code)
        ).scalar_one_or_none()
        if dup_emp is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Employee code already exists"
            )

    user = User(
        email=payload.email.lower(),
        phone=payload.phone,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        department_id=payload.department_id,
        jurisdiction_id=jurisdiction_id,
        employee_code=payload.employee_code,
        designation=payload.designation,
        preferred_language=payload.preferred_language,
        is_active=True,
        is_email_verified=True,
        is_phone_verified=bool(payload.phone),
    )
    db.add(user)
    db.flush()

    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="OFFICIAL_USER_CREATED",
        resource_type="user",
        resource_id=str(user.id),
        details={
            "role": user.role,
            "department_id": str(user.department_id) if user.department_id else None,
            "jurisdiction_id": str(user.jurisdiction_id) if user.jurisdiction_id else None,
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def issue_verification_token(db: Session, *, user: User | None, target: str, purpose: str) -> str:
    """Generate and persist a hashed email verification / phone OTP / password reset token."""
    settings = get_settings()
    normalized_target = target.strip().lower() if purpose != "phone_otp" else target.strip()

    # Invalidate prior unconsumed tokens for same target & purpose
    prior_tokens = (
        db.execute(
            select(VerificationToken).where(
                VerificationToken.target == normalized_target,
                VerificationToken.purpose == purpose,
                VerificationToken.is_consumed.is_(False),
            )
        )
        .scalars()
        .all()
    )
    for tok in prior_tokens:
        tok.is_consumed = True

    if purpose == "phone_otp":
        raw_token = generate_numeric_otp(6)
        expires_at = utcnow() + timedelta(minutes=settings.otp_expire_minutes)
    else:
        raw_token = generate_secure_token(24)
        expires_at = utcnow() + timedelta(hours=24 if purpose == "email_verify" else 1)

    record = VerificationToken(
        user_id=user.id if user else None,
        purpose=purpose,
        target=normalized_target,
        token_hash=hash_token_hmac(raw_token, context=f"{purpose}:{normalized_target}"),
        max_attempts=settings.otp_max_attempts,
        expires_at=expires_at,
    )
    db.add(record)
    db.flush()

    if purpose == "phone_otp":
        dispatch_notification(
            db,
            user_id=user.id if user else None,
            complaint_id=None,
            channel=NotificationChannel.SMS,
            subject="CivicPulse AP Verification OTP",
            body=(
                f"Your CivicPulse AI verification OTP is {raw_token}. "
                f"Valid for {settings.otp_expire_minutes} minutes."
            ),
            recipient_address=normalized_target,
        )
    elif purpose == "email_verify":
        dispatch_notification(
            db,
            user_id=user.id if user else None,
            complaint_id=None,
            channel=NotificationChannel.EMAIL,
            subject="Verify your CivicPulse AI account",
            body=f"Use this verification token to verify your email: {raw_token}",
            recipient_address=normalized_target,
        )
    elif purpose == "password_reset":
        dispatch_notification(
            db,
            user_id=user.id if user else None,
            complaint_id=None,
            channel=NotificationChannel.EMAIL,
            subject="CivicPulse AI Password Reset",
            body=f"Use this one-time password reset token (valid 1 hour): {raw_token}",
            recipient_address=normalized_target,
        )

    return raw_token


def confirm_verification(db: Session, *, target: str, purpose: str, raw_token: str) -> User:
    normalized_target = target.strip().lower() if purpose != "phone_otp" else target.strip()
    record = db.execute(
        select(VerificationToken)
        .where(
            VerificationToken.target == normalized_target,
            VerificationToken.purpose == purpose,
            VerificationToken.is_consumed.is_(False),
        )
        .order_by(VerificationToken.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification token"
        )
    if _ensure_aware(record.expires_at) < utcnow():
        record.is_consumed = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Verification token has expired"
        )
    if record.attempts >= record.max_attempts:
        record.is_consumed = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum verification attempts exceeded",
        )

    if not verify_token_hmac(
        raw_token.strip(), record.token_hash, context=f"{purpose}:{normalized_target}"
    ):
        record.attempts += 1
        if record.attempts >= record.max_attempts:
            record.is_consumed = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum verification attempts exceeded. Please request a new token.",
            )
        remaining = record.max_attempts - record.attempts
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid verification token ({remaining} attempt(s) remaining)",
        )

    record.is_consumed = True
    record.consumed_at = utcnow()

    if not record.user_id:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Associated user not found"
        )

    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Associated user not found"
        )

    if purpose == "email_verify":
        user.is_email_verified = True
    elif purpose == "phone_otp":
        user.is_phone_verified = True

    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action=f"VERIFICATION_CONFIRMED_{purpose.upper()}",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()
    db.refresh(user)
    return user


def _issue_session_tokens(
    db: Session,
    user: User,
    *,
    session: UserSession,
    mfa_verified: bool,
) -> TokenResponse:
    settings = get_settings()
    family_id = str(uuid.uuid4())
    access_token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role,
        department_id=str(user.department_id) if user.department_id else None,
        jurisdiction_id=str(user.jurisdiction_id) if user.jurisdiction_id else None,
        mfa_verified=mfa_verified,
        session_id=str(session.id),
    )
    refresh_token, refresh_jti, refresh_exp = create_refresh_token(
        subject=str(user.id),
        family_id=family_id,
        session_id=str(session.id),
    )
    db.add(
        RefreshToken(
            user_id=user.id,
            session_id=session.id,
            jti=refresh_jti,
            family_id=family_id,
            expires_at=refresh_exp,
        )
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
        mfa_required=False,
        user=UserOut.model_validate(user),
    )


def _verify_user_mfa_code(user: User, code: str) -> bool:
    if not user.mfa_secret_encrypted:
        return False
    secret = decrypt_field(user.mfa_secret_encrypted)
    if verify_totp_code(secret, code):
        return True
    # Check backup codes
    if user.mfa_backup_codes_json:
        hashed_codes: list[str] = json.loads(user.mfa_backup_codes_json)
        normalized = code.strip().upper()
        for idx, digest in enumerate(hashed_codes):
            if verify_token_hmac(normalized, digest, context="mfa_backup"):
                hashed_codes.pop(idx)
                user.mfa_backup_codes_json = json.dumps(hashed_codes)
                return True
    return False


def _create_login_response(
    db: Session,
    *,
    user: User,
    now: datetime,
    expected_role: UserRole | None = None,
    totp_code: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    auth_method: str = "password",
) -> TokenResponse:
    settings = get_settings()
    if expected_role is not None and user.role != expected_role.value:
        record_audit_event(
            db,
            actor_id=user.id,
            actor_role=user.role,
            action="AUTH_ROLE_MISMATCH",
            resource_type="user",
            resource_id=str(user.id),
            details={"expected_role": expected_role.value, "actual_role": user.role},
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Role mismatch: account belongs to {user.role}, "
                f"not selected login role {expected_role.value}"
            ),
        )

    session = UserSession(
        user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
        mfa_verified=False,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    db.flush()

    if user.mfa_enabled:
        if totp_code:
            if not _verify_user_mfa_code(user, totp_code):
                record_audit_event(
                    db,
                    actor_id=user.id,
                    actor_role=user.role,
                    action="AUTH_MFA_FAILED",
                    resource_type="user",
                    resource_id=str(user.id),
                    ip_address=ip_address,
                )
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code"
                )
            session.mfa_verified = True
        else:
            challenge = create_mfa_challenge_token(str(user.id), str(session.id))
            db.commit()
            return TokenResponse(mfa_required=True, mfa_challenge_token=challenge)

    user.last_login_at = now
    response = _issue_session_tokens(db, user, session=session, mfa_verified=session.mfa_verified)
    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="session",
        resource_id=str(session.id),
        details={"mfa_verified": session.mfa_verified, "auth_method": auth_method},
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return response


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    expected_role: UserRole | None = None,
    totp_code: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    settings = get_settings()
    user = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
    now = utcnow()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    locked_until = _ensure_aware(user.locked_until)
    if locked_until and locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account temporarily locked due to repeated failed login attempts",
        )

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.login_max_failed_attempts:
            user.locked_until = now + timedelta(minutes=settings.account_lockout_minutes)
            record_audit_event(
                db,
                actor_id=user.id,
                actor_role=user.role,
                action="AUTH_ACCOUNT_LOCKED",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
            )
        else:
            record_audit_event(
                db,
                actor_id=user.id,
                actor_role=user.role,
                action="AUTH_LOGIN_FAILED",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    return _create_login_response(
        db,
        user=user,
        now=now,
        expected_role=expected_role,
        totp_code=totp_code,
        ip_address=ip_address,
        user_agent=user_agent,
        auth_method="password",
    )


def _normalize_otp_target(target: str, channel: str | None) -> tuple[str, str]:
    raw = target.strip()
    if "@" in raw:
        if channel == "sms":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="SMS channel requires a valid mobile number",
            )
        local, _, domain = raw.partition("@")
        if not local or "." not in domain:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Enter a valid email address",
            )
        return raw.lower(), "email"

    if channel == "email":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Email channel requires a valid email address",
        )
    compact = re.sub(r"[\s\-()]+", "", raw)
    if not re.fullmatch(r"\+?[0-9]{10,15}", compact):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Enter a valid 10-to-15 digit mobile number or email address",
        )
    if len(compact) == 10 and not compact.startswith("+"):
        compact = f"+91{compact}"
    return compact, "sms"


def _find_user_by_otp_target(db: Session, *, target: str, channel: str) -> User | None:
    if channel == "email":
        return db.execute(select(User).where(User.email == target.lower())).scalar_one_or_none()
    digits = target.lstrip("+")
    candidates = {target, digits, f"+{digits}", f"+91{digits}"}
    if digits.startswith("91") and len(digits) == 12:
        candidates.add(digits[2:])
    return db.execute(select(User).where(User.phone.in_(candidates))).scalar_one_or_none()


def send_otp(
    db: Session,
    *,
    payload: OTPSendRequest,
    ip_address: str | None = None,
) -> OTPSendResponse:
    """Send or resend a 6-digit OTP over SMS or Email for sign-in or contact verification."""
    settings = get_settings()
    normalized_target, resolved_channel = _normalize_otp_target(payload.target, payload.channel)
    otp_purpose = f"otp_{payload.purpose}"
    cooldown_sec = 30
    expires_in = settings.otp_expire_minutes * 60
    masked = (
        mask_email(normalized_target)
        if resolved_channel == "email"
        else mask_phone(normalized_target)
    ) or "******"

    if payload.resend:
        latest = db.execute(
            select(VerificationToken)
            .where(
                VerificationToken.target == normalized_target,
                VerificationToken.purpose == otp_purpose,
                VerificationToken.is_consumed.is_(False),
            )
            .order_by(VerificationToken.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest:
            elapsed = (utcnow() - _ensure_aware(latest.created_at)).total_seconds()
            if elapsed < cooldown_sec:
                wait = max(1, int(cooldown_sec - elapsed))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Please wait {wait}s before resending OTP.",
                )

    user = _find_user_by_otp_target(db, target=normalized_target, channel=resolved_channel)
    if payload.purpose == "login" and (user is None or not user.is_active):
        return OTPSendResponse(
            sent=True,
            purpose=payload.purpose,
            channel=resolved_channel,
            target_masked=masked,
            expires_in_seconds=expires_in,
            expires_at=utcnow() + timedelta(seconds=expires_in),
            resend_cooldown_seconds=cooldown_sec,
            max_attempts=settings.otp_max_attempts,
            message="If an active account matches that target, a 6-digit OTP has been sent.",
            sandbox_otp=None,
        )

    prior_tokens = (
        db.execute(
            select(VerificationToken).where(
                VerificationToken.target == normalized_target,
                VerificationToken.purpose == otp_purpose,
                VerificationToken.is_consumed.is_(False),
            )
        )
        .scalars()
        .all()
    )
    for tok in prior_tokens:
        tok.is_consumed = True

    raw_otp = generate_numeric_otp(6)
    now = utcnow()
    expires_at = now + timedelta(seconds=expires_in)
    record = VerificationToken(
        user_id=user.id if user else None,
        purpose=otp_purpose,
        target=normalized_target,
        token_hash=hash_token_hmac(raw_otp, context=f"{otp_purpose}:{normalized_target}"),
        max_attempts=settings.otp_max_attempts,
        expires_at=expires_at,
    )
    db.add(record)
    db.flush()

    notif_channel = (
        NotificationChannel.EMAIL if resolved_channel == "email" else NotificationChannel.SMS
    )
    dispatch_notification(
        db,
        user_id=user.id if user else None,
        complaint_id=None,
        channel=notif_channel,
        subject="CivicPulse AP One-Time Password (OTP)",
        body=(
            f"Your CivicPulse AI {payload.purpose.replace('_', ' ')} OTP is {raw_otp}. "
            f"Valid for {settings.otp_expire_minutes} minutes."
        ),
        recipient_address=normalized_target,
    )
    record_audit_event(
        db,
        actor_id=user.id if user else None,
        actor_role=user.role if user else "PUBLIC",
        action="OTP_SENT",
        resource_type="verification",
        resource_id=masked,
        details={"purpose": payload.purpose, "channel": resolved_channel},
        ip_address=ip_address,
    )
    db.commit()

    active_provider = (
        settings.email_provider if resolved_channel == "email" else settings.sms_provider
    )
    sandbox_otp = (
        raw_otp if (settings.app_env != "production" and active_provider == "sandbox") else None
    )
    return OTPSendResponse(
        sent=True,
        purpose=payload.purpose,
        channel=resolved_channel,
        target_masked=masked,
        expires_in_seconds=expires_in,
        expires_at=expires_at,
        resend_cooldown_seconds=cooldown_sec,
        max_attempts=settings.otp_max_attempts,
        message=f"A 6-digit OTP has been sent to {masked}.",
        sandbox_otp=sandbox_otp,
    )


def verify_otp_code(
    db: Session,
    *,
    payload: OTPVerifyRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> OTPVerifyResponse:
    """Verify a 6-digit OTP and optionally complete user sign-in."""
    normalized_target, resolved_channel = _normalize_otp_target(payload.target, None)
    otp_purpose = f"otp_{payload.purpose}"
    masked = (
        mask_email(normalized_target)
        if resolved_channel == "email"
        else mask_phone(normalized_target)
    ) or "******"

    record = db.execute(
        select(VerificationToken)
        .where(
            VerificationToken.target == normalized_target,
            VerificationToken.purpose == otp_purpose,
            VerificationToken.is_consumed.is_(False),
        )
        .order_by(VerificationToken.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OTP"
        )
    now = utcnow()
    if _ensure_aware(record.expires_at) < now:
        record.is_consumed = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP has expired")
    if record.attempts >= record.max_attempts:
        record.is_consumed = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded",
        )

    if not verify_token_hmac(
        payload.otp.strip(), record.token_hash, context=f"{otp_purpose}:{normalized_target}"
    ):
        record.attempts += 1
        if record.attempts >= record.max_attempts:
            record.is_consumed = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP verification attempts exceeded. Please request a new OTP.",
            )
        remaining = record.max_attempts - record.attempts
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP ({remaining} attempt(s) remaining)",
        )

    record.is_consumed = True
    record.consumed_at = now

    user = db.get(User, record.user_id) if record.user_id else None
    if user is None:
        user = _find_user_by_otp_target(db, target=normalized_target, channel=resolved_channel)

    if user is not None:
        if resolved_channel == "email":
            user.is_email_verified = True
        else:
            user.is_phone_verified = True

    if payload.purpose == "login":
        if user is None:
            db.commit()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
        if not user.is_active:
            db.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")
        locked_until = _ensure_aware(user.locked_until)
        if locked_until and locked_until > now:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Account temporarily locked due to repeated failed login attempts",
            )
        user.failed_login_attempts = 0
        user.locked_until = None
        token_response = _create_login_response(
            db,
            user=user,
            now=now,
            expected_role=payload.expected_role,
            totp_code=payload.totp_code,
            ip_address=ip_address,
            user_agent=user_agent,
            auth_method="otp",
        )
        return OTPVerifyResponse(
            verified=True,
            purpose=payload.purpose,
            channel=resolved_channel,
            target_masked=masked,
            message=(
                "MFA verification required to finish login."
                if token_response.mfa_required
                else f"OTP verified and signed in as {user.full_name}."
            ),
            user=UserOut.model_validate(user),
            token_response=token_response,
        )

    record_audit_event(
        db,
        actor_id=user.id if user else None,
        actor_role=user.role if user else "PUBLIC",
        action="OTP_VERIFIED",
        resource_type="verification",
        resource_id=masked,
        details={"purpose": payload.purpose, "channel": resolved_channel},
        ip_address=ip_address,
    )
    db.commit()
    if user is not None:
        db.refresh(user)
    return OTPVerifyResponse(
        verified=True,
        purpose=payload.purpose,
        channel=resolved_channel,
        target_masked=masked,
        message=f"OTP verified successfully for {masked}.",
        user=UserOut.model_validate(user) if user else None,
        token_response=None,
    )


def complete_mfa_challenge(
    db: Session, *, challenge_token: str, code: str, ip_address: str | None = None
) -> TokenResponse:
    try:
        payload = decode_jwt_token(challenge_token, expected_type="mfa_challenge")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired MFA challenge"
        ) from exc

    user = db.get(User, uuid.UUID(payload["sub"]))
    session = db.get(UserSession, uuid.UUID(payload["sid"]))
    if not user or not session or session.is_revoked or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is invalid or revoked"
        )

    if not _verify_user_mfa_code(user, code):
        record_audit_event(
            db,
            actor_id=user.id,
            actor_role=user.role,
            action="AUTH_MFA_FAILED",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code")

    session.mfa_verified = True
    user.last_login_at = utcnow()
    response = _issue_session_tokens(db, user, session=session, mfa_verified=True)
    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="AUTH_LOGIN_MFA_SUCCESS",
        resource_type="session",
        resource_id=str(session.id),
        ip_address=ip_address,
    )
    db.commit()
    return response


def rotate_refresh_token(
    db: Session, *, raw_refresh_token: str, ip_address: str | None = None
) -> TokenResponse:
    """Rotate refresh token; revoke entire token family on replay/reuse detection."""
    settings = get_settings()
    try:
        payload = decode_jwt_token(raw_refresh_token, expected_type="refresh")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token"
        ) from exc

    jti = payload["jti"]
    token_row = db.execute(select(RefreshToken).where(RefreshToken.jti == jti)).scalar_one_or_none()
    if token_row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown refresh token"
        )

    session = db.get(UserSession, token_row.session_id)
    user = db.get(User, token_row.user_id)
    if not user or not user.is_active or not session or session.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session or user revoked"
        )

    if token_row.is_used or token_row.is_revoked:
        # Token reuse / replay attack detected -> revoke entire token family and session
        family_tokens = (
            db.execute(select(RefreshToken).where(RefreshToken.family_id == token_row.family_id))
            .scalars()
            .all()
        )
        for ft in family_tokens:
            ft.is_revoked = True
        session.is_revoked = True
        session.revoked_at = utcnow()
        record_audit_event(
            db,
            actor_id=user.id,
            actor_role=user.role,
            action="AUTH_TOKEN_REUSE_DETECTED",
            resource_type="session",
            resource_id=str(session.id),
            details={"family_id": token_row.family_id, "reused_jti": jti},
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected; session revoked for security",
        )

    if _ensure_aware(token_row.expires_at) < utcnow():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired"
        )

    # Mark current token used & rotate
    token_row.is_used = True
    token_row.used_at = utcnow()
    session.last_seen_at = utcnow()

    new_access, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role,
        department_id=str(user.department_id) if user.department_id else None,
        jurisdiction_id=str(user.jurisdiction_id) if user.jurisdiction_id else None,
        mfa_verified=session.mfa_verified,
        session_id=str(session.id),
    )
    new_refresh, new_jti, new_exp = create_refresh_token(
        subject=str(user.id),
        family_id=token_row.family_id,
        session_id=str(session.id),
    )
    db.add(
        RefreshToken(
            user_id=user.id,
            session_id=session.id,
            jti=new_jti,
            family_id=token_row.family_id,
            parent_jti=token_row.jti,
            expires_at=new_exp,
        )
    )
    db.commit()
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        mfa_required=False,
        user=UserOut.model_validate(user),
    )


def revoke_token_and_session(
    db: Session,
    *,
    user: User,
    access_jti: str,
    access_exp: datetime,
    session_id: str | None,
    refresh_token: str | None = None,
    revoke_all: bool = False,
) -> None:
    """Revoke current access token JTI, refresh token, and session(s)."""
    existing_revoked = db.execute(
        select(RevokedToken).where(RevokedToken.jti == access_jti)
    ).scalar_one_or_none()
    if not existing_revoked:
        db.add(
            RevokedToken(
                jti=access_jti,
                user_id=user.id,
                token_type="access",  # noqa: S106  # nosec B106
                reason="logout",
                expires_at=access_exp,
            )
        )

    if refresh_token:
        try:
            payload = decode_jwt_token(refresh_token, expected_type="refresh")
            rt = db.execute(
                select(RefreshToken).where(RefreshToken.jti == payload["jti"])
            ).scalar_one_or_none()
            if rt and rt.user_id == user.id:
                rt.is_revoked = True
        except jwt.InvalidTokenError:
            pass

    if revoke_all:
        sessions = (
            db.execute(select(UserSession).where(UserSession.user_id == user.id)).scalars().all()
        )
        for sess in sessions:
            sess.is_revoked = True
            sess.revoked_at = utcnow()
        tokens = (
            db.execute(select(RefreshToken).where(RefreshToken.user_id == user.id)).scalars().all()
        )
        for tok in tokens:
            tok.is_revoked = True
    elif session_id:
        sess = db.get(UserSession, uuid.UUID(session_id))
        if sess and sess.user_id == user.id:
            sess.is_revoked = True
            sess.revoked_at = utcnow()
        tokens = (
            db.execute(select(RefreshToken).where(RefreshToken.session_id == uuid.UUID(session_id)))
            .scalars()
            .all()
        )
        for tok in tokens:
            tok.is_revoked = True

    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="AUTH_LOGOUT_ALL" if revoke_all else "AUTH_LOGOUT",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()


def start_mfa_enrollment(db: Session, user: User) -> tuple[str, str, list[str]]:
    """Generate TOTP secret & backup codes (pending confirmation)."""
    secret = generate_totp_secret()
    plain_codes, hashed_codes = generate_backup_codes(8)
    user.mfa_secret_encrypted = encrypt_field(secret)
    user.mfa_backup_codes_json = json.dumps(hashed_codes)
    db.commit()
    uri = get_totp_provisioning_uri(secret, user.email)
    return secret, uri, plain_codes


def confirm_mfa_enrollment(db: Session, user: User, code: str) -> None:
    if not user.mfa_secret_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="MFA enrollment has not been started"
        )
    secret = decrypt_field(user.mfa_secret_encrypted)
    if not verify_totp_code(secret, code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid TOTP code")
    user.mfa_enabled = True
    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="AUTH_MFA_ENABLED",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()


def disable_mfa(db: Session, user: User, password: str, code: str) -> None:
    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")
    if user.mfa_enabled and not _verify_user_mfa_code(user, code):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code")
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    user.mfa_backup_codes_json = None
    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="AUTH_MFA_DISABLED",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()


def reset_password_with_token(
    db: Session, *, email: str, token: str, new_password: str, ip_address: str | None = None
) -> None:
    user = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset request")

    record = db.execute(
        select(VerificationToken)
        .where(
            VerificationToken.target == email.lower(),
            VerificationToken.purpose == "password_reset",
            VerificationToken.is_consumed.is_(False),
        )
        .order_by(VerificationToken.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if not record or _ensure_aware(record.expires_at) < utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token"
        )
    if record.attempts >= record.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many reset attempts"
        )
    if not verify_token_hmac(
        token.strip(), record.token_hash, context=f"password_reset:{email.lower()}"
    ):
        record.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token")

    record.is_consumed = True
    record.consumed_at = utcnow()
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    user.failed_login_attempts = 0
    user.locked_until = None

    # Revoke all existing sessions & refresh tokens upon password reset
    sessions = db.execute(select(UserSession).where(UserSession.user_id == user.id)).scalars().all()
    for s in sessions:
        s.is_revoked = True
        s.revoked_at = utcnow()
    tokens = db.execute(select(RefreshToken).where(RefreshToken.user_id == user.id)).scalars().all()
    for t in tokens:
        t.is_revoked = True

    record_audit_event(
        db,
        actor_id=user.id,
        actor_role=user.role,
        action="AUTH_PASSWORD_RESET",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    db.commit()
