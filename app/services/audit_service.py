"""Immutable hash-chained audit logging and integrity verification."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.audit import AuditLog

GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    *,
    sequence_number: int,
    prev_hash: str,
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details_json: str,
) -> str:
    canonical = "|".join(
        [
            str(sequence_number),
            prev_hash,
            actor_id,
            actor_role,
            action,
            resource_type,
            resource_id,
            details_json,
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """Append an immutable, hash-chained audit log entry."""
    last_row = db.execute(
        select(AuditLog.sequence_number, AuditLog.entry_hash)
        .order_by(AuditLog.sequence_number.desc())
        .limit(1)
    ).first()

    if last_row is None:
        next_seq = 1
        prev_hash = GENESIS_HASH
    else:
        next_seq = int(last_row[0]) + 1
        prev_hash = str(last_row[1])

    details_json = json.dumps(details or {}, sort_keys=True, default=str)
    actor_id_str = str(actor_id) if actor_id else "SYSTEM"
    entry_hash = _compute_entry_hash(
        sequence_number=next_seq,
        prev_hash=prev_hash,
        actor_id=actor_id_str,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        details_json=details_json,
    )

    entry = AuditLog(
        sequence_number=next_seq,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
        request_id=request_id,
        details_json=details_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_chain(db: Session) -> tuple[bool, int, int | None, str]:
    """Verify full cryptographic continuity of the audit_logs hash chain."""
    rows = db.execute(select(AuditLog).order_by(AuditLog.sequence_number.asc())).scalars().all()

    total = len(rows)
    if total == 0:
        return True, 0, None, "Audit log is empty and valid."

    expected_prev = GENESIS_HASH
    expected_seq = 1
    for row in rows:
        if row.sequence_number != expected_seq:
            return (
                False,
                total,
                row.sequence_number,
                f"Sequence gap detected: expected {expected_seq}, got {row.sequence_number}",
            )
        if row.prev_hash != expected_prev:
            return (
                False,
                total,
                row.sequence_number,
                f"Previous hash mismatch at sequence {row.sequence_number}",
            )
        actor_id_str = str(row.actor_id) if row.actor_id else "SYSTEM"
        recomputed = _compute_entry_hash(
            sequence_number=row.sequence_number,
            prev_hash=row.prev_hash,
            actor_id=actor_id_str,
            actor_role=row.actor_role,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            details_json=row.details_json,
        )
        if row.entry_hash != recomputed:
            return (
                False,
                total,
                row.sequence_number,
                f"Entry hash tampered at sequence {row.sequence_number}",
            )
        expected_prev = row.entry_hash
        expected_seq += 1

    count = db.execute(select(func.count(AuditLog.id))).scalar_one()
    return True, int(count), None, f"Verified {count} immutable audit entries."
