"""Tests for notification provider adapters, sessions, MFA disable, and remaining endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rbac import UserRole
from app.db.models.notification import NotificationStatus
from app.services import notification_service
from tests.conftest import auth_headers, create_user, get_category


def test_notification_adapters_missing_creds_and_mocked_http_smtp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Missing credentials return clean FAILED status without inventing success
    assert (
        notification_service.MSG91SMSAdapter("", "CIVCAP").send_sms("+919800000001", "hi").status
        == NotificationStatus.FAILED
    )
    assert (
        notification_service.TwilioSMSAdapter("", "", "").send_sms("+919800000001", "hi").status
        == NotificationStatus.FAILED
    )
    assert (
        notification_service.WebhookSMSAdapter("", "").send_sms("+919800000001", "hi").status
        == NotificationStatus.FAILED
    )
    assert (
        notification_service.SMTPEmailAdapter(Settings(smtp_host=""))
        .send_email("a@example.com", "sub", "body")
        .status
        == NotificationStatus.FAILED
    )
    assert (
        notification_service.FCMPushAdapter("", "").send_push("tok", "t", "b").status
        == NotificationStatus.FAILED
    )

    # Mocked live HTTP adapters succeed cleanly
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"request_id": "msg91-123", "sid": "tw-456"}
    mock_resp.headers = {"X-Message-Id": "wh-789"}
    monkeypatch.setattr(notification_service.httpx, "post", lambda *a, **kw: mock_resp)

    r1 = notification_service.MSG91SMSAdapter("key", "CIVCAP").send_sms("+919800000001", "test")
    assert r1.status == NotificationStatus.SENT and r1.provider_message_id == "msg91-123"

    r2 = notification_service.TwilioSMSAdapter("sid", "tok", "+1555").send_sms(
        "+919800000001", "test"
    )
    assert r2.status == NotificationStatus.SENT and r2.provider_message_id == "tw-456"

    r3 = notification_service.WebhookSMSAdapter("https://sms.invalid/hook", "k").send_sms(
        "+919800000001", "test"
    )
    assert r3.status == NotificationStatus.SENT and r3.provider_message_id == "wh-789"

    # Mocked SMTP adapter
    smtp_inst = MagicMock()
    smtp_ctx = MagicMock()
    smtp_ctx.__enter__.return_value = smtp_inst
    smtp_ctx.__exit__.return_value = False
    monkeypatch.setattr(notification_service.smtplib, "SMTP", lambda *a, **kw: smtp_ctx)
    r4 = notification_service.SMTPEmailAdapter(
        Settings(smtp_host="smtp.invalid", smtp_username="u", smtp_password="p")
    ).send_email("citizen@example.com", "Subject", "Body")
    assert r4.status == NotificationStatus.SENT
    smtp_inst.starttls.assert_called_once()
    smtp_inst.login.assert_called_once()
    smtp_inst.send_message.assert_called_once()


def test_sessions_password_change_mfa_disable_and_admin_mfa_guard(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="sec.admin@ap.gov.in", role=UserRole.SUPER_ADMIN)
    h_adm = auth_headers(client, "sec.admin@ap.gov.in")

    # List sessions and revoke a secondary session
    h_adm_2 = auth_headers(client, "sec.admin@ap.gov.in")
    sessions = client.get("/api/v1/auth/sessions", headers=h_adm).json()
    assert len(sessions) == 2
    # Revoke the newest session (h_adm_2) and verify its access token is immediately rejected
    assert (
        client.delete(f"/api/v1/auth/sessions/{sessions[0]['id']}", headers=h_adm).status_code
        == 200
    )
    assert client.get("/api/v1/auth/me", headers=h_adm_2).status_code == 401

    # Active first session (h_adm) enrolls MFA, tests admin guard, disables MFA, changes password
    enroll_resp = client.post("/api/v1/auth/mfa/enroll", headers=h_adm)
    assert enroll_resp.status_code == 200
    enroll = enroll_resp.json()
    code = pyotp.TOTP(enroll["secret"]).now()
    assert (
        client.post("/api/v1/auth/mfa/confirm", headers=h_adm, json={"code": code}).status_code
        == 200
    )

    # Un-MFA'd existing session token is now blocked from admin permission actions
    assert client.get("/api/v1/audit/logs", headers=h_adm).status_code == 403

    # Re-login with TOTP -> admin action allowed, then disable MFA & change password
    login_mfa = client.post(
        "/api/v1/auth/login",
        json={
            "email": "sec.admin@ap.gov.in",
            "password": "StrongPass@2026!",
            "totp_code": pyotp.TOTP(enroll["secret"]).now(),
        },
    )
    assert login_mfa.status_code == 200
    h_mfa = {"Authorization": f"Bearer {login_mfa.json()['access_token']}"}
    assert client.get("/api/v1/audit/logs", headers=h_mfa).status_code == 200

    assert (
        client.post(
            "/api/v1/auth/mfa/disable",
            headers=h_mfa,
            json={"password": "StrongPass@2026!", "code": pyotp.TOTP(enroll["secret"]).now()},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/password/change",
            headers=h_mfa,
            json={"current_password": "StrongPass@2026!", "new_password": "UpdatedPass@2026!"},
        ).status_code
        == 200
    )


def test_remaining_admin_crud_evidence_sla_and_history_endpoints(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="crud.admin@ap.gov.in", role=UserRole.SUPER_ADMIN)
    create_user(
        db_session,
        email="crud.cit@example.com",
        phone="+919800004321",
        role=UserRole.CITIZEN,
    )
    h_adm = auth_headers(client, "crud.admin@ap.gov.in")
    h_cit = auth_headers(client, "crud.cit@example.com")

    # Department, Category, Jurisdiction creation
    dept = client.post(
        "/api/v1/departments",
        headers=h_adm,
        json={"code": "TOURISM", "name": "AP Tourism Civic Cell"},
    )
    assert dept.status_code == 201
    cat = client.post(
        "/api/v1/categories",
        headers=h_adm,
        json={
            "code": "BEACH_SANITATION",
            "name": "Beach & Heritage Sanitation",
            "department_id": dept.json()["id"],
            "default_priority": "HIGH",
        },
    )
    assert cat.status_code == 201
    jur = client.post(
        "/api/v1/jurisdictions",
        headers=h_adm,
        json={
            "code": "AP-VSP-ZONE1",
            "name": "Visakhapatnam Zone 1",
            "level": "ULB",
        },
    )
    assert jur.status_code == 201

    # Complaint creation, list filter, status history, manual escalation, evidence list & purge
    c_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "RK Beach lighting outage",
            "description": "Coastal promenade lights out for two nights.",
            "category_id": cat.json()["id"],
            "jurisdiction_id": jur.json()["id"],
        },
    )
    assert c_res.status_code == 201
    cid = c_res.json()["complaint"]["id"]

    assert (
        client.post(
            f"/api/v1/complaints/{cid}/escalate",
            headers=h_adm,
            json={"reason": "Safety critical tourist zone"},
        ).status_code
        == 200
    )
    assert len(client.get(f"/api/v1/complaints/{cid}/history/status", headers=h_cit).json()) >= 2

    # Upload evidence & list it & run retention purge endpoint
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    assert (
        client.post(
            f"/api/v1/evidence/complaints/{cid}/upload",
            headers=h_cit,
            files={"file": ("photo.png", png_bytes, "image/png")},
        ).status_code
        == 201
    )
    assert len(client.get(f"/api/v1/evidence/complaints/{cid}", headers=h_cit).json()) == 1
    assert client.post("/api/v1/evidence/purge-expired", headers=h_adm).json()["purged_count"] == 0

    # List users & deactivate SLA policy
    assert len(client.get("/api/v1/users", headers=h_adm).json()) >= 2
    sla_policies = client.get("/api/v1/sla/policies", headers=h_adm).json()
    assert (
        client.delete(f"/api/v1/sla/policies/{sla_policies[0]['id']}", headers=h_adm).status_code
        == 200
    )

    # Verify audit chain still intact
    assert client.get("/api/v1/audit/verify", headers=h_adm).json()["valid"] is True
    assert get_category(db_session, "BEACH_SANITATION").code == "BEACH_SANITATION"
