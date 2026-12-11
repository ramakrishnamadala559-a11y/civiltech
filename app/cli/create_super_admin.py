"""Bootstrap an initial Super Admin account for CivicPulse AI."""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.rbac import UserRole
from app.core.security import hash_password, validate_password_strength
from app.db.models.user import User
from app.db.session import get_session_factory
from app.services.audit_service import record_audit_event


def main() -> None:
    parser = argparse.ArgumentParser(description="Create initial Super Admin account")
    parser.add_argument("--email", required=True, help="Super Admin email")
    parser.add_argument("--full-name", required=True, help="Full name")
    parser.add_argument("--phone", default=None, help="Phone number")
    parser.add_argument("--password", default=None, help="Password (or prompt interactively)")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Enter Super Admin password: ")
    errors = validate_password_strength(password)
    if errors:
        print("Password rejected:", "; ".join(errors), file=sys.stderr)
        sys.exit(1)

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        existing = db.execute(
            select(User).where(User.email == args.email.lower())
        ).scalar_one_or_none()
        if existing:
            print(f"User {args.email} already exists.", file=sys.stderr)
            sys.exit(1)

        admin = User(
            email=args.email.lower(),
            phone=args.phone,
            full_name=args.full_name,
            password_hash=hash_password(password),
            role=UserRole.SUPER_ADMIN.value,
            is_active=True,
            is_email_verified=True,
            is_phone_verified=bool(args.phone),
        )
        db.add(admin)
        db.flush()
        record_audit_event(
            db,
            actor_id=admin.id,
            actor_role=admin.role,
            action="BOOTSTRAP_SUPER_ADMIN_CREATED",
            resource_type="user",
            resource_id=str(admin.id),
        )
        db.commit()
        print(f"Created Super Admin: {admin.email} (id={admin.id})")


if __name__ == "__main__":
    main()
