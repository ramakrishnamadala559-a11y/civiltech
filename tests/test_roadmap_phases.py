"""Tests for CivicPulse AI 5-phase roadmap features."""

from __future__ import annotations

import json
import struct
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import UserRole
from app.db.base import utcnow
from app.db.models.complaint import CitizenTrackingToken, Complaint, TrackingTokenKind
from app.db.models.jurisdiction import Jurisdiction
from tests.conftest import auth_headers, create_user, get_category


def test_phase1_otp_validation_expiry_attempts_and_resend_cooldown(
    client: TestClient, db_session: Session
) -> None:
    cat = get_category(db_session, "DRINKING_WATER")
    res = client.post(
        "/api/v1/complaints",
        json={
            "title": "Main water line broken near Benz Circle",
            "description": "Continuous clean water wastage on road since 6 AM.",
            "category_id": str(cat.id),
            "citizen_name": "Srinivas Rao",
            "citizen_phone": "+919844441122",
        },
    )
    assert res.status_code == 201
    tn = res.json()["complaint"]["tracking_number"]

    # Non-numeric / short OTP rejected cleanly by validation
    bad_fmt = client.post(
        "/api/v1/tracking/otp/verify",
        json={"tracking_number": tn, "otp": "12AB"},
    )
    assert bad_fmt.status_code == 422

    # Request OTP returns structured metadata + sandbox preview in local sandbox mode
    req_res = client.post(
        "/api/v1/tracking/otp/request",
        json={"tracking_number": tn, "phone_last4": "1122"},
    )
    assert req_res.status_code == 200
    meta = req_res.json()
    assert meta["tracking_number"] == tn
    assert meta["masked_phone"].endswith("1122")
    assert meta["expires_in_seconds"] > 0
    assert meta["sandbox_otp"] and len(meta["sandbox_otp"]) == 6

    # Immediate resend enforces cooldown
    resend_early = client.post(
        "/api/v1/tracking/otp/resend",
        json={"tracking_number": tn, "phone_last4": "1122"},
    )
    assert resend_early.status_code == 429

    # Wrong OTP decrements remaining attempts and locks on max_attempts (5th try -> 429)
    for idx in range(4):
        bad_try = client.post(
            "/api/v1/tracking/otp/verify",
            json={"tracking_number": tn, "otp": "999999"},
        )
        assert bad_try.status_code == 401
        assert f"{4 - idx} attempt(s) remaining" in bad_try.json()["detail"]

    locked_try = client.post(
        "/api/v1/tracking/otp/verify",
        json={"tracking_number": tn, "otp": "999999"},
    )
    assert locked_try.status_code == 429

    # Request a fresh OTP after lockout, then simulate expiry
    req2 = client.post(
        "/api/v1/tracking/otp/request",
        json={"tracking_number": tn, "phone_last4": "1122"},
    )
    assert req2.status_code == 200
    otp2 = req2.json()["sandbox_otp"]
    token_row = db_session.execute(
        select(CitizenTrackingToken)
        .where(
            CitizenTrackingToken.token_kind == TrackingTokenKind.TRACKING_OTP.value,
            CitizenTrackingToken.is_revoked.is_(False),
        )
        .order_by(CitizenTrackingToken.created_at.desc())
        .limit(1)
    ).scalar_one()
    token_row.expires_at = utcnow() - timedelta(minutes=2)
    db_session.commit()

    exp_res = client.post(
        "/api/v1/tracking/otp/verify",
        json={"tracking_number": tn, "otp": otp2},
    )
    assert exp_res.status_code == 401
    assert "expired" in exp_res.json()["detail"].lower()


def test_phases_2_3_4_5_dashboard_pdf_reopen_ai_classification_and_district_analytics(
    client: TestClient, db_session: Session
) -> None:
    citizen = create_user(
        db_session,
        email="roadmap.cit@ap.gov.in",
        role=UserRole.CITIZEN,
        phone="+919877712345",
        full_name="Anitha Devi",
    )
    create_user(
        db_session,
        email="other.cit@ap.gov.in",
        role=UserRole.CITIZEN,
        phone="+919877799999",
    )
    energy_off = create_user(
        db_session,
        email="energy.ntr@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="ENERGY",
        jurisdiction_code="AP-NTR-VMC",
        full_name="Ramesh Energy AE",
    )
    create_user(
        db_session,
        email="nodal.roadmap@ap.gov.in",
        role=UserRole.STATE_NODAL_OFFICER,
        jurisdiction_code="AP",
    )
    h_cit = auth_headers(client, "roadmap.cit@ap.gov.in")
    h_other = auth_headers(client, "other.cit@ap.gov.in")
    h_off = auth_headers(client, "energy.ntr@ap.gov.in")
    h_nodal = auth_headers(client, "nodal.roadmap@ap.gov.in")

    # Phase 4: AI Classification & Automatic Department + Officer Assignment (no category_id passed)
    create_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Transformer spark and urgent power cut near Benz Circle",
            "description": (
                "High voltage electric transformer sparking with live wires and total outage."
            ),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert create_res.status_code == 201
    comp = create_res.json()["complaint"]
    claim_token = create_res.json()["claim_token"]
    comp_id = comp["id"]
    tn = comp["tracking_number"]
    assert "Energy" in comp["department_name"]
    assert comp["status"] == "ASSIGNED"
    assert comp["assigned_officer_id"] == str(energy_off.id)

    # Create a second complaint in Guntur to test District Analytics Filtering
    gnt_jur = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-GNT")
    ).scalar_one()
    ntr_jur = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-NTR")
    ).scalar_one()
    water_cat = get_category(db_session, "DRINKING_WATER")
    client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Guntur drinking water line leakage near bus stand",
            "description": "Heavy clean drinking water leakage on main street in Guntur.",
            "category_id": str(water_cat.id),
            "jurisdiction_id": str(gnt_jur.id),
        },
    )

    # Phase 2: Dashboard exposes officer details, expected resolution date & receipt token
    track_res = client.post(
        "/api/v1/tracking/claim",
        json={"tracking_number": tn, "claim_token": claim_token},
    )
    assert track_res.status_code == 200
    t_body = track_res.json()
    assert t_body["assigned_officer_name"] == "Ramesh Energy AE"
    assert t_body["assigned_officer_designation"] == "Department Officer"
    assert t_body["expected_resolution_date"] is not None
    assert t_body["sla_ack_due_at"] is not None
    assert t_body["receipt_token"]
    assert len(t_body["timeline"]) >= 1

    # Phase 3: PDF Acknowledgement (authenticated GET + public verified receipt POST)
    pdf_auth = client.get(f"/api/v1/complaints/{comp_id}/acknowledgement.pdf", headers=h_cit)
    assert pdf_auth.status_code == 200
    assert pdf_auth.headers["content-type"] == "application/pdf"
    assert pdf_auth.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_auth.content
    assert tn.encode("ascii") in pdf_auth.content

    pdf_pub = client.post(
        "/api/v1/tracking/acknowledgement.pdf",
        json={"tracking_number": tn, "receipt_token": t_body["receipt_token"]},
    )
    assert pdf_pub.status_code == 200
    assert pdf_pub.content.startswith(b"%PDF-1.4")

    # Reject invalid tracking PDF receipt download
    bad_pdf = client.post(
        "/api/v1/tracking/acknowledgement.pdf",
        json={"tracking_number": tn, "receipt_token": "invalid-receipt-token-0000"},
    )
    assert bad_pdf.status_code == 401

    # Phase 3: Citizen Reopening workflow (cannot reopen while open; can reopen once resolved)
    reopen_early = client.post(
        f"/api/v1/complaints/{comp_id}/reopen",
        headers=h_cit,
        json={"reason": "Trying to reopen before resolution should fail cleanly."},
    )
    assert reopen_early.status_code == 409

    # Officer resolves complaint
    res_update = client.patch(
        f"/api/v1/complaints/{comp_id}/status",
        headers=h_off,
        json={
            "status": "RESOLVED",
            "remarks": "Replaced blown fuse",
            "resolution_summary": "Transformer fuse replaced and supply restored.",
        },
    )
    assert res_update.status_code == 200

    # Unauthorized other citizen cannot reopen
    reopen_forbid = client.post(
        f"/api/v1/complaints/{comp_id}/reopen",
        headers=h_other,
        json={"reason": "Unauthorized third party attempting reopen."},
    )
    assert reopen_forbid.status_code == 403

    # Owning citizen reopens complaint
    reopen_ok = client.post(
        f"/api/v1/complaints/{comp_id}/reopen",
        headers=h_cit,
        json={"reason": "Power tripped again after 20 minutes on the same feeder line."},
    )
    assert reopen_ok.status_code == 200
    assert reopen_ok.json()["status"] == "REOPENED"

    # Phase 5: Officer dashboard filter (assigned_to_me) & District-level analytics filter
    mine_res = client.get("/api/v1/complaints?assigned_to_me=true", headers=h_off)
    assert mine_res.status_code == 200
    assert all(c["assigned_officer_id"] == str(energy_off.id) for c in mine_res.json())
    assert any(c["id"] == comp_id for c in mine_res.json())

    ntr_adv = client.get(
        f"/api/v1/analytics/advanced?jurisdiction_id={ntr_jur.id}", headers=h_nodal
    )
    assert ntr_adv.status_code == 200
    assert ntr_adv.json()["total_complaints"] == 1

    gnt_rep = client.get(
        f"/api/v1/analytics/live-report?format=json&jurisdiction_id={gnt_jur.id}",
        headers=h_nodal,
    )
    assert gnt_rep.status_code == 200
    assert gnt_rep.json()["jurisdiction_scope"] == "Guntur District"
    assert gnt_rep.json()["summary"]["total_complaints"] == 1

    # Verify DB entity count matches expectations for citizen sanity
    stored = db_session.get(Complaint, uuid.UUID(comp_id))
    assert stored is not None
    assert stored.citizen_id == citizen.id

    # Frontend UI checks across Phases 1-5 & Telugu i18n
    html = client.get("/").text
    for marker in (
        "btn-resend-tracking-otp",
        "otp-status-box",
        "btn-download-cit-pdf",
        "cit-reopen-form",
        "ops-kpi-strip",
        "ops-filter-mine",
        "analytics-district-filter",
    ):
        assert marker in html
    js = client.get("/static/app.js").text
    assert "downloadProtectedPdf" in js
    assert "btnDownloadPdf" in js
    assert "btnReopen" in js
    assert "renderAssignableStaffByRole" in js
    assert "my_submissions=true" in js


def test_any_member_raises_complaint_and_govt_selects_staff_by_role(
    client: TestClient, db_session: Session
) -> None:
    sec_off = create_user(
        db_session,
        email="sec.vmc@ap.gov.in",
        role=UserRole.SECRETARIAT_OFFICER,
        jurisdiction_code="AP-NTR-VMC",
        phone="+919866111111",
    )
    create_user(
        db_session,
        email="rws.gnt.off@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RWS",
        jurisdiction_code="AP-GNT",
        phone="+919866222222",
    )
    collector = create_user(
        db_session,
        email="col.ntr.staff@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-NTR",
        phone="+919866333333",
    )
    dept_off_ntr = create_user(
        db_session,
        email="maud.ntr@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="MAUD",
        jurisdiction_code="AP-NTR-VMC",
        phone="+919866444444",
    )
    create_user(
        db_session,
        email="member.citizen@ap.gov.in",
        role=UserRole.CITIZEN,
        phone="+919866555555",
    )

    h_sec = auth_headers(client, "sec.vmc@ap.gov.in")
    h_rws_off = auth_headers(client, "rws.gnt.off@ap.gov.in")
    h_col = auth_headers(client, "col.ntr.staff@ap.gov.in")
    san_cat = get_category(db_session, "SANITATION")

    # 1. Any member (e.g., an RWS Dept Officer in Guntur) can raise a personal complaint in NTR
    member_sub = client.post(
        "/api/v1/complaints",
        headers=h_rws_off,
        json={
            "title": "Garbage overflow outside Vijayawada colony",
            "description": "Municipal waste bin overflowing for 3 days in NTR district.",
            "category_id": str(san_cat.id),
            "latitude": 16.52,
            "longitude": 80.62,
        },
    )
    assert member_sub.status_code == 201
    cid = member_sub.json()["complaint"]["id"]

    # Member can list & view their own submission via my_submissions=true even across dept/district
    my_list = client.get("/api/v1/complaints?my_submissions=true", headers=h_rws_off)
    assert my_list.status_code == 200
    assert any(c["id"] == cid for c in my_list.json())
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_rws_off).status_code == 200

    # 2. Govt selects assignable staff filtered by role (Collector & Secretariat Officer can fetch)
    by_role_dept = client.get("/api/v1/users/assignable?role=DEPARTMENT_OFFICER", headers=h_col)
    assert by_role_dept.status_code == 200
    dept_ids = {u["id"] for u in by_role_dept.json()}
    assert str(dept_off_ntr.id) in dept_ids
    assert str(sec_off.id) not in dept_ids
    assert all(u["role"] == "DEPARTMENT_OFFICER" for u in by_role_dept.json())

    by_role_sec = client.get("/api/v1/users/assignable?role=SECRETARIAT_OFFICER", headers=h_sec)
    assert by_role_sec.status_code == 200
    assert any(u["id"] == str(sec_off.id) for u in by_role_sec.json())
    assert all(u["role"] == "SECRETARIAT_OFFICER" for u in by_role_sec.json())

    # 3. Assign staff with target_role check (mismatch -> 400, matching role -> 200)
    mismatch = client.post(
        f"/api/v1/complaints/{cid}/assign",
        headers=h_col,
        json={
            "officer_id": str(dept_off_ntr.id),
            "target_role": "SECRETARIAT_OFFICER",
            "reason": "Role mismatch validation test",
        },
    )
    assert mismatch.status_code == 400

    matched = client.post(
        f"/api/v1/complaints/{cid}/assign",
        headers=h_col,
        json={
            "officer_id": str(dept_off_ntr.id),
            "target_role": "DEPARTMENT_OFFICER",
            "reason": "Assigned MAUD Municipal officer based on role",
        },
    )
    assert matched.status_code == 200
    assert matched.json()["assigned_officer_id"] == str(dept_off_ntr.id)

    # Submitter (non-citizen member) resolves -> can submit feedback cleanly
    assert (
        client.patch(
            f"/api/v1/complaints/{cid}/status",
            headers=h_col,
            json={"status": "RESOLVED", "resolution_summary": "Waste cleared"},
        ).status_code
        == 200
    )
    fb_res = client.post(
        f"/api/v1/complaints/{cid}/feedback",
        headers=h_rws_off,
        json={"rating": 5, "feedback": "Prompt cleanup after role assignment"},
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["citizen_rating"] == 5

    # Unused reference check (collector was used via h_col)
    assert collector.id is not None

    # UI verification for role-based staff selector
    html = client.get("/").text
    assert "ops-assign-role" in html
    assert "ops-assign-officer" in html


def test_attach_images_when_raising_ticket_and_public_upload(
    client: TestClient, db_session: Session
) -> None:
    create_user(
        db_session,
        email="img.officer@ap.gov.in",
        role=UserRole.DEPARTMENT_OFFICER,
        department_code="RB",
        jurisdiction_code="AP-NTR-VMC",
    )
    h_off = auth_headers(client, "img.officer@ap.gov.in")
    road_cat = get_category(db_session, "ROADS_POTHOLES")

    # Construct valid minimal PNG with IHDR dimensions (1280x720)
    ihdr_data = struct.pack(">IIBBBBB", 1280, 720, 8, 2, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr_data + b"\x00" * 32

    payload = {
        "title": "Severe road crater near Vijayawada railway station",
        "description": "Large pothole filled with rainwater causing bike skids.",
        "category_id": str(road_cat.id),
        "latitude": 16.52,
        "longitude": 80.62,
        "citizen_name": "Kiran Kumar",
        "citizen_phone": "+919855112233",
    }

    # 1. Guest citizen raises ticket WITH 2 attached PNG images in a single request
    res = client.post(
        "/api/v1/complaints/with-images",
        data={"payload_json": json.dumps(payload)},
        files=[
            ("files", ("pothole_front.png", png_bytes, "image/png")),
            ("files", ("pothole_side.png", png_bytes, "image/png")),
        ],
    )
    assert res.status_code == 201
    body = res.json()
    assert body["uploaded_evidence_count"] == 2
    assert len(body["evidence_ids"]) == 2
    comp_id = body["complaint"]["id"]
    tn = body["complaint"]["tracking_number"]
    claim_token = body["claim_token"]

    # Officer can list, download, and run Photo AI on ticket's attached images
    ev_list = client.get(f"/api/v1/evidence/complaints/{comp_id}", headers=h_off)
    assert ev_list.status_code == 200
    assert len(ev_list.json()) == 2
    first_ev_id = ev_list.json()[0]["id"]
    dl = client.get(f"/api/v1/evidence/{first_ev_id}/download", headers=h_off)
    assert dl.status_code == 200
    assert dl.content.startswith(b"\x89PNG")

    # 2. Public follow-up upload via claim token succeeds; wrong token fails with 401
    bad_pub = client.post(
        "/api/v1/evidence/public-upload",
        data={"tracking_number": tn, "claim_token": "wrong-claim-token-123456"},
        files={"file": ("extra.png", png_bytes, "image/png")},
    )
    assert bad_pub.status_code == 401

    ok_pub = client.post(
        "/api/v1/evidence/public-upload",
        data={"tracking_number": tn, "claim_token": claim_token},
        files={"file": ("extra.png", png_bytes, "image/png")},
    )
    assert ok_pub.status_code == 201
    assert ok_pub.json()["scan_status"] == "CLEAN"

    # Frontend DOM & script checks for image upload & inline previews
    html = client.get("/").text
    assert "c-images" in html
    assert "c-image-previews" in html
    js = client.get("/static/app.js").text
    assert "/complaints/with-images" in js
    assert "FileReader" in js


def test_role_based_login_credentials_and_dev_presets(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    from app.cli.seed_role_accounts import (
        derive_dev_role_credential,
        get_dev_role_directory,
        seed_role_accounts,
    )
    from app.core.config import get_settings

    # 1. Seed all UserRole roles idempotently
    seeded1 = seed_role_accounts(db_session)
    assert len(seeded1) == len(UserRole)
    assert {r["role"] for r in seeded1} == {r.value for r in UserRole}
    seeded2 = seed_role_accounts(db_session)
    assert all(r["status"] == "existing" for r in seeded2)

    settings = get_settings()
    col_pwd = derive_dev_role_credential(settings, "DISTRICT_COLLECTOR")

    # 2. Login fails 403 when expected_role does not match account's actual role
    mismatch = client.post(
        "/api/v1/auth/login",
        json={
            "email": "collector.ntr@civicpulse.ap.gov.in",
            "password": col_pwd,
            "expected_role": "AUDITOR",
        },
    )
    assert mismatch.status_code == 403
    assert "Role mismatch" in mismatch.json()["detail"]

    # 3. Login succeeds 200 when expected_role matches
    ok_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "collector.ntr@civicpulse.ap.gov.in",
            "password": col_pwd,
            "expected_role": "DISTRICT_COLLECTOR",
        },
    )
    assert ok_login.status_code == 200
    assert ok_login.json()["user"]["role"] == "DISTRICT_COLLECTOR"

    # 4. Role credential presets exposed ONLY in development mode, hidden in production/test
    assert get_dev_role_directory(db_session) == []  # test app_env == "test"
    monkeypatch.setattr(settings, "app_env", "development")
    dev_presets = client.get("/api/v1/auth/role-credentials")
    assert dev_presets.status_code == 200
    assert len(dev_presets.json()) == len(UserRole)
    assert {r["role"] for r in dev_presets.json()} == {r.value for r in UserRole}

    monkeypatch.setattr(settings, "app_env", "production")
    prod_presets = client.get("/api/v1/auth/role-credentials")
    assert prod_presets.status_code == 200
    assert prod_presets.json() == []

    # Frontend DOM & script checks for role-based login & login-first landing
    html = client.get("/").text
    assert "l-role" in html
    assert "dev-role-creds-box" in html
    assert '<section id="view-auth" class="view-section"' in html
    assert '<section id="view-citizen" class="view-section hidden"' in html
    js = client.get("/static/app.js").text
    assert "loadRoleCredentials" in js
    assert "fillLoginForRole" in js
    assert "landingViewForRole" in js


def test_admin_body_tiers_jurisdiction_access_assignment_and_separate_roles(
    client: TestClient, db_session: Session
) -> None:
    # 1. Verify separate administrative body levels
    for lvl in ("DISTRICT", "MUNICIPAL_CORPORATION", "MUNICIPALITY", "GRAM_PANCHAYAT"):
        res = client.get(f"/api/v1/jurisdictions?level={lvl}")
        assert res.status_code == 200
        assert len(res.json()) >= 16

    vmc = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-NTR-VMC")
    ).scalar_one()
    gnt_mun = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-GNT-TNL")
    ).scalar_one()
    ntr_gp = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-NTR-GP1")
    ).scalar_one()

    create_user(
        db_session,
        email="cit.roles@ap.gov.in",
        role=UserRole.CITIZEN,
        phone="+919844110001",
    )
    gov_off = create_user(
        db_session,
        email="govt.official@ap.gov.in",
        role=UserRole.GOVERNMENT_OFFICIAL,
        jurisdiction_code="AP-NTR",
        phone="+919844110002",
    )
    create_user(
        db_session,
        email="dept.head.rb@ap.gov.in",
        role=UserRole.DEPARTMENT_HEAD,
        department_code="RB",
        jurisdiction_code="AP-NTR",
        phone="+919844110003",
    )
    create_user(
        db_session,
        email="col.ntr.adm@ap.gov.in",
        role=UserRole.DISTRICT_COLLECTOR,
        jurisdiction_code="AP-NTR",
        phone="+919844110004",
    )
    create_user(
        db_session,
        email="state.adm@ap.gov.in",
        role=UserRole.STATE_ADMIN,
        jurisdiction_code="AP",
        phone="+919844110005",
    )
    create_user(
        db_session,
        email="super.adm@ap.gov.in",
        role=UserRole.SUPER_ADMIN,
        jurisdiction_code="AP",
        phone="+919844110006",
    )

    h_cit = auth_headers(client, "cit.roles@ap.gov.in")
    h_gov = auth_headers(client, "govt.official@ap.gov.in")
    h_head = auth_headers(client, "dept.head.rb@ap.gov.in")
    h_col = auth_headers(client, "col.ntr.adm@ap.gov.in")
    h_state = auth_headers(client, "state.adm@ap.gov.in")
    h_super = auth_headers(client, "super.adm@ap.gov.in")

    # 2. Citizen submits road complaint in NTR (Vijayawada MC)
    road_cat = get_category(db_session, "ROADS_POTHOLES")
    c_res = client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Main road drainage & pothole near VMC office",
            "description": "Road damaged and flooded in Vijayawada Municipal Corporation.",
            "category_id": str(road_cat.id),
            "jurisdiction_id": str(vmc.id),
        },
    )
    assert c_res.status_code == 201
    cid = c_res.json()["complaint"]["id"]

    # GOVERNMENT_OFFICIAL cannot view/manage unassigned complaint -> 403 & empty queue
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_gov).status_code == 403
    assert len(client.get("/api/v1/complaints", headers=h_gov).json()) == 0

    # DEPARTMENT_HEAD monitors department complaints; DISTRICT_COLLECTOR monitors district-wide
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_head).status_code == 200
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_col).status_code == 200

    # Assign complaint to GOVERNMENT_OFFICIAL -> now GOVERNMENT_OFFICIAL can view & manage it
    assign_res = client.post(
        f"/api/v1/complaints/{cid}/assign",
        headers=h_col,
        json={"officer_id": str(gov_off.id), "reason": "Assigned to field Govt Official"},
    )
    assert assign_res.status_code == 200
    assert client.get(f"/api/v1/complaints/{cid}", headers=h_gov).status_code == 200
    assert (
        client.patch(
            f"/api/v1/complaints/{cid}/status",
            headers=h_gov,
            json={"status": "IN_PROGRESS", "remarks": "Work started on site"},
        ).status_code
        == 200
    )

    # 3. District Collector assigns jurisdiction access ONLY inside NTR
    # (VMC / GP allowed; Guntur blocked)
    ok_assign = client.post(
        "/api/v1/users/officials",
        headers=h_col,
        json={
            "email": "gp.ntr.official@ap.gov.in",
            "full_name": "Gram Panchayat Officer",
            "password": "StrongPass@2026!",
            "role": "GOVERNMENT_OFFICIAL",
            "jurisdiction_id": str(ntr_gp.id),
        },
    )
    assert ok_assign.status_code == 201
    gp_user_id = ok_assign.json()["id"]

    # Reassign user inside collector's jurisdiction (AP-NTR-GP1 -> AP-NTR-VMC Municipal Corp)
    ok_move = client.patch(
        f"/api/v1/users/{gp_user_id}",
        headers=h_col,
        json={"jurisdiction_id": str(vmc.id)},
    )
    assert ok_move.status_code == 200
    assert ok_move.json()["jurisdiction_id"] == str(vmc.id)

    # Blocked from moving user outside district into Guntur Municipality (Tenali)
    bad_move = client.patch(
        f"/api/v1/users/{gp_user_id}",
        headers=h_col,
        json={"jurisdiction_id": str(gnt_mun.id)},
    )
    assert bad_move.status_code == 403

    # STATE_ADMIN monitors statewide analytics & cannot provision SUPER_ADMIN; SUPER_ADMIN can
    assert client.get("/api/v1/analytics/advanced", headers=h_state).status_code == 200
    assert (
        client.post(
            "/api/v1/users/officials",
            headers=h_state,
            json={
                "email": "blocked.sa@ap.gov.in",
                "full_name": "Blocked SA",
                "password": "StrongPass@2026!",
                "role": "SUPER_ADMIN",
            },
        ).status_code
        == 403
    )
    ok_sa = client.post(
        "/api/v1/users/officials",
        headers=h_super,
        json={
            "email": "new.stateadmin@ap.gov.in",
            "full_name": "Second State Admin",
            "password": "StrongPass@2026!",
            "role": "STATE_ADMIN",
        },
    )
    assert ok_sa.status_code == 201

    # UI verification for body types, jurisdiction-based access assignment & roles
    html = client.get("/").text
    assert "uo-jur-level" in html
    assert "MUNICIPAL_CORPORATION" in html
    assert "MUNICIPALITY" in html
    assert "GRAM_PANCHAYAT" in html
    js = client.get("/static/app.js").text
    assert "populateAdminJurisdictionDropdown" in js
    assert "GOVERNMENT_OFFICIAL" in js
    assert "STATE_ADMIN" in js
