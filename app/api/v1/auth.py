"""Authentication, verification, MFA, password recovery, and token rotation endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_client_ip, get_current_auth
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.rbac import (
    GOVT_LEVEL_RANK,
    ROLE_PERMISSIONS,
    UserRole,
    get_govt_level,
    get_manageable_roles,
)
from app.core.security import hash_password, verify_password
from app.db.base import utcnow
from app.db.models.user import RefreshToken, User, UserSession
from app.db.session import get_db
from app.schemas.auth import (
    AccessProfileOut,
    ChangePasswordRequest,
    CitizenRegisterRequest,
    ConfirmVerificationRequest,
    LoginRequest,
    LogoutRequest,
    MFAChallengeVerifyRequest,
    MFADisableRequest,
    MFAEnrollConfirmRequest,
    MFAEnrollResponse,
    OTPSendRequest,
    OTPSendResponse,
    OTPVerifyRequest,
    OTPVerifyResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    RequestVerificationRequest,
    SessionOut,
    TokenResponse,
    UserOut,
)
from app.services import auth_service
from app.services.audit_service import record_audit_event
from app.services.gis_service import get_descendant_jurisdiction_ids, get_jurisdiction_ancestors

router = APIRouter(prefix="/auth", tags=["Authentication & MFA"])
settings = get_settings()


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.rate_limit_auth)
def register(
    request: Request,
    payload: CitizenRegisterRequest,
    db: Session = Depends(get_db),
) -> UserOut:
    user, _ = auth_service.register_citizen(
        db,
        payload,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return UserOut.model_validate(user)


@router.post("/verify/request")
@limiter.limit(settings.rate_limit_otp)
def request_verification(
    request: Request,
    payload: RequestVerificationRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    target = payload.target.strip()
    if payload.purpose == "email_verify":
        user = db.execute(select(User).where(User.email == target.lower())).scalar_one_or_none()
    else:
        user = db.execute(select(User).where(User.phone == target)).scalar_one_or_none()

    if user is not None:
        auth_service.issue_verification_token(db, user=user, target=target, purpose=payload.purpose)
        db.commit()
    return {"message": "If an account matches the target, a verification code has been dispatched."}


@router.post("/verify/confirm", response_model=UserOut)
@limiter.limit(settings.rate_limit_auth)
def confirm_verification(
    request: Request,
    payload: ConfirmVerificationRequest,
    db: Session = Depends(get_db),
) -> UserOut:
    user = auth_service.confirm_verification(
        db, target=payload.target, purpose=payload.purpose, raw_token=payload.token
    )
    return UserOut.model_validate(user)


@router.post("/otp/send", response_model=OTPSendResponse)
@limiter.limit(settings.rate_limit_otp)
def send_otp(
    request: Request,
    payload: OTPSendRequest,
    db: Session = Depends(get_db),
) -> OTPSendResponse:
    return auth_service.send_otp(
        db,
        payload=payload,
        ip_address=get_client_ip(request),
    )


@router.post("/otp/verify", response_model=OTPVerifyResponse)
@limiter.limit(settings.rate_limit_auth)
def verify_otp(
    request: Request,
    payload: OTPVerifyRequest,
    db: Session = Depends(get_db),
) -> OTPVerifyResponse:
    return auth_service.verify_otp_code(
        db,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit(settings.rate_limit_auth)
def login(
    request: Request,
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return auth_service.authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        expected_role=payload.expected_role,
        totp_code=payload.totp_code,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.get("/role-credentials")
def list_dev_role_credentials(db: Session = Depends(get_db)) -> list[dict[str, str | None]]:
    """Expose role-based dev login credentials strictly when running in development mode."""
    from app.cli.seed_role_accounts import get_dev_role_directory

    return get_dev_role_directory(db)


@router.post("/mfa/verify", response_model=TokenResponse)
@limiter.limit(settings.rate_limit_auth)
def verify_mfa_challenge(
    request: Request,
    payload: MFAChallengeVerifyRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return auth_service.complete_mfa_challenge(
        db,
        challenge_token=payload.challenge_token,
        code=payload.code,
        ip_address=get_client_ip(request),
    )


@router.post("/mfa/enroll", response_model=MFAEnrollResponse)
def enroll_mfa(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> MFAEnrollResponse:
    secret, uri, backup_codes = auth_service.start_mfa_enrollment(db, ctx.user)
    return MFAEnrollResponse(secret=secret, provisioning_uri=uri, backup_codes=backup_codes)


@router.post("/mfa/confirm")
def confirm_mfa(
    payload: MFAEnrollConfirmRequest,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    auth_service.confirm_mfa_enrollment(db, ctx.user, payload.code)
    return {"message": "MFA enabled successfully"}


@router.post("/mfa/disable")
def disable_mfa(
    payload: MFADisableRequest,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    auth_service.disable_mfa(db, ctx.user, payload.password, payload.code)
    return {"message": "MFA disabled"}


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit(settings.rate_limit_auth)
def refresh_token(
    request: Request,
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return auth_service.rotate_refresh_token(
        db, raw_refresh_token=payload.refresh_token, ip_address=get_client_ip(request)
    )


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    auth_service.revoke_token_and_session(
        db,
        user=ctx.user,
        access_jti=ctx.jti,
        access_exp=ctx.exp,
        session_id=ctx.session_id,
        refresh_token=payload.refresh_token,
        revoke_all=payload.revoke_all_sessions,
    )
    return {"message": "Logged out and token(s) revoked"}


@router.post("/password-reset/request")
@limiter.limit(settings.rate_limit_otp)
def request_password_reset(
    request: Request,
    payload: PasswordResetRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.execute(select(User).where(User.email == payload.email.lower())).scalar_one_or_none()
    if user:
        auth_service.issue_verification_token(
            db, user=user, target=user.email, purpose="password_reset"
        )
        db.commit()
    return {"message": "If an account exists for that email, a reset token has been sent."}


@router.post("/password-reset/confirm")
@limiter.limit(settings.rate_limit_auth)
def confirm_password_reset(
    request: Request,
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    auth_service.reset_password_with_token(
        db,
        email=payload.email,
        token=payload.token,
        new_password=payload.new_password,
        ip_address=get_client_ip(request),
    )
    return {"message": "Password reset successful; existing sessions revoked"}


@router.post("/password/change")
def change_password(
    payload: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if not verify_password(payload.current_password, ctx.user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")
    ctx.user.password_hash = hash_password(payload.new_password)
    ctx.user.password_changed_at = utcnow()
    record_audit_event(
        db,
        actor_id=ctx.user.id,
        actor_role=ctx.user.role,
        action="AUTH_PASSWORD_CHANGED",
        resource_type="user",
        resource_id=str(ctx.user.id),
    )
    db.commit()
    return {"message": "Password updated"}


@router.get("/me", response_model=UserOut)
def get_me(ctx: AuthContext = Depends(get_current_auth)) -> UserOut:
    return UserOut.model_validate(ctx.user)


@router.get("/access-profile", response_model=AccessProfileOut)
def get_access_profile(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AccessProfileOut:
    user = ctx.user
    govt_level = get_govt_level(user.role)
    role_enum = UserRole(user.role)
    perms = sorted(p.value for p in ROLE_PERMISSIONS.get(role_enum, set()))

    chain: list[dict[str, str]] = []
    scoped_count = 0
    if user.jurisdiction_id:
        ancestors = get_jurisdiction_ancestors(db, user.jurisdiction_id)
        chain = [
            {"id": str(j.id), "code": j.code, "name": j.name, "level": j.level} for j in ancestors
        ]
        scoped_count = len(get_descendant_jurisdiction_ids(db, user.jurisdiction_id))
    elif role_enum in {
        UserRole.STATE_ADMIN,
        UserRole.STATE_NODAL_OFFICER,
        UserRole.AUDITOR,
        UserRole.SUPER_ADMIN,
    }:
        scoped_count = -1  # State-wide scope

    return AccessProfileOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        government_level=govt_level.value,
        government_tier_rank=GOVT_LEVEL_RANK[govt_level],
        department_id=user.department_id,
        department_name=user.department.name if user.department else None,
        jurisdiction_id=user.jurisdiction_id,
        jurisdiction_name=user.jurisdiction.name if user.jurisdiction else None,
        jurisdiction_level=user.jurisdiction.level if user.jurisdiction else None,
        jurisdiction_chain=chain,
        permissions=perms,
        manageable_roles=get_manageable_roles(user.role),
        scoped_jurisdiction_count=scoped_count,
        mfa_enabled=user.mfa_enabled,
        mfa_verified_in_session=ctx.mfa_verified,
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_my_sessions(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[SessionOut]:
    rows = (
        db.execute(
            select(UserSession)
            .where(UserSession.user_id == ctx.user.id)
            .order_by(UserSession.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [SessionOut.model_validate(s) for s in rows]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    sess = db.get(UserSession, session_id)
    if not sess or sess.user_id != ctx.user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    sess.is_revoked = True
    sess.revoked_at = utcnow()
    tokens = (
        db.execute(select(RefreshToken).where(RefreshToken.session_id == session_id))
        .scalars()
        .all()
    )
    for t in tokens:
        t.is_revoked = True
    db.commit()
    return {"message": "Session revoked"}
