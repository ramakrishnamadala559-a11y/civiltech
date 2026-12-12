"""Tests for authentication, verification, MFA, password reset, token rotation & revocation."""

from __future__ import annotations

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from app.db.models.user import User
from app.services.auth_service import issue_verification_token
from tests.conftest import create_user


def test_register_verify_login_and_password_policy(client: TestClient, db_session: Session) -> None:
    # Weak password rejected
    bad = client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "phone": "+919800000001",
            "full_name": "Weak User",
            "password": "password123",
        },
    )
    assert bad.status_code == 422

    # Valid registration
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "citizen1@example.com",
            "phone": "+919800000002",
            "full_name": "Sita Ramaiah",
            "password": "CitizenStrong@2026!",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["role"] == "CITIZEN"
    assert data["is_email_verified"] is False

    # Confirm email & phone verification using issued tokens
    user = db_session.execute(select(User).where(User.email == "citizen1@example.com")).scalar_one()
    email_tok = issue_verification_token(
        db_session, user=user, target=user.email, purpose="email_verify"
    )
    otp_tok = issue_verification_token(
        db_session, user=user, target=user.phone or "", purpose="phone_otp"
    )
    db_session.commit()

    v1 = client.post(
        "/api/v1/auth/verify/confirm",
        json={"target": user.email, "purpose": "email_verify", "token": email_tok},
    )
    assert v1.status_code == 200
    assert v1.json()["is_email_verified"] is True

    v2 = client.post(
        "/api/v1/auth/verify/confirm",
        json={"target": user.phone, "purpose": "phone_otp", "token": otp_tok},
    )
    assert v2.status_code == 200
    assert v2.json()["is_phone_verified"] is True


def test_account_lockout_on_failed_logins(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="lock@example.com", role=UserRole.CITIZEN)
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "lock@example.com", "password": "WrongPassword@1"},
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "lock@example.com", "password": "StrongPass@2026!"},
    )
    assert locked.status_code == 423


def test_mfa_enrollment_challenge_and_backup_code(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="mfa.admin@ap.gov.in", role=UserRole.STATE_NODAL_OFFICER)
    login1 = client.post(
        "/api/v1/auth/login",
        json={"email": "mfa.admin@ap.gov.in", "password": "StrongPass@2026!"},
    ).json()
    headers = {"Authorization": f"Bearer {login1['access_token']}"}

    enroll = client.post("/api/v1/auth/mfa/enroll", headers=headers)
    assert enroll.status_code == 200
    secret = enroll.json()["secret"]
    backup_codes = enroll.json()["backup_codes"]
    assert len(backup_codes) == 8

    code = pyotp.TOTP(secret).now()
    confirm = client.post("/api/v1/auth/mfa/confirm", headers=headers, json={"code": code})
    assert confirm.status_code == 200

    # Login now requires MFA challenge
    chal_res = client.post(
        "/api/v1/auth/login",
        json={"email": "mfa.admin@ap.gov.in", "password": "StrongPass@2026!"},
    )
    assert chal_res.status_code == 200
    assert chal_res.json()["mfa_required"] is True
    challenge_token = chal_res.json()["mfa_challenge_token"]

    # Complete with single-use backup code
    complete = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": challenge_token, "code": backup_codes[0]},
    )
    assert complete.status_code == 200
    assert complete.json()["access_token"]


def test_refresh_token_rotation_reuse_detection_and_logout_revocation(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="rot@example.com", role=UserRole.CITIZEN)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "rot@example.com", "password": "StrongPass@2026!"},
    ).json()
    rt1 = login["refresh_token"]
    at1 = login["access_token"]

    # Rotate once -> valid
    rot1 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert rot1.status_code == 200
    rt2 = rot1.json()["refresh_token"]
    at2 = rot1.json()["access_token"]
    assert rt2 != rt1

    # Replay old rt1 -> detected & entire family revoked!
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert replay.status_code == 401

    # Even newer rt2 and at2 are now revoked because session was terminated
    rot2_after_breach = client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert rot2_after_breach.status_code == 401
    me_after_breach = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {at2}"})
    assert me_after_breach.status_code == 401

    # Fresh login + explicit logout revokes access token JTI immediately
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "rot@example.com", "password": "StrongPass@2026!"},
    ).json()
    h2 = {"Authorization": f"Bearer {login2['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=h2).status_code == 200
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers=h2,
            json={"refresh_token": login2["refresh_token"]},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/auth/me", headers=h2).status_code == 401
    assert at1 != login2["access_token"]


def test_password_reset_revokes_active_sessions(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, email="resetme@example.com", role=UserRole.CITIZEN)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "resetme@example.com", "password": "StrongPass@2026!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    tok = issue_verification_token(
        db_session, user=user, target=user.email, purpose="password_reset"
    )
    db_session.commit()

    rst = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "resetme@example.com",
            "token": tok,
            "new_password": "NewStrongPass@2026!",
        },
    )
    assert rst.status_code == 200
    # Old session revoked
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    # New password works
    login_new = client.post(
        "/api/v1/auth/login",
        json={"email": "resetme@example.com", "password": "NewStrongPass@2026!"},
    )
    assert login_new.status_code == 200


def test_auth_otp_send_resend_cooldown_attempts_and_verify_login(
    client: TestClient, db_session: Session
) -> None:
    user = create_user(
        db_session,
        email="otp.citizen@ap.gov.in",
        role=UserRole.CITIZEN,
        phone="+919876500112",
    )
    user.is_phone_verified = False
    db_session.commit()
    assert user.is_phone_verified is False

    # 1. Send phone_verify OTP & enforce 30s resend cooldown
    sent = client.post(
        "/api/v1/auth/otp/send",
        json={"target": "9876500112", "purpose": "phone_verify"},
    )
    assert sent.status_code == 200
    sdata = sent.json()
    assert sdata["sent"] is True
    assert sdata["channel"] == "sms"
    assert sdata["sandbox_otp"] and len(sdata["sandbox_otp"]) == 6

    resend_early = client.post(
        "/api/v1/auth/otp/send",
        json={"target": "+919876500112", "purpose": "phone_verify", "resend": True},
    )
    assert resend_early.status_code == 429

    # Wrong OTP increments attempts; correct OTP marks phone verified
    bad_v = client.post(
        "/api/v1/auth/otp/verify",
        json={"target": "9876500112", "otp": "000000", "purpose": "phone_verify"},
    )
    assert bad_v.status_code == 400
    assert "attempt" in bad_v.json()["detail"].lower()

    ok_v = client.post(
        "/api/v1/auth/otp/verify",
        json={"target": "+919876500112", "otp": sdata["sandbox_otp"], "purpose": "phone_verify"},
    )
    assert ok_v.status_code == 200
    assert ok_v.json()["verified"] is True
    assert ok_v.json()["user"]["is_phone_verified"] is True

    # 2. Passwordless OTP login with max-attempt exhaustion + fresh OTP
    login_send = client.post(
        "/api/v1/auth/otp/send",
        json={"target": "9876500112", "purpose": "login"},
    )
    assert login_send.status_code == 200
    otp1 = login_send.json()["sandbox_otp"]
    assert otp1

    for idx in range(4):
        bad = client.post(
            "/api/v1/auth/otp/verify",
            json={"target": "9876500112", "otp": "999999", "purpose": "login"},
        )
        assert bad.status_code == 400, f"expected 400 on attempt {idx + 1}"
    exhausted = client.post(
        "/api/v1/auth/otp/verify",
        json={"target": "9876500112", "otp": "999999", "purpose": "login"},
    )
    assert exhausted.status_code == 429

    # Request a fresh OTP after exhaustion and sign in cleanly
    fresh = client.post(
        "/api/v1/auth/otp/send",
        json={"target": "+919876500112", "purpose": "login"},
    )
    assert fresh.status_code == 200
    otp2 = fresh.json()["sandbox_otp"]
    assert otp2

    login_verify = client.post(
        "/api/v1/auth/otp/verify",
        json={"target": "9876500112", "otp": otp2, "purpose": "login"},
    )
    assert login_verify.status_code == 200
    lv_data = login_verify.json()
    assert lv_data["verified"] is True
    access_token = lv_data["token_response"]["access_token"]
    assert access_token
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "otp.citizen@ap.gov.in"

    # 3. Unknown account login OTP stays neutral & never exposes sandbox_otp
    ghost = client.post(
        "/api/v1/auth/otp/send",
        json={"target": "unknown.person@example.com", "purpose": "login"},
    )
    assert ghost.status_code == 200
    assert ghost.json()["sandbox_otp"] is None

    # 4. Frontend OTP send & verify UI hooks present
    html = client.get("/").text
    assert "auth-otp-send-form" in html
    assert "auth-otp-verify-form" in html
    assert "btn-citizen-send-otp" in html
    js = client.get("/static/app.js").text
    assert "/auth/otp/send" in js
    assert "/auth/otp/verify" in js
