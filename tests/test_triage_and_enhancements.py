"""Tests for AI triage preview, duplicate detection, search, appeals list, and security fixes."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from tests.conftest import auth_headers, create_user, get_category


def test_ai_triage_preview_and_duplicate_detection(
    client: TestClient, db_session: Session
) -> None:
    water_cat = get_category(db_session, "DRINKING_WATER")

    # Seed an active nearby drinking-water complaint with private citizen PII
    created = client.post(
        "/api/v1/complaints",
        json={
            "title": "Drinking water pipeline burst near Benz Circle",
            "description": "Contaminated muddy tap water flowing onto street for 3 days.",
            "category_id": str(water_cat.id),
            "latitude": 16.5200,
            "longitude": 80.6200,
            "citizen_name": "Ravi Kumar",
            "citizen_phone": "+919876543219",
            "citizen_email": "ravi.private@example.com",
        },
    )
    assert created.status_code == 201
    tn = created.json()["complaint"]["tracking_number"]

    # Triage preview should predict DRINKING_WATER, CRITICAL urgency, and flag duplicate without PII
    triage = client.post(
        "/api/v1/complaints/triage-preview",
        json={
            "title": "Contaminated drinking water pipe burst at Benz Circle",
            "description": "Muddy contaminated water leaking from main pipeline.",
            "latitude": 16.5210,
            "longitude": 80.6210,
        },
    )
    assert triage.status_code == 200
    body = triage.json()
    assert body["suggested_category_code"] == "DRINKING_WATER"
    assert body["suggested_priority"] == "CRITICAL"
    assert body["confidence"] > 0.5
    assert any(d["tracking_number"] == tn for d in body["potential_duplicates"])
    assert "9876543219" not in str(body)
    assert "ravi.private@example.com" not in str(body)

    # Telugu keyword triage check (POWER_OUTAGE)
    te_triage = client.post(
        "/api/v1/complaints/triage-preview",
        json={
            "title": "విద్యుత్ సరఫరా లేదు",
            "description": "ట్రాన్స్‌ఫార్మర్ సమస్య వల్ల కరెంట్ outage ఉంది.",
        },
    )
    assert te_triage.status_code == 200
    assert te_triage.json()["suggested_category_code"] == "POWER_OUTAGE"


def test_search_appeals_queue_and_security_hardening_fixes(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session, email="cit.fb@example.com", phone="+919811122233", role=UserRole.CITIZEN
    )
    create_user(
        db_session,
        email="rws.off@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP",
    )
    create_user(
        db_session,
        email="rws.head.app@ap.gov.in",
        role=UserRole.DEPARTMENT_HEAD,
        department_code="RWS",
        jurisdiction_code="AP",
    )
    create_user(
        db_session,
        email="energy.head.app@ap.gov.in",
        role=UserRole.DEPARTMENT_HEAD,
        department_code="ENERGY",
        jurisdiction_code="AP",
    )
    create_user(
        db_session,
        email="unscoped.collector@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code=None,
    )

    h_cit = auth_headers(client, "cit.fb@example.com")
    h_off = auth_headers(client, "rws.off@ap.gov.in")
    h_rws_head = auth_headers(client, "rws.head.app@ap.gov.in")
    h_eng_head = auth_headers(client, "energy.head.app@ap.gov.in")
    h_unscoped_col = auth_headers(client, "unscoped.collector@ap.gov.in")

    cat = get_category(db_session, "DRINKING_WATER")
    c_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Unique Overhead Tank Valve Failure",
            "description": "Overhead tank supply valve broken near ward office.",
            "category_id": str(cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert c_res.status_code == 201
    cid = c_res.json()["complaint"]["id"]

    # Search filter `q`
    search_hit = client.get("/api/v1/complaints?q=Overhead%20Tank", headers=h_off)
    assert search_hit.status_code == 200
    assert len(search_hit.json()) == 1
    assert search_hit.json()[0]["id"] == cid

    search_miss = client.get("/api/v1/complaints?q=NonExistentPhraseXYZ", headers=h_off)
    assert search_miss.status_code == 200
    assert search_miss.json() == []

    # Resolve complaint
    assert (
        client.patch(
            f"/api/v1/complaints/{cid}/status",
            headers=h_off,
            json={"status": "RESOLVED", "resolution_summary": "Replaced main valve."},
        ).status_code
        == 200
    )

    # Officer CANNOT submit citizen feedback (403); owning citizen CAN (200)
    off_fb = client.post(
        f"/api/v1/complaints/{cid}/feedback",
        headers=h_off,
        json={"rating": 5, "feedback": "Forged officer rating"},
    )
    assert off_fb.status_code == 403

    cit_fb = client.post(
        f"/api/v1/complaints/{cid}/feedback",
        headers=h_cit,
        json={"rating": 3, "feedback": "Valve fixed but pressure moderate."},
    )
    assert cit_fb.status_code == 200
    assert cit_fb.json()["citizen_rating"] == 3

    # Citizen submits appeal -> scoped to RWS head only, blocked for citizen
    ap_res = client.post(
        f"/api/v1/complaints/{cid}/appeals",
        headers=h_cit,
        json={"reason": "Supply pressure still below normal morning levels."},
    )
    assert ap_res.status_code == 201

    assert client.get("/api/v1/complaints/appeals", headers=h_cit).status_code == 403
    rws_appeals = client.get("/api/v1/complaints/appeals", headers=h_rws_head)
    assert rws_appeals.status_code == 200
    assert len(rws_appeals.json()) == 1
    eng_appeals = client.get("/api/v1/complaints/appeals", headers=h_eng_head)
    assert eng_appeals.status_code == 200
    assert eng_appeals.json() == []

    # Unscoped District Collector without jurisdiction_id gets empty user list (no leak)
    assert client.get("/api/v1/users", headers=h_unscoped_col).json() == []


def test_enhanced_frontend_assets_served(client: TestClient) -> None:
    html = client.get("/")
    assert html.status_code == 200
    assert "btn-ai-triage" in html.text
    assert "citizen-detail-panel" in html.text
    assert "ops-appeals-card" in html.text
    assert "aging-bars" in html.text

    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "triage-preview" in js.text
    assert "innerHTML" not in js.text.replace("Zero-innerHTML", "")
