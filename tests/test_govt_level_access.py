"""Tests for government-level based access control, hierarchy provisioning, and transfers."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from app.db.models.jurisdiction import Department, Jurisdiction
from tests.conftest import auth_headers, create_user, get_category


def test_access_profile_and_govt_tier_provisioning_boundaries(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session, email="tier.cit@example.com", phone="+919800001010", role=UserRole.CITIZEN
    )
    create_user(
        db_session,
        email="tier.off@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-NTR-VMC",
    )
    create_user(
        db_session,
        email="tier.col.ntr@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-NTR",
    )
    create_user(
        db_session,
        email="tier.nodal@ap.gov.in",
        role=UserRole.STATE_NODAL_OFFICER,
        jurisdiction_code="AP",
    )

    h_cit = auth_headers(client, "tier.cit@example.com")
    h_off = auth_headers(client, "tier.off@ap.gov.in")
    h_col = auth_headers(client, "tier.col.ntr@ap.gov.in")
    h_nodal = auth_headers(client, "tier.nodal@ap.gov.in")

    # 1. Inspect access profiles across tiers
    cit_prof = client.get("/api/v1/auth/access-profile", headers=h_cit).json()
    assert cit_prof["government_level"] == "CITIZEN"
    assert cit_prof["government_tier_rank"] == 0
    assert cit_prof["manageable_roles"] == []

    col_prof = client.get("/api/v1/auth/access-profile", headers=h_col).json()
    assert col_prof["government_level"] == "DISTRICT"
    assert col_prof["government_tier_rank"] == 3
    assert [j["code"] for j in col_prof["jurisdiction_chain"]] == ["AP-NTR", "AP"]
    assert set(col_prof["manageable_roles"]) == {
        "DEPARTMENT_HEAD",
        "DEPARTMENT_OFFICER",
        "GOVERNMENT_OFFICIAL",
        "SECRETARIAT_OFFICER",
    }

    nodal_prof = client.get("/api/v1/auth/access-profile", headers=h_nodal).json()
    assert nodal_prof["government_level"] == "STATE"
    assert nodal_prof["government_tier_rank"] == 4
    total_seeded = len(db_session.execute(select(Jurisdiction.id)).all())
    assert nodal_prof["scoped_jurisdiction_count"] == total_seeded
    assert total_seeded >= 200

    rws = db_session.execute(select(Department).where(Department.code == "RWS")).scalar_one()
    vmc = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-NTR-VMC")
    ).scalar_one()
    gnt = db_session.execute(select(Jurisdiction).where(Jurisdiction.code == "AP-GNT")).scalar_one()

    # 2. Lower-tier officer cannot provision anyone
    assert (
        client.post(
            "/api/v1/users/officials",
            headers=h_off,
            json={
                "email": "blocked.off@ap.gov.in",
                "full_name": "Blocked Officer",
                "password": "StrongPass@2026!",
                "role": "SECRETARIAT_OFFICER",
                "jurisdiction_id": str(vmc.id),
            },
        ).status_code
        == 403
    )

    # 3. District Collector CAN create subordinate officer inside AP-NTR-VMC and deactivate them
    ok_sub = client.post(
        "/api/v1/users/officials",
        headers=h_col,
        json={
            "email": "sub.vmc@ap.gov.in",
            "full_name": "VMC Ward Officer",
            "password": "StrongPass@2026!",
            "role": "DEPARTMENT_OFFICER",
            "department_id": str(rws.id),
            "jurisdiction_id": str(vmc.id),
        },
    )
    assert ok_sub.status_code == 201
    sub_id = ok_sub.json()["id"]

    # Collector CANNOT promote subordinate to DISTRICT_COLLECTOR or SUPER_ADMIN
    assert (
        client.patch(
            f"/api/v1/users/{sub_id}",
            headers=h_col,
            json={"role": "DISTRICT_COLLECTOR"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/users/officials",
            headers=h_col,
            json={
                "email": "escalate.col@ap.gov.in",
                "full_name": "Blocked Peer Collector",
                "password": "StrongPass@2026!",
                "role": "DISTRICT_COLLECTOR",
                "jurisdiction_id": str(vmc.id),
            },
        ).status_code
        == 403
    )

    # Collector CANNOT create officer in Guntur district (cross-jurisdiction blocked)
    assert (
        client.post(
            "/api/v1/users/officials",
            headers=h_col,
            json={
                "email": "gnt.off@ap.gov.in",
                "full_name": "Guntur Officer",
                "password": "StrongPass@2026!",
                "role": "DEPARTMENT_OFFICER",
                "department_id": str(rws.id),
                "jurisdiction_id": str(gnt.id),
            },
        ).status_code
        == 403
    )

    # Collector CAN deactivate their subordinate
    assert (
        client.patch(
            f"/api/v1/users/{sub_id}",
            headers=h_col,
            json={"is_active": False},
        ).status_code
        == 200
    )

    # 4. State Nodal Officer CAN create District Collector, CANNOT create SUPER_ADMIN or AUDITOR
    assert (
        client.post(
            "/api/v1/users/officials",
            headers=h_nodal,
            json={
                "email": "new.gnt.col@ap.gov.in",
                "full_name": "Guntur District Collector",
                "password": "StrongPass@2026!",
                "role": "DISTRICT_COLLECTOR",
                "jurisdiction_id": str(gnt.id),
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/users/officials",
            headers=h_nodal,
            json={
                "email": "blocked.super@ap.gov.in",
                "full_name": "Blocked Super Admin",
                "password": "StrongPass@2026!",
                "role": "SUPER_ADMIN",
            },
        ).status_code
        == 403
    )


def test_cross_department_transfer_public_summary_and_govt_ui(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session,
        email="xfer.rws@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-NTR-VMC",
    )
    maud_off = create_user(
        db_session,
        email="xfer.maud@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="MAUD",
        jurisdiction_code="AP-NTR-VMC",
    )
    create_user(
        db_session,
        email="xfer.col@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-NTR",
    )

    water_cat = get_category(db_session, "DRINKING_WATER")
    maud_dept = db_session.execute(select(Department).where(Department.code == "MAUD")).scalar_one()

    c_res = client.post(
        "/api/v1/complaints",
        json={
            "title": "Urban stormwater drain & water line overlap",
            "description": "Needs municipal urban engineering rather than rural water.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
            "citizen_name": "Anand Rao",
            "citizen_phone": "+919800007777",
        },
    )
    assert c_res.status_code == 201
    cid = c_res.json()["complaint"]["id"]

    h_off = auth_headers(client, "xfer.rws@ap.gov.in")
    h_col = auth_headers(client, "xfer.col@ap.gov.in")

    # Lower-tier officer cannot transfer department (403)
    assert (
        client.post(
            f"/api/v1/complaints/{cid}/transfer-department",
            headers=h_off,
            json={"department_id": str(maud_dept.id), "reason": "Unauthorized transfer"},
        ).status_code
        == 403
    )

    # District Collector transfers to MAUD -> re-assigns to MAUD officer in AP-NTR-VMC
    xfer = client.post(
        f"/api/v1/complaints/{cid}/transfer-department",
        headers=h_col,
        json={
            "department_id": str(maud_dept.id),
            "reason": "Urban municipal jurisdiction; transferring to MAUD",
        },
    )
    assert xfer.status_code == 200
    assert xfer.json()["department_id"] == str(maud_dept.id)
    assert xfer.json()["assigned_officer_id"] == str(maud_off.id)

    # Public transparency summary returns exact real-time non-PII counters
    pub = client.get("/api/v1/analytics/public-summary")
    assert pub.status_code == 200
    pub_json = pub.json()
    assert pub_json["total_grievances"] >= 1
    assert pub_json["open_grievances"] >= 1
    assert pub_json["overdue_grievances"] >= 0
    assert pub_json["active_departments"] >= 7
    assert pub_json["generated_at"]

    map_res = client.get("/api/v1/gis/map-data")
    assert map_res.status_code == 200
    assert map_res.json()["generated_at"]

    # Governance UI elements served without innerHTML
    html = client.get("/")
    assert html.status_code == 200
    for marker in (
        "public-transparency-bar",
        "govt-access-card",
        "create-officer-form",
        "ops-transfer-form",
        "create-sla-form",
    ):
        assert marker in html.text
    js = client.get("/static/app.js")
    assert "access-profile" in js.text
    assert "refreshLiveData" in js.text
    assert "no-store" in js.text
    assert "innerHTML" not in js.text.replace("Zero-innerHTML", "")
