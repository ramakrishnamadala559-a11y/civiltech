"""Tests for GIS spatial routing, complaint workflow, SLA escalation, and appeals."""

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


def test_gis_routing_and_full_complaint_appeal_workflow(
    client: TestClient, db_session: Session
) -> None:
    # Create hierarchy of officials
    rws_vmc = create_user(
        db_session,
        email="rws.vmc@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-NTR-VMC",
    )
    rws_head = create_user(
        db_session,
        email="rws.head@ap.gov.in",
        role=UserRole.DEPARTMENT_HEAD,
        department_code="RWS",
        jurisdiction_code="AP",
    )
    create_user(
        db_session, email="vja.citizen@example.com", phone="+919844444444", role=UserRole.CITIZEN
    )

    # Verify GIS lookup hits AP-NTR-VMC (more specific than AP-NTR and AP)
    gis_res = client.get("/api/v1/gis/lookup?lat=16.52&lon=80.62")
    assert gis_res.status_code == 200
    assert gis_res.json()["matched"] is True
    assert gis_res.json()["jurisdiction"]["code"] == "AP-NTR-VMC"
    assert [j["code"] for j in gis_res.json()["hierarchy"]] == ["AP-NTR-VMC", "AP-NTR", "AP"]

    water_cat = get_category(db_session, "DRINKING_WATER")
    h_cit = auth_headers(client, "vja.citizen@example.com")
    create_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Main pipe burst near Benz Circle",
            "description": "Severe water wastage and road flooding near Benz Circle.",
            "category_id": str(water_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert create_res.status_code == 201
    comp = create_res.json()["complaint"]
    cid = comp["id"]
    assert comp["jurisdiction_name"] == "Vijayawada Municipal Corporation"
    assert comp["assigned_officer_id"] == str(rws_vmc.id)
    assert comp["status"] == "ASSIGNED"

    # Officer transitions ASSIGNED -> IN_PROGRESS -> RESOLVED
    h_off = auth_headers(client, "rws.vmc@ap.gov.in")
    st1 = client.patch(
        f"/api/v1/complaints/{cid}/status",
        headers=h_off,
        json={"status": "IN_PROGRESS", "remarks": "Repair crew dispatched."},
    )
    assert st1.status_code == 200
    assert st1.json()["status"] == "IN_PROGRESS"

    # Invalid direct jump IN_PROGRESS -> CLOSED is blocked (409)
    bad_jump = client.patch(
        f"/api/v1/complaints/{cid}/status",
        headers=h_off,
        json={"status": "CLOSED", "remarks": "Skip resolution"},
    )
    assert bad_jump.status_code == 409

    # Resolve
    st2 = client.patch(
        f"/api/v1/complaints/{cid}/status",
        headers=h_off,
        json={"status": "RESOLVED", "resolution_summary": "Valve replaced and supply restored."},
    )
    assert st2.status_code == 200
    assert st2.json()["status"] == "RESOLVED"

    # Citizen submits feedback & appeal
    fb = client.post(
        f"/api/v1/complaints/{cid}/feedback",
        headers=h_cit,
        json={"rating": 2, "feedback": "Pressure is still low in upper lanes."},
    )
    assert fb.status_code == 200
    assert fb.json()["citizen_rating"] == 2

    appeal_res = client.post(
        f"/api/v1/complaints/{cid}/appeals",
        headers=h_cit,
        json={"reason": "Water pressure remains insufficient after repair."},
    )
    assert appeal_res.status_code == 201
    appeal_id = appeal_res.json()["id"]

    # Department head upholds appeal and reopens complaint
    h_head = auth_headers(client, "rws.head@ap.gov.in")
    rev = client.post(
        f"/api/v1/complaints/appeals/{appeal_id}/review",
        headers=h_head,
        json={
            "status": "UPHELD",
            "decision_notes": "Reopening for pressure balancing inspection.",
            "reopen_complaint": True,
        },
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "UPHELD"

    reopened = client.get(f"/api/v1/complaints/{cid}", headers=h_head).json()
    assert reopened["status"] == "REOPENED"
    assert reopened["escalation_level"] == 1

    # Reassign to another officer and check assignment history
    rws_head_re = client.post(
        f"/api/v1/complaints/{cid}/assign",
        headers=h_head,
        json={"officer_id": str(rws_head.id), "reason": "Supervisory takeover"},
    )
    assert rws_head_re.status_code == 200
    assign_hist = client.get(f"/api/v1/complaints/{cid}/history/assignments", headers=h_head).json()
    assert len(assign_hist) == 2
    assert assign_hist[1]["reason"] == "Supervisory takeover"


def test_sla_warning_overdue_and_multi_level_escalation(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session,
        email="depthead.rb@ap.gov.in",
        role=UserRole.DEPARTMENT_HEAD,
        department_code="RB",
        jurisdiction_code="AP",
    )
    create_user(
        db_session,
        email="collector.gnt.sla@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-GNT",
    )
    create_user(
        db_session,
        email="nodal.ap@ap.gov.in",
        role=UserRole.STATE_NODAL_OFFICER,
        jurisdiction_code="AP",
    )
    rb_cat = get_category(db_session, "ROADS_POTHOLES")  # HIGH -> 48h SLA, L1@24h, L2@48h, L3@72h

    res = client.post(
        "/api/v1/complaints",
        json={
            "title": "Deep pothole near Guntur Bus Stand",
            "description": "Dangerous road crater causing traffic accidents.",
            "category_id": str(rb_cat.id),
            "latitude": 16.30,
            "longitude": 80.44,  # Guntur District
            "citizen_name": "Kiran Babu",
            "citizen_phone": "+919855555555",
        },
    )
    assert res.status_code == 201
    cid = uuid.UUID(res.json()["complaint"]["id"])

    # Simulate 38 hours elapsed (approaching 48h SLA >= 75%, past 24h L1 threshold)
    comp = db_session.get(Complaint, cid)
    assert comp is not None
    comp.created_at = utcnow() - timedelta(hours=38)
    comp.sla_due_at = comp.created_at + timedelta(hours=48)
    db_session.commit()

    stats1 = process_sla_escalations(db_session)
    assert stats1["warnings_sent"] >= 1
    assert stats1["escalated"] >= 1
    db_session.refresh(comp)
    assert comp.sla_warning_sent is True
    assert comp.escalation_level == 1
    assert comp.status == "ESCALATED"

    # Simulate 80 hours elapsed -> overdue & escalated to L3 State Nodal Officer
    comp.created_at = utcnow() - timedelta(hours=80)
    comp.sla_due_at = comp.created_at + timedelta(hours=48)
    db_session.commit()

    stats2 = process_sla_escalations(db_session)
    assert stats2["marked_overdue"] >= 1
    db_session.refresh(comp)
    assert comp.is_overdue is True
    assert comp.escalation_level == 3
