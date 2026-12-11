"""In-app notification inbox, smart digest classification, and read-state endpoints."""

from __future__ import annotations

import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.base import utcnow
from app.db.models.notification import Notification, NotificationChannel
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.admin import NotificationOut

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def classify_notification(subject: str, body: str) -> tuple[str, str]:
    """Classify a notification into (smart_category, urgency_level)."""
    text = f"{subject} {body}".lower()
    if "sla warning" in text or "overdue" in text or "breach" in text:
        return "SLA_ALERT", "HIGH"
    if "escalat" in text:
        return "ESCALATION", "HIGH"
    if "assigned" in text or "transferred" in text:
        return "ASSIGNMENT", "MEDIUM"
    if "status" in text or "resolved" in text or "reopened" in text or "->" in subject:
        return "STATUS_UPDATE", "INFO"
    return "GENERAL", "INFO"


@router.get("", response_model=list[NotificationOut])
def list_my_notifications(
    unread_only: bool = Query(default=False),
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    q = select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.channel == NotificationChannel.IN_APP.value,
    )
    if unread_only:
        q = q.where(Notification.is_read.is_(False))
    rows = db.execute(q.order_by(Notification.created_at.desc()).limit(100)).scalars().all()
    if category:
        target_cat = category.upper()
        rows = [r for r in rows if classify_notification(r.subject, r.body)[0] == target_cat]
    return [NotificationOut.model_validate(r) for r in rows]


@router.get("/smart-digest")
def get_smart_notification_digest(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return prioritized notifications grouped by smart category with unread digest summary."""
    rows = (
        db.execute(
            select(Notification)
            .where(
                Notification.user_id == current_user.id,
                Notification.channel == NotificationChannel.IN_APP.value,
            )
            .order_by(Notification.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )

    unread_by_cat: dict[str, int] = defaultdict(int)
    high_priority_unread = 0
    enriched: list[dict] = []

    for r in rows:
        cat, urgency = classify_notification(r.subject, r.body)
        if not r.is_read:
            unread_by_cat[cat] += 1
            if urgency == "HIGH":
                high_priority_unread += 1
        item = NotificationOut.model_validate(r).model_dump(mode="json")
        item["smart_category"] = cat
        item["urgency"] = urgency
        enriched.append(item)

    # Sort unread HIGH urgency items first, preserving newest order inside tier
    urgency_rank = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
    enriched.sort(
        key=lambda x: (x["is_read"], urgency_rank.get(x["urgency"], 2)),
    )

    total_unread = sum(unread_by_cat.values())
    parts: list[str] = []
    if high_priority_unread:
        parts.append(f"{high_priority_unread} urgent SLA/escalation alert(s)")
    if unread_by_cat.get("ASSIGNMENT"):
        parts.append(f"{unread_by_cat['ASSIGNMENT']} assignment(s)")
    if unread_by_cat.get("STATUS_UPDATE"):
        parts.append(f"{unread_by_cat['STATUS_UPDATE']} status update(s)")
    if parts:
        summary = "You have " + ", ".join(parts) + "."
    elif total_unread == 0:
        summary = "All caught up — no unread notifications."
    else:
        summary = f"{total_unread} unread notification(s)."

    return {
        "total_unread": total_unread,
        "high_priority_unread": high_priority_unread,
        "unread_by_category": dict(unread_by_cat),
        "digest_summary": summary,
        "items": enriched[:30],
    }


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    notif = db.get(Notification, notification_id)
    if not notif or notif.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    notif.is_read = True
    notif.read_at = utcnow()
    db.commit()
    db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.post("/mark-category-read")
def mark_category_read(
    category: str = Query(..., min_length=2, max_length=40),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    target_cat = category.upper()
    rows = (
        db.execute(
            select(Notification).where(
                Notification.user_id == current_user.id,
                Notification.channel == NotificationChannel.IN_APP.value,
                Notification.is_read.is_(False),
            )
        )
        .scalars()
        .all()
    )
    now = utcnow()
    marked = 0
    for row in rows:
        if classify_notification(row.subject, row.body)[0] == target_cat:
            row.is_read = True
            row.read_at = now
            marked += 1
    db.commit()
    return {"marked_read": marked}


@router.post("/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    rows = (
        db.execute(
            select(Notification).where(
                Notification.user_id == current_user.id,
                Notification.channel == NotificationChannel.IN_APP.value,
                Notification.is_read.is_(False),
            )
        )
        .scalars()
        .all()
    )
    now = utcnow()
    for row in rows:
        row.is_read = True
        row.read_at = now
    db.commit()
    return {"marked_read": len(rows)}
