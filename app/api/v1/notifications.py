"""In-app notification inbox and read-state endpoints."""

from __future__ import annotations

import uuid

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


@router.get("", response_model=list[NotificationOut])
def list_my_notifications(
    unread_only: bool = Query(default=False),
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
    return [NotificationOut.model_validate(r) for r in rows]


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
