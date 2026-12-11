"""Authorization boundary tests: RBAC roles, department isolation, and jurisdiction scoping."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from tests.conftest import auth_headers, create_user, get_category


def test_citizen_isolation_and_rbac_boundaries(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="cit1@example.com", phone="+919811111111", role=UserRole.CITIZEN)
    create_user(db_session, email="cit2@example.com", phone="+919822222222", role=UserRole.CITIZEN)
    water_cat = get_category(db_session, "DRINKING_WATER")  # Department: RWS

    h1 = auth_headers(client, "cit1@example.com")
    h2 = auth_headers(client, "cit2@example.com")

    # Citizen 1 creates complaint in Vijayawada (NTR District)
    c_res = client.post(
        "/api/v1/complaints",
        headers=h1,
        json={
            "title": "Water contamination in Vijayawada Ward 5",
            "description": "Muddy water coming from municipal tap since 3 days.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert c_res.status_code == 201
    complaint_id = c_res.json()["complaint"]["id"]

    # Unauthenticated cannot access complaint detail or admin endpoints
    assert client.get(f"/api/v1/complaints/{complaint_id}").status_code == 401
    assert client.get("/api/v1/audit/logs").status_code == 401

    # Citizen 2 cannot view Citizen 1's complaint (IDOR blocked)
    assert client.get(f"/api/v1/complaints/{complaint_id}", headers=h2).status_code == 403
    assert (
        client.post(
            f"/api/v1/complaints/{complaint_id}/appeals",
            headers=h2,
            json={"reason": "Unauthorized appeal attempt"},
        ).status_code
        == 403
    )

    # Citizen cannot escalate or update status or view audit logs
    assert (
        client.patch(
            f"/api/v1/complaints/{complaint_id}/status",
            headers=h1,
            json={"status": "RESOLVED", "resolution_summary": "Self resolve attempt"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/audit/logs", headers=h1).status_code == 403


def test_department_and_district_jurisdiction_isolation(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session, email="cit_ntr@example.com", phone="+919833333333", role=UserRole.CITIZEN
    )
    create_user(
        db_session,
        email="energy.ntr@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="ENERGY",
        jurisdiction_code="AP-NTR",
    )
    create_user(
        db_session,
        email="rws.ntr@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-NTR",
    )
    create_user(
        db_session,
        email="collector.gnt@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-GNT",
    )
    create_user(
        db_session,
        email="collector.ntr@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-NTR",
    )
    create_user(
        db_session,
        email="auditor@ap.gov.in",
        role=UserRole.AUDITOR,
    )

    water_cat = get_category(db_session, "DRINKING_WATER")  # RWS
    h_cit = auth_headers(client, "cit_ntr@example.com")
    c_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Drinking water supply stopped in Vijayawada",
            "description": "No water supply for 48 hours in our street.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,  # Inside AP-NTR-VMC (child of AP-NTR)
        },
    )
    assert c_res.status_code == 201
    cid = c_res.json()["complaint"]["id"]

    # ENERGY officer in NTR cannot access RWS complaint
    h_energy = auth_headers(client, "energy.ntr@ap.gov.in")
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_energy).status_code == 403

    # Guntur District Collector cannot access NTR District complaint
    h_gnt = auth_headers(client, "collector.gnt@ap.gov.in")
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_gnt).status_code == 403

    # RWS officer in NTR CAN access RWS complaint in AP-NTR-VMC (descendant)
    h_rws = auth_headers(client, "rws.ntr@ap.gov.in")
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_rws).status_code == 200

    # NTR District Collector CAN access complaint in AP-NTR-VMC
    h_ntr = auth_headers(client, "collector.ntr@ap.gov.in")
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_ntr).status_code == 200

    # Auditor can read complaint (with PII masked) and audit logs, but cannot mutate status
    h_aud = auth_headers(client, "auditor@ap.gov.in")
    aud_detail = client.get(f"/api/v1/complaints/{cid}", headers=h_aud)
    assert aud_detail.status_code == 200
    assert aud_detail.json()["citizen_phone"] is None
    assert (
        client.patch(
            f"/api/v1/complaints/{cid}/status",
            headers=h_aud,
            json={"status": "RESOLVED", "resolution_summary": "Auditor cannot resolve"},
        ).status_code
        == 403
    )
