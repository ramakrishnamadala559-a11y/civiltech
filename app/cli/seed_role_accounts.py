"""Seed role-based AP CivicPulse login accounts for local development and QA."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rbac import UserRole, get_govt_level
from app.core.security import hash_password, validate_password_strength, verify_password
from app.db.models.jurisdiction import Department, Jurisdiction
from app.db.models.user import User
from app.db.session import get_session_factory
from app.services.audit_service import record_audit_event

ROLE_ACCOUNT_SPECS: list[dict[str, Any]] = [
    {
        "role": UserRole.CITIZEN.value,
        "label": "Citizen (Submit & Track)",
        "email": "citizen@civicpulse.ap.gov.in",
        "full_name": "Anitha Devi (Citizen)",
        "phone": "+919848010001",
        "designation": "Citizen Member",
        "department_code": None,
        "jurisdiction_code": None,
    },
    {
        "role": UserRole.GOVERNMENT_OFFICIAL.value,
        "label": "Government Official (Assigned)",
        "email": "official.ntr@civicpulse.ap.gov.in",
        "full_name": "Suresh Government Official",
        "phone": "+919848010009",
        "designation": "Assigned Grievance Officer",
        "department_code": "MAUD",
        "jurisdiction_code": "AP-NTR-VMC",
    },
    {
        "role": UserRole.SECRETARIAT_OFFICER.value,
        "label": "Secretariat Officer (Ward/Village)",
        "email": "secretariat@civicpulse.ap.gov.in",
        "full_name": "Lakshmi Kumari",
        "phone": "+919848010002",
        "designation": "Ward Administrative Secretary",
        "department_code": None,
        "jurisdiction_code": "AP-NTR-VMC",
    },
    {
        "role": UserRole.DEPARTMENT_OFFICER.value,
        "label": "Department Officer (Mandal/ULB)",
        "email": "officer.energy@civicpulse.ap.gov.in",
        "full_name": "Ramesh Babu",
        "phone": "+919848010003",
        "designation": "Assistant Engineer (Energy)",
        "department_code": "ENERGY",
        "jurisdiction_code": "AP-NTR-VMC",
    },
    {
        "role": UserRole.DEPARTMENT_HEAD.value,
        "label": "Department Head (District)",
        "email": "head.energy@civicpulse.ap.gov.in",
        "full_name": "Venkateswara Rao",
        "phone": "+919848010004",
        "designation": "District Energy Head",
        "department_code": "ENERGY",
        "jurisdiction_code": "AP-NTR",
    },
    {
        "role": UserRole.DISTRICT_COLLECTOR.value,
        "label": "District Collector (NTR)",
        "email": "collector.ntr@civicpulse.ap.gov.in",
        "full_name": "Dr. Srijana Collector",
        "phone": "+919848010005",
        "designation": "District Collector & Magistrate",
        "department_code": None,
        "jurisdiction_code": "AP-NTR",
    },
    {
        "role": UserRole.STATE_ADMIN.value,
        "label": "State Admin (Statewide)",
        "email": "stateadmin@civicpulse.ap.gov.in",
        "full_name": "Srinivas State Admin IAS",
        "phone": "+919848010010",
        "designation": "State Grievance Administrator",
        "department_code": None,
        "jurisdiction_code": "AP",
    },
    {
        "role": UserRole.STATE_NODAL_OFFICER.value,
        "label": "State Nodal Officer (AP)",
        "email": "nodal.ap@civicpulse.ap.gov.in",
        "full_name": "Prabhakar Reddy IAS",
        "phone": "+919848010006",
        "designation": "State Grievance Nodal Officer",
        "department_code": None,
        "jurisdiction_code": "AP",
    },
    {
        "role": UserRole.AUDITOR.value,
        "label": "State Auditor",
        "email": "auditor@civicpulse.ap.gov.in",
        "full_name": "K. Narayana Audit",
        "phone": "+919848010007",
        "designation": "Principal Audit Officer",
        "department_code": None,
        "jurisdiction_code": "AP",
    },
    {
        "role": UserRole.SUPER_ADMIN.value,
        "label": "Super Admin",
        "email": "admin@civicpulse.ap.gov.in",
        "full_name": "AP State Platform Admin",
        "phone": "+919848010008",
        "designation": "Chief System Administrator",
        "department_code": None,
        "jurisdiction_code": "AP",
    },
]


def derive_dev_role_credential(settings: Settings, role_name: str) -> str:
    """Derive a deterministic strong 14-char local dev passcode without hardcoded literals."""
    digest = hmac.new(
        settings.hmac_secret_key.encode("utf-8"),
        f"civicpulse_role_cred:{role_name}".encode(),
        hashlib.sha256,
    ).hexdigest()[:10]
    return f"Cp@{digest}!9A"


def seed_role_accounts(
    db: Session, *, custom_passcode: str | None = None
) -> list[dict[str, str | None]]:
    """Create standard role-based accounts if they do not already exist."""
    settings = get_settings()
    if custom_passcode:
        errs = validate_password_strength(custom_passcode)
        if errs:
            raise ValueError("; ".join(errs))

    results: list[dict[str, str | None]] = []
    for spec in ROLE_ACCOUNT_SPECS:
        email = str(spec["email"]).lower()
        existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        passcode = custom_passcode or derive_dev_role_credential(settings, spec["role"])
        if existing:
            results.append(
                {
                    "role": existing.role,
                    "email": existing.email,
                    "status": "existing",
                    "department": spec["department_code"],
                    "jurisdiction": spec["jurisdiction_code"],
                }
            )
            continue

        dept_id = None
        if spec["department_code"]:
            dept = db.execute(
                select(Department).where(Department.code == spec["department_code"])
            ).scalar_one_or_none()
            dept_id = dept.id if dept else None

        jur_id = None
        if spec["jurisdiction_code"]:
            jur = db.execute(
                select(Jurisdiction).where(Jurisdiction.code == spec["jurisdiction_code"])
            ).scalar_one_or_none()
            jur_id = jur.id if jur else None

        user = User(
            email=email,
            phone=spec["phone"],
            full_name=spec["full_name"],
            designation=spec["designation"],
            password_hash=hash_password(passcode),
            role=spec["role"],
            department_id=dept_id,
            jurisdiction_id=jur_id,
            is_active=True,
            is_email_verified=True,
            is_phone_verified=True,
        )
        db.add(user)
        db.flush()
        record_audit_event(
            db,
            actor_id=user.id,
            actor_role=user.role,
            action="ROLE_ACCOUNT_SEEDED",
            resource_type="user",
            resource_id=str(user.id),
            details={"role": user.role, "email": user.email},
        )
        results.append(
            {
                "role": user.role,
                "email": user.email,
                "status": "created",
                "department": spec["department_code"],
                "jurisdiction": spec["jurisdiction_code"],
            }
        )
    db.commit()
    return results


_DEV_CRED_VERIFY_CACHE: dict[tuple[str, str, str], bool] = {}


def get_dev_role_directory(db: Session) -> list[dict[str, str | None]]:
    """Return role login presets ONLY in development mode for accounts matching dev credentials."""
    settings = get_settings()
    if settings.app_env != "development":
        return []

    target_emails = [str(spec["email"]).lower() for spec in ROLE_ACCOUNT_SPECS]
    users_by_email = {
        u.email.lower(): u
        for u in db.execute(select(User).where(User.email.in_(target_emails))).scalars().all()
    }

    out: list[dict[str, str | None]] = []
    for spec in ROLE_ACCOUNT_SPECS:
        user = users_by_email.get(str(spec["email"]).lower())
        if not user or not user.is_active or user.mfa_enabled:
            continue
        derived = derive_dev_role_credential(settings, spec["role"])
        cache_key = (user.email.lower(), user.password_hash, derived)
        verified = _DEV_CRED_VERIFY_CACHE.get(cache_key)
        if verified is None:
            verified = verify_password(derived, user.password_hash)
            _DEV_CRED_VERIFY_CACHE[cache_key] = verified
        if not verified:
            continue
        out.append(
            {
                "role": user.role,
                "government_level": get_govt_level(user.role).value,
                "label": spec["label"],
                "full_name": user.full_name,
                "email": user.email,
                "passcode": derived,
                "department": spec["department_code"],
                "jurisdiction": spec["jurisdiction_code"],
            }
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed role-based login credentials")
    parser.add_argument(
        "--passcode",
        default=None,
        help="Optional uniform strong password (otherwise derived per role)",
    )
    args = parser.parse_args()
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        rows = seed_role_accounts(db, custom_passcode=args.passcode)
        print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
