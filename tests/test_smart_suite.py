"""Tests for AI Citizen Assist, Smart Tracking, GIS Map, Admin Dashboard & Notifications."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from app.db.base import utcnow
from app.db.models.complaint import Complaint
from app.services.sla_service import process_sla_escalations
from tests.conftest import auth_headers, create_user, get_category


def test_ai_citizen_assist_and_smart_tracking(client: TestClient, db_session: Session) -> None:
    # 1. Process help intents
    track_help = client.post(
        "/api/v1/complaints/ai-assist",
        json={"message": "How do I track my grievance with OTP?"},
    )
    assert track_help.status_code == 200
    assert track_help.json()["intent"] == "TRACKING_HELP"

    sla_help = client.post(
        "/api/v1/complaints/ai-assist",
        json={"message": "Explain SLA escalation", "language": "te"},
    )
    assert sla_help.status_code == 200
    assert sla_help.json()["intent"] == "SLA_APPEAL_HELP"
    assert sla_help.json()["language"] == "te"

    # 2. Grievance drafting with GPS + SLA estimate
    draft = client.post(
        "/api/v1/complaints/ai-assist",
        json={
            "message": "Live electric wire sparking near school transformer and power outage",
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert draft.status_code == 200
    body = draft.json()
    assert body["intent"] == "GRIEVANCE_DRAFT"
    assert body["suggested_category_code"] == "POWER_OUTAGE"
    assert body["suggested_priority"] == "CRITICAL"
    assert body["matched_jurisdiction_name"] == "Vijayawada Municipal Corporation"
    assert body["estimated_ack_hours"] == 2
    assert body["estimated_resolution_hours"] == 24
    assert body["checklist"]

    # 3. Create complaint & verify Smart Tracking fields
    water_cat = get_category(db_session, "DRINKING_WATER")
    c_res = client.post(
        "/api/v1/complaints",
        json={
            "title": "Water leak near MG Road",
            "description": "Continuous pipe leakage causing low pressure.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
            "citizen_name": "Srinivas",
            "citizen_phone": "+919800009090",
        },
    )
    assert c_res.status_code == 201
    tn = c_res.json()["complaint"]["tracking_number"]
    claim = c_res.json()["claim_token"]

    tr = client.post(
        "/api/v1/tracking/claim",
        json={"tracking_number": tn, "claim_token": claim},
    )
    assert tr.status_code == 200
    tr_data = tr.json()
    assert tr_data["progress_pct"] >= 15
    assert len(tr_data["stages"]) == 5
    assert tr_data["sla_health"] in {"ON_TRACK", "WARNING"}
    assert tr_data["sla_remaining_hours"] is not None
    assert tr_data["next_expected_action"]


def test_gis_smart_map_advanced_dashboard_and_smart_notifications(
    client: TestClient, db_session: Session
) -> None:
    officer = create_user(
        db_session,
        email="smart.rws@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-NTR-VMC",
    )
    create_user(
        db_session,
        email="smart.nodal@ap.gov.in",
        role=UserRole.STATE_NODAL_OFFICER,
        jurisdiction_code="AP",
    )
    water_cat = get_category(db_session, "DRINKING_WATER")

    c_res = client.post(
        "/api/v1/complaints",
        json={
            "title": "Smart map hotspot water burst",
            "description": "Major water pipeline rupture flooding road.",
            "category_id": str(water_cat.id),
            "latitude": 16.5234,
            "longitude": 80.6234,
            "citizen_name": "Kalyani",
            "citizen_phone": "+919811119999",
        },
    )
    assert c_res.status_code == 201
    cid = uuid.UUID(c_res.json()["complaint"]["id"])

    # Trigger SLA warning/overdue so officer gets SLA_ALERT / ESCALATION notification
    comp = db_session.get(Complaint, cid)
    assert comp is not None
    comp.created_at = utcnow() - timedelta(hours=20)
    comp.sla_due_at = comp.created_at + timedelta(hours=24)
    db_session.commit()
    process_sla_escalations(db_session)

    # 1. Public GIS Smart Map redacts tracking numbers & coarsens coords
    pub_map = client.get("/api/v1/gis/map-data")
    assert pub_map.status_code == 200
    assert len(pub_map.json()["polygons"]) >= 5
    assert pub_map.json()["hotspots"][0]["tracking_number"] == "PUBLIC-HOTSPOT"

    # Official GIS Smart Map shows real tracking number
    h_nodal = auth_headers(client, "smart.nodal@ap.gov.in")
    off_map = client.get("/api/v1/gis/map-data", headers=h_nodal)
    assert off_map.status_code == 200
    assert off_map.json()["hotspots"][0]["tracking_number"] == comp.tracking_number

    # 2. Advanced Admin Dashboard
    adv = client.get("/api/v1/analytics/advanced", headers=h_nodal)
    assert adv.status_code == 200
    adv_data = adv.json()
    assert 0.0 <= adv_data["governance_health_score"] <= 100.0
    assert len(adv_data["daily_trend"]) == 14
    assert adv_data["at_risk_watchlist"]

    # 3. Smart Notification Digest & category mark-read for officer
    h_off = auth_headers(client, officer.email)
    digest = client.get("/api/v1/notifications/smart-digest", headers=h_off)
    assert digest.status_code == 200
    d_body = digest.json()
    assert d_body["total_unread"] >= 1
    assert d_body["digest_summary"]
    assert "ASSIGNMENT" in d_body["unread_by_category"]

    filtered = client.get("/api/v1/notifications?category=ASSIGNMENT", headers=h_off)
    assert filtered.status_code == 200
    assert len(filtered.json()) >= 1

    cleared = client.post(
        "/api/v1/notifications/mark-category-read?category=ASSIGNMENT", headers=h_off
    )
    assert cleared.status_code == 200
    assert cleared.json()["marked_read"] >= 1

    # 4. Frontend smart feature DOM markers & CSP safety
    html = client.get("/").text
    for marker in (
        "ai-assist-panel",
        "gis-svg-map",
        "trend-bars",
        "watchlist-tbody",
        "notif-digest-summary",
    ):
        assert marker in html
    js = client.get("/static/app.js").text
    assert "ai-assist" in js
    assert "gis/map-data" in js
    assert "innerHTML" not in js.replace("Zero-innerHTML", "")
