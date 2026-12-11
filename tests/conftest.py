"""Pytest fixtures providing isolated DB, storage, seeded AP reference data, and test client."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli.seed_ap_reference import seed_reference_data
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.jurisdiction import Department, GrievanceCategory, Jurisdiction
from app.db.models.user import User
from app.db.session import get_engine, get_session_factory, reset_engine
from app.main import create_app


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_civicpulse.db"
    evidence_dir = tmp_path / "evidence"
    quarantine_dir = tmp_path / "quarantine"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-at-least-32-chars-long")
    monkeypatch.setenv("HMAC_SECRET_KEY", "test-hmac-secret-key-at-least-32-chars-long")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(evidence_dir))
    monkeypatch.setenv("QUARANTINE_STORAGE_DIR", str(quarantine_dir))
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("SMS_PROVIDER", "sandbox")
    monkeypatch.setenv("EMAIL_PROVIDER", "sandbox")
    monkeypatch.setenv("PUSH_PROVIDER", "sandbox")
    monkeypatch.setenv("MALWARE_SCANNER_BACKEND", "signature_fallback")

    get_settings.cache_clear()
    reset_engine()
    limiter.enabled = False
    yield tmp_path
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture()
def db_session(test_env: Path) -> Generator[Session, None, None]:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        seed_reference_data(session, include_synthetic_boundaries=True)
        yield session


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()
    with TestClient(app) as c:
        yield c


def create_user(
    db: Session,
    *,
    email: str,
    role: UserRole,
    full_name: str = "Test User",
    phone: str | None = None,
    password: str = "StrongPass@2026!",
    department_code: str | None = None,
    jurisdiction_code: str | None = None,
) -> User:
    from sqlalchemy import select

    dept_id = None
    if department_code:
        dept = db.execute(select(Department).where(Department.code == department_code)).scalar_one()
        dept_id = dept.id

    jur_id = None
    if jurisdiction_code:
        jur = db.execute(
            select(Jurisdiction).where(Jurisdiction.code == jurisdiction_code)
        ).scalar_one()
        jur_id = jur.id

    user = User(
        email=email.lower(),
        phone=phone,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role.value,
        department_id=dept_id,
        jurisdiction_id=jur_id,
        is_active=True,
        is_email_verified=True,
        is_phone_verified=bool(phone),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def auth_headers(
    client: TestClient, email: str, password: str = "StrongPass@2026!"
) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def get_category(db: Session, code: str = "DRINKING_WATER") -> GrievanceCategory:
    from sqlalchemy import select

    return db.execute(select(GrievanceCategory).where(GrievanceCategory.code == code)).scalar_one()
