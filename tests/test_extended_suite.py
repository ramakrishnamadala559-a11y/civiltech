"""Tests for Voice, WhatsApp, Photo AI, Scores, Automation, Duplicates, Reports & Feedback."""

from __future__ import annotations

import struct
import uuid
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import UserRole
from app.db.base import utcnow
from app.db.models.complaint import Complaint
from app.db.models.notification import Notification, NotificationStatus
from app.services import notification_service
from tests.conftest import auth_headers, create_user, get_category


def _make_png_with_size(width: int, height: int, extra: bytes = b"") -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00" * 16 + extra


def test_whatsapp_integration_and_adapters(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Meta webhook challenge verification
    monkeypatch.setenv("WHATSAPP_WEBHOOK_SECRET", "wa-verify-secret-12345")
    get_settings.cache_clear()
    bad_hub = client.get(
        "/api/v1/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "999"},
    )
    assert bad_hub.status_code == 403
    ok_hub = client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wa-verify-secret-12345",
            "hub.challenge": "123456",
        },
    )
    assert ok_hub.status_code == 200
    assert ok_hub.text == "123456"

    # 2. WhatsApp Bot simulator: HELP -> Grievance creation -> TRACK
    h_res = client.post(
        "/api/v1/whatsapp/simulate",
        json={"from_phone": "+919800008888", "message": "HELP"},
    )
    assert h_res.status_code == 200
    assert h_res.json()["action"] == "HELP"

    c_res = client.post(
        "/api/v1/whatsapp/simulate",
        json={
            "from_phone": "+919800008888",
            "sender_name": "Ramesh WA",
            "message": "Drinking water pipeline broken near Guntur market road",
            "latitude": 16.30,
            "longitude": 80.44,
        },
    )
    assert c_res.status_code == 200
    assert c_res.json()["action"] == "COMPLAINT_CREATED"
    tn = c_res.json()["tracking_number"]

    t_res = client.post(
        "/api/v1/whatsapp/simulate",
        json={"from_phone": "+919800008888", "message": f"TRACK {tn}"},
    )
    assert t_res.status_code == 200
    assert t_res.json()["action"] == "TRACK"
    assert t_res.json()["tracking_number"] == tn

    wa_notifs = (
        db_session.execute(select(Notification).where(Notification.channel == "WHATSAPP"))
        .scalars()
        .all()
    )
    assert len(wa_notifs) >= 2

    # 3. Live WhatsApp HTTP adapter mocks
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"messages": [{"id": "wamid-1"}], "sid": "tw-wa-2"}
    mock_resp.headers = {"X-Message-Id": "wh-wa-3"}
    monkeypatch.setattr(notification_service.httpx, "post", lambda *a, **kw: mock_resp)

    assert (
        notification_service.MetaCloudWhatsAppAdapter("tok", "pid")
        .send_whatsapp("+919800008888", "hi")
        .status
        == NotificationStatus.SENT
    )
    assert (
        notification_service.TwilioWhatsAppAdapter("sid", "tok", "+14155238886")
        .send_whatsapp("+919800008888", "hi")
        .status
        == NotificationStatus.SENT
    )
    assert (
        notification_service.WebhookWhatsAppAdapter("https://wa.invalid/hook", "k")
        .send_whatsapp("+919800008888", "hi")
        .status
        == NotificationStatus.SENT
    )
    get_settings.cache_clear()


def test_photo_ai_duplicates_officer_score_automation_reports_and_feedback(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session, email="ext.cit@example.com", phone="+919822223333", role=UserRole.CITIZEN
    )
    officer = create_user(
        db_session,
        email="ext.rws@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-NTR-VMC",
    )
    create_user(
        db_session,
        email="ext.nodal@ap.gov.in",
        role=UserRole.STATE_NODAL_OFFICER,
        jurisdiction_code="AP",
    )

    h_cit = auth_headers(client, "ext.cit@example.com")
    h_off = auth_headers(client, officer.email)
    h_nodal = auth_headers(client, "ext.nodal@ap.gov.in")
    water_cat = get_category(db_session, "DRINKING_WATER")

    # 1. Voice AI spoken_summary check
    assist = client.post(
        "/api/v1/complaints/ai-assist",
        json={"message": "Drinking water pipeline leak near Benz Circle"},
    )
    assert assist.status_code == 200
    assert assist.json()["spoken_summary"]

    # 2. Create two similar complaints -> AI Duplicate Scanner & Linking
    c1 = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Main water pipe burst near Benz Circle",
            "description": "Severe drinking water pipe burst flooding Benz Circle junction.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert c1.status_code == 201
    cid1 = c1.json()["complaint"]["id"]

    c2 = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Water pipe burst flooding Benz Circle",
            "description": "Drinking water main pipe burst near Benz Circle junction.",
            "category_id": str(water_cat.id),
            "latitude": 16.5205,
            "longitude": 80.6205,
        },
    )
    assert c2.status_code == 201
    cid2 = c2.json()["complaint"]["id"]

    # Photo Evidence AI on 1280x720 PNG + duplicate hash detection across c1 and c2
    png_bytes = _make_png_with_size(1280, 720, extra=b"civic-water-leak")
    up1 = client.post(
        f"/api/v1/evidence/complaints/{cid1}/upload",
        headers=h_cit,
        files={"file": ("water_leak.png", png_bytes, "image/png")},
    )
    assert up1.status_code == 201
    ev1_id = up1.json()["id"]

    ai1 = client.post(f"/api/v1/evidence/{ev1_id}/ai-analyze", headers=h_off)
    assert ai1.status_code == 200
    assert ai1.json()["width"] == 1280
    assert ai1.json()["height"] == 720
    assert ai1.json()["quality_score"] >= 85
    assert ai1.json()["verdict"] == "VERIFIED_CLEAR"

    up2 = client.post(
        f"/api/v1/evidence/complaints/{cid2}/upload",
        headers=h_cit,
        files={"file": ("water_leak_copy.png", png_bytes, "image/png")},
    )
    ev2_id = up2.json()["id"]
    ai2 = client.post(f"/api/v1/evidence/{ev2_id}/ai-analyze", headers=h_off)
    assert ai2.status_code == 200
    assert ai2.json()["duplicate_photo_complaints"]

    # Officer scans & links duplicate c2 -> c1
    dups = client.get(f"/api/v1/complaints/{cid2}/duplicates", headers=h_off)
    assert dups.status_code == 200
    assert any(d["id"] == cid1 for d in dups.json())

    linked = client.post(
        f"/api/v1/complaints/{cid2}/mark-duplicate",
        headers=h_off,
        json={"master_complaint_id": cid1, "remarks": "Same Benz Circle burst"},
    )
    assert linked.status_code == 200
    assert linked.json()["status"] == "RESOLVED"

    # Resolve c1 & submit citizen 5-star feedback -> check Officer Score & Feedback Summary
    assert (
        client.patch(
            f"/api/v1/complaints/{cid1}/status",
            headers=h_off,
            json={"status": "RESOLVED", "resolution_summary": "Main valve sealed."},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/complaints/{cid1}/feedback",
            headers=h_cit,
            json={"rating": 5, "feedback": "Very fast repair team!"},
        ).status_code
        == 200
    )

    scores = client.get("/api/v1/analytics/officer-performance", headers=h_nodal)
    assert scores.status_code == 200
    assert scores.json()[0]["performance_score"] >= 85.0
    assert scores.json()[0]["grade"] in {"A+", "A"}

    fb_sum = client.get("/api/v1/analytics/feedback-summary", headers=h_nodal)
    assert fb_sum.status_code == 200
    assert fb_sum.json()["avg_rating"] == 5.0
    assert fb_sum.json()["rating_distribution"]["5"] == 1

    pub = client.get("/api/v1/analytics/public-summary").json()
    assert pub["avg_citizen_rating"] == 5.0

    # Automation Escalation Monitor & Live Govt Reports (JSON/HTML/CSV)
    c3 = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Pending water contamination check",
            "description": "Water pipeline contamination near Ward 3 school.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    comp3 = db_session.get(Complaint, uuid.UUID(c3.json()["complaint"]["id"]))
    assert comp3 is not None
    comp3.created_at = utcnow() - timedelta(hours=30)
    comp3.sla_due_at = comp3.created_at + timedelta(hours=24)
    db_session.commit()

    auto_before = client.get("/api/v1/sla/automation-status", headers=h_nodal).json()
    assert auto_before["pending_overdue_marks"] >= 1
    assert (
        auto_before["pending_l1_escalations"] + auto_before["pending_l2_escalations"]
    ) >= 1

    client.post("/api/v1/sla/process-escalations", headers=h_nodal)
    auto_after = client.get("/api/v1/sla/automation-status", headers=h_nodal).json()
    assert auto_after["recent_escalations"]

    rep_json = client.get("/api/v1/analytics/live-report?format=json", headers=h_nodal)
    assert rep_json.status_code == 200
    assert rep_json.json()["summary"]["total_complaints"] >= 3

    rep_html = client.get("/api/v1/analytics/live-report?format=html", headers=h_nodal)
    assert rep_html.status_code == 200
    assert "Officer Performance Scores" in rep_html.text

    rep_csv = client.get("/api/v1/analytics/live-report?format=csv", headers=h_nodal)
    assert rep_csv.status_code == 200
    assert "tracking_number" in rep_csv.text

    # All 28 AP districts + Municipal (ULB), Mandal, Gram Panchayat, Secretariat tiers seeded
    districts_res = client.get("/api/v1/jurisdictions?level=DISTRICT")
    assert districts_res.status_code == 200
    district_codes = {d["code"] for d in districts_res.json()}
    assert len(district_codes) == 28
    assert {"AP-GNT", "AP-NTR", "AP-VSP", "AP-TPT", "AP-MKP", "AP-PLV"}.issubset(district_codes)
    for lvl in ("ULB", "MANDAL", "GRAM_PANCHAYAT", "WARD_SECRETARIAT"):
        lvl_res = client.get(f"/api/v1/jurisdictions?level={lvl}")
        assert lvl_res.status_code == 200
        assert len(lvl_res.json()) >= 28
    mc_res = client.get("/api/v1/jurisdictions?level=MUNICIPAL_CORPORATION")
    assert mc_res.status_code == 200
    assert len(mc_res.json()) >= 16
    mun_res = client.get("/api/v1/jurisdictions?level=MUNICIPALITY")
    assert mun_res.status_code == 200
    assert len(mun_res.json()) >= 50

    # Frontend DOM & script checks
    html = client.get("/").text
    for marker in (
        "btn-voice-assist",
        "whatsapp-sim-form",
        "btn-ops-scan-dups",
        "btn-live-report-html",
        "feedback-bars",
        "sla-automation-summary",
        "c-jur-district",
        "c-jur-type",
        "c-jur-local",
        "c-jur-ward",
    ):
        assert marker in html
    js = client.get("/static/app.js").text
    assert "SpeechRecognition" in js
    assert "whatsapp/simulate" in js
    assert "ai-analyze" in js
    assert "syncManualJurisdictionCascade" in js
    assert "innerHTML" not in js.replace("Zero-innerHTML", "")
