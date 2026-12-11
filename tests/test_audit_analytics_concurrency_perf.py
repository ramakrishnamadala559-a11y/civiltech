"""Tests for immutable audit chain, analytics, CSV export safety, concurrency, and Alembic."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from alembic import command
from app.core.rbac import UserRole
from app.db.models.audit import AuditLog
from app.services.audit_service import verify_audit_chain
from tests.conftest import auth_headers, create_user, get_category


def test_audit_hash_chain_integrity_and_tamper_detection(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="auditor.chain@ap.gov.in", role=UserRole.AUDITOR)
    create_user(
        db_session, email="cit.chain@example.com", phone="+919888881111", role=UserRole.CITIZEN
    )
    cat = get_category(db_session, "PUBLIC_HEALTH")

    h_cit = auth_headers(client, "cit.chain@example.com")
    client.post(
        "/api/v1/complaints",
        headers=h_cit,
        json={
            "title": "Dengue fogging needed in Ward 8",
            "description": "Stagnant water breeding mosquitoes near school.",
            "category_id": str(cat.id),
        },
    )

    h_aud = auth_headers(client, "auditor.chain@ap.gov.in")
    verify_ok = client.get("/api/v1/audit/verify", headers=h_aud)
    assert verify_ok.status_code == 200
    assert verify_ok.json()["valid"] is True
    assert verify_ok.json()["total_entries"] >= 2

    # Simulate tampering on DB row (in PostgreSQL, trigger blocks this; verify hash detection)
    first_log = db_session.execute(
        select(AuditLog).order_by(AuditLog.sequence_number.asc()).limit(1)
    ).scalar_one()
    first_log.action = "TAMPERED_ACTION"
    db_session.commit()

    valid, _, broken_seq, _ = verify_audit_chain(db_session)
    assert valid is False
    assert broken_seq == 1


def test_analytics_and_csv_formula_injection_protection(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="state.nodal@ap.gov.in", role=UserRole.STATE_NODAL_OFFICER)
    cat = get_category(db_session, "ROADS_POTHOLES")

    # Submit a complaint whose title starts with '=' (CSV formula injection vector)
    client.post(
        "/api/v1/complaints",
        json={
            "title": "=cmd|' /C calc'!A0 Pothole report",
            "description": "Road damaged near highway toll gate.",
            "category_id": str(cat.id),
            "citizen_name": "Test Citizen",
            "citizen_phone": "+919899990000",
        },
    )

    h_nodal = auth_headers(client, "state.nodal@ap.gov.in")
    dash = client.get("/api/v1/analytics/dashboard", headers=h_nodal)
    assert dash.status_code == 200
    assert dash.json()["total_complaints"] >= 1

    csv_resp = client.get("/api/v1/analytics/export.csv", headers=h_nodal)
    assert csv_resp.status_code == 200
    assert "'=cmd|" in csv_resp.text
    # Ensure private citizen phone is NOT exported in CSV
    assert "9899990000" not in csv_resp.text


def test_concurrent_complaint_submissions_and_latency(
    client: TestClient, db_session: Session
) -> None:
    cat = get_category(db_session, "SANITATION")

    def _submit(i: int) -> tuple[int, str, float]:
        t0 = time.perf_counter()
        resp = client.post(
            "/api/v1/complaints",
            json={
                "title": f"Concurrent sanitation issue #{i}",
                "description": f"Automated concurrency verification grievance number {i}.",
                "category_id": str(cat.id),
                "citizen_name": f"Citizen {i}",
                "citizen_phone": f"+91980000{i:04d}",
            },
        )
        dt = time.perf_counter() - t0
        tn = resp.json()["complaint"]["tracking_number"] if resp.status_code == 201 else ""
        return resp.status_code, tn, dt

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_submit, range(12)))

    statuses = [r[0] for r in results]
    tracking_numbers = [r[1] for r in results]
    latencies = [r[2] for r in results]

    assert all(s == 201 for s in statuses), f"Unexpected statuses: {statuses}"
    assert len(set(tracking_numbers)) == 12
    assert max(latencies) < 5.0


def test_alembic_upgrade_and_downgrade_sqlite(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "alembic_verify.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    from app.core.config import get_settings

    get_settings.cache_clear()
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    get_settings.cache_clear()
