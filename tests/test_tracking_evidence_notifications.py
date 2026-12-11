"""Tests for citizen OTP/claim tracking, evidence malware scanning/retention, and notifications."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from app.db.base import utcnow
from app.db.models.evidence import EvidenceAttachment
from app.db.models.notification import Notification
from app.services import complaint_service, evidence_service
from tests.conftest import auth_headers, create_user, get_category

VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
EICAR_BYTES = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


def test_public_tracking_via_claim_token_and_otp_without_pii_leak(
    client: TestClient, db_session: Session
) -> None:
    cat = get_category(db_session, "STREET_LIGHTS")
    res = client.post(
        "/api/v1/complaints",
        json={
            "title": "Street light not working on MG Road",
            "description": "Four consecutive poles are dark near Ward 12 junction.",
            "category_id": str(cat.id),
            "citizen_name": "Lakshmi Narayana",
            "citizen_phone": "+919866667777",
            "citizen_email": "lakshmi@example.com",
        },
    )
    assert res.status_code == 201
    tracking_number = res.json()["complaint"]["tracking_number"]
    claim_token = res.json()["claim_token"]

    # Wrong claim token fails
    bad_claim = client.post(
        "/api/v1/tracking/claim",
        json={"tracking_number": tracking_number, "claim_token": "wrong-token-1234567890"},
    )
    assert bad_claim.status_code == 401

    # Valid claim token succeeds and exposes NO private PII
    ok_claim = client.post(
        "/api/v1/tracking/claim",
        json={"tracking_number": tracking_number, "claim_token": claim_token},
    )
    assert ok_claim.status_code == 200
    body = ok_claim.json()
    assert body["tracking_number"] == tracking_number
    assert "9866667777" not in str(body)
    assert "lakshmi@example.com" not in str(body)

    # Wrong last-4 phone mismatch blocked on OTP request
    bad_otp_req = client.post(
        "/api/v1/tracking/otp/request",
        json={"tracking_number": tracking_number, "phone_last4": "0000"},
    )
    assert bad_otp_req.status_code == 403

    # Direct OTP generation & verification
    otp = complaint_service.request_tracking_otp(
        db_session, tracking_number=tracking_number, phone_last4="7777"
    )
    # Wrong OTP fails
    assert (
        client.post(
            "/api/v1/tracking/otp/verify",
            json={"tracking_number": tracking_number, "otp": "000000"},
        ).status_code
        == 401
    )
    # Correct OTP succeeds
    ok_otp = client.post(
        "/api/v1/tracking/otp/verify",
        json={"tracking_number": tracking_number, "otp": otp},
    )
    assert ok_otp.status_code == 200
    assert ok_otp.json()["tracking_number"] == tracking_number

    # Verify SMS and Email notifications were persisted in sandbox mode
    notifs = db_session.execute(select(Notification)).scalars().all()
    channels = {n.channel for n in notifs}
    assert "SMS" in channels
    assert "EMAIL" in channels


def test_evidence_upload_validation_malware_quarantine_and_retention(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session, email="ev.cit@example.com", phone="+919877778888", role=UserRole.CITIZEN
    )
    create_user(db_session, email="ev.admin@ap.gov.in", role=UserRole.SUPER_ADMIN)
    h_cit = auth_headers(client, "ev.cit@example.com")
    h_adm = auth_headers(client, "ev.admin@ap.gov.in")
    cat = get_category(db_session, "SANITATION")

    c_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Garbage pileup near market road",
            "description": "Waste not cleared for 4 days near central market.",
            "category_id": str(cat.id),
        },
    )
    cid = c_res.json()["complaint"]["id"]

    # 1. Valid PNG upload with traversal filename gets sanitized and stored cleanly
    up_ok = client.post(
        f"/api/v1/evidence/complaints/{cid}/upload",
        headers=h_cit,
        files={"file": ("../../street_photo.png", VALID_PNG_BYTES, "image/png")},
    )
    assert up_ok.status_code == 201
    ev_id = up_ok.json()["id"]
    assert up_ok.json()["scan_status"] == "CLEAN"
    assert ".." not in up_ok.json()["original_filename"]

    # Download clean evidence
    dl = client.get(f"/api/v1/evidence/{ev_id}/download", headers=h_cit)
    assert dl.status_code == 200
    assert dl.content == VALID_PNG_BYTES

    # 2. EICAR malware payload is rejected (422) and quarantined
    up_eicar = client.post(
        f"/api/v1/evidence/complaints/{cid}/upload",
        headers=h_cit,
        files={"file": ("malware.png", EICAR_BYTES, "image/png")},
    )
    assert up_eicar.status_code == 422

    # 3. Spoofed EXE disguised as .png rejected (422)
    up_exe = client.post(
        f"/api/v1/evidence/complaints/{cid}/upload",
        headers=h_cit,
        files={"file": ("trojan.png", b"MZ\x90\x00fake-pe", "image/png")},
    )
    assert up_exe.status_code == 422

    # 4. Retention purge honors legal_hold
    att = db_session.get(EvidenceAttachment, uuid.UUID(ev_id))
    assert att is not None
    att.retain_until = utcnow() - timedelta(days=1)
    db_session.commit()

    # Put on legal hold -> purge does not delete
    hold_res = client.patch(
        f"/api/v1/evidence/{ev_id}/retention",
        headers=h_adm,
        json={"legal_hold": True},
    )
    assert hold_res.status_code == 200
    assert evidence_service.purge_expired_evidence(db_session) == 0

    # Release legal hold -> purge deletes expired object
    client.patch(
        f"/api/v1/evidence/{ev_id}/retention",
        headers=h_adm,
        json={"legal_hold": False},
    )
    assert evidence_service.purge_expired_evidence(db_session) == 1
    assert client.get(f"/api/v1/evidence/{ev_id}/download", headers=h_cit).status_code == 410
