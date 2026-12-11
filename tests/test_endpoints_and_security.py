"""Additional API integration and security header/comment/admin endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from tests.conftest import auth_headers, create_user, get_category


def test_observability_frontend_and_security_headers(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["state"] == "AP"
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in health.headers["Content-Security-Policy"]

    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    metrics = client.get("/api/v1/metrics")
    assert metrics.status_code == 200
    assert "civicpulse_http_requests_total" in metrics.text

    index = client.get("/")
    assert index.status_code == 200
    assert "CivicPulse AI" in index.text


def test_admin_user_lifecycle_sla_gis_comments_and_notifications(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="super@ap.gov.in", role=UserRole.SUPER_ADMIN)
    create_user(
        db_session,
        email="cit.comm@example.com",
        phone="+919800001234",
        role=UserRole.CITIZEN,
    )
    h_super = auth_headers(client, "super@ap.gov.in")
    h_cit = auth_headers(client, "cit.comm@example.com")

    # 1. Super Admin creates an official officer
    depts = client.get("/api/v1/departments").json()
    maud = next(d for d in depts if d["code"] == "MAUD")
    jurs = client.get("/api/v1/jurisdictions?level=DISTRICT").json()
    gnt = next(j for j in jurs if j["code"] == "AP-GNT")

    off_res = client.post(
        "/api/v1/users/officials",
        headers=h_super,
        json={
            "email": "maud.gnt@ap.gov.in",
            "phone": "+919800005555",
            "full_name": "Guntur Municipal Officer",
            "password": "OfficerStrong@2026!",
            "role": "DEPARTMENT_OFFICER",
            "department_id": maud["id"],
            "jurisdiction_id": gnt["id"],
            "employee_code": "AP-MAUD-101",
            "designation": "Municipal Engineer",
        },
    )
    assert off_res.status_code == 201
    off_id = off_res.json()["id"]
    h_off = auth_headers(client, "maud.gnt@ap.gov.in", "OfficerStrong@2026!")

    # 2. SLA policy creation & escalation trigger endpoint
    sla_res = client.post(
        "/api/v1/sla/policies",
        headers=h_super,
        json={
            "name": "MAUD Guntur High Priority",
            "department_id": maud["id"],
            "jurisdiction_id": gnt["id"],
            "priority": "HIGH",
            "acknowledgement_hours": 4,
            "resolution_hours": 24,
            "escalation_l1_hours": 12,
            "escalation_l2_hours": 24,
            "escalation_l3_hours": 48,
        },
    )
    assert sla_res.status_code == 201
    assert len(client.get("/api/v1/sla/policies", headers=h_super).json()) >= 5
    assert client.post("/api/v1/sla/process-escalations", headers=h_super).status_code == 200

    # 3. GIS import endpoint
    gis_imp = client.post(
        "/api/v1/gis/import",
        headers=h_super,
        json={
            "dataset_name": "Test Ward Polygon",
            "source_name": "TEST_FIXTURE",
            "license_name": "NON_AUTHORITATIVE_TEST",
            "is_authoritative": False,
            "feature_collection": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "code": "AP-GNT-W1",
                            "name": "Guntur Ward 1",
                            "level": "WARD_SECRETARIAT",
                            "parent_code": "AP-GNT",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [
                                    [80.40, 16.28],
                                    [80.46, 16.28],
                                    [80.46, 16.33],
                                    [80.40, 16.33],
                                    [80.40, 16.28],
                                ]
                            ],
                        },
                    }
                ],
            },
        },
    )
    assert gis_imp.status_code == 201
    assert gis_imp.json()["feature_count"] == 1
    assert len(client.get("/api/v1/gis/imports", headers=h_super).json()) >= 1

    # 4. Internal officer comments are hidden from citizens
    cat = get_category(db_session, "SANITATION")
    c_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Drainage overflow in Guntur Ward 1",
            "description": "Stormwater drain blocked near main market lane.",
            "category_id": str(cat.id),
            "latitude": 16.30,
            "longitude": 80.43,
        },
    )
    cid = c_res.json()["complaint"]["id"]

    assert (
        client.post(
            f"/api/v1/complaints/{cid}/comments",
            headers=h_off,
            json={"body": "Internal inspection note: contractor delay.", "is_internal": True},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/complaints/{cid}/comments",
            headers=h_off,
            json={"body": "Public update: desilting team scheduled.", "is_internal": False},
        ).status_code
        == 201
    )

    cit_comments = client.get(f"/api/v1/complaints/{cid}/comments", headers=h_cit).json()
    assert len(cit_comments) == 1
    assert cit_comments[0]["is_internal"] is False

    off_comments = client.get(f"/api/v1/complaints/{cid}/comments", headers=h_off).json()
    assert len(off_comments) == 2

    # 5. Notifications inbox read/read-all
    notifs = client.get("/api/v1/notifications", headers=h_off).json()
    assert len(notifs) >= 1
    assert (
        client.post(f"/api/v1/notifications/{notifs[0]['id']}/read", headers=h_off).status_code
        == 200
    )
    assert client.post("/api/v1/notifications/read-all", headers=h_off).status_code == 200

    # 6. Admin deactivation immediately revokes officer sessions
    deact = client.patch(
        f"/api/v1/users/{off_id}",
        headers=h_super,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert client.get("/api/v1/auth/me", headers=h_off).status_code == 401
