"""WhatsApp Business / Bot webhook and interactive citizen intake integration."""

from __future__ import annotations

import hmac
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.limiter import limiter
from app.db.models.jurisdiction import GrievanceCategory
from app.db.models.notification import NotificationChannel
from app.db.session import get_db
from app.schemas.complaint import ComplaintCreateRequest
from app.services import complaint_service
from app.services.notification_service import dispatch_notification
from app.services.triage_service import analyze_grievance_triage

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp Integration"])
settings = get_settings()

_TRACK_RE = re.compile(r"(AP-CP-\d{4}-[A-F0-9]{6})", re.IGNORECASE)


class WhatsAppInboundMessage(BaseModel):
    from_phone: str = Field(..., pattern=r"^\+?[0-9]{10,15}$")
    sender_name: str = Field(default="WhatsApp Citizen", min_length=2, max_length=150)
    message: str = Field(..., min_length=2, max_length=4000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)


@router.get("/webhook")
def verify_meta_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> Response:
    """Verify Meta WhatsApp Cloud API webhook subscription challenge."""
    cfg = get_settings()
    if (
        hub_mode == "subscribe"
        and cfg.whatsapp_webhook_secret
        and hmac.compare_digest(hub_verify_token, cfg.whatsapp_webhook_secret)
    ):
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="Invalid WhatsApp webhook verification token"
    )


def _process_inbound_whatsapp(
    db: Session,
    *,
    payload: WhatsAppInboundMessage,
    ip_address: str | None = None,
) -> dict:
    msg = payload.message.strip()
    upper = msg.upper()

    if upper in {"HELP", "HI", "HELLO", "MENU", "START"}:
        reply = (
            "Welcome to CivicPulse AI (Andhra Pradesh). "
            "Send your civic issue directly to register a grievance, or send "
            "'TRACK AP-CP-2026-XXXXXX' to check status."
        )
        dispatch_notification(
            db,
            user_id=None,
            complaint_id=None,
            channel=NotificationChannel.WHATSAPP,
            subject="CivicPulse WhatsApp Help",
            body=reply,
            recipient_address=payload.from_phone,
        )
        db.commit()
        return {"action": "HELP", "reply": reply}

    track_match = _TRACK_RE.search(upper)
    if upper.startswith("TRACK") or track_match:
        if not track_match:
            reply = "Please send a valid tracking number like: TRACK AP-CP-2026-A1B2C3"
            return {"action": "TRACK_INVALID", "reply": reply}
        tn = track_match.group(1).upper()
        from app.db.models.complaint import Complaint

        comp = db.execute(
            select(Complaint).where(Complaint.tracking_number == tn)
        ).scalar_one_or_none()
        if not comp:
            reply = f"No grievance found with tracking number {tn}."
            return {"action": "TRACK_NOT_FOUND", "reply": reply}
        if not comp.citizen_phone.endswith(payload.from_phone[-4:]):
            reply = "Phone mismatch: WhatsApp tracking requires the registered mobile number."
            return {"action": "TRACK_DENIED", "reply": reply}

        tracking = complaint_service._build_public_tracking_response(db, comp)
        reply = (
            f"Grievance {tracking.tracking_number} ({tracking.status}, {tracking.progress_pct}%): "
            f"{tracking.next_expected_action}"
        )
        dispatch_notification(
            db,
            user_id=comp.citizen_id,
            complaint_id=comp.id,
            channel=NotificationChannel.WHATSAPP,
            subject=f"WhatsApp Status {tracking.tracking_number}",
            body=reply,
            recipient_address=payload.from_phone,
        )
        db.commit()
        return {
            "action": "TRACK",
            "tracking_number": tracking.tracking_number,
            "status": tracking.status,
            "progress_pct": tracking.progress_pct,
            "reply": reply,
        }

    # Register grievance via AI triage + WhatsApp channel
    triage = analyze_grievance_triage(
        db,
        title=msg[:120],
        description=msg if len(msg) >= 15 else f"{msg} (reported via WhatsApp)",
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    cat_id = triage.get("suggested_category_id")
    if not cat_id:
        fallback = db.execute(
            select(GrievanceCategory).where(GrievanceCategory.is_active.is_(True)).limit(1)
        ).scalar_one()
        cat_id = str(fallback.id)

    import uuid

    create_req = ComplaintCreateRequest(
        title=(msg.split(".")[0].strip() if len(msg) >= 5 else f"WhatsApp Issue: {msg}")[:180],
        description=msg if len(msg) >= 15 else f"{msg}. Reported via CivicPulse WhatsApp bot.",
        category_id=uuid.UUID(cat_id),
        latitude=payload.latitude,
        longitude=payload.longitude,
        channel="WHATSAPP",
        citizen_name=payload.sender_name,
        citizen_phone=payload.from_phone,
    )
    comp, claim_token = complaint_service.create_complaint(
        db, create_req, actor=None, ip_address=ip_address
    )
    reply = (
        f"Registered via WhatsApp! Tracking ID: {comp.tracking_number} | "
        f"Department: {comp.department.name if comp.department else 'Assigned'} | "
        f"Priority: {comp.priority} | Claim Token: {claim_token}"
    )
    dispatch_notification(
        db,
        user_id=None,
        complaint_id=comp.id,
        channel=NotificationChannel.WHATSAPP,
        subject=f"WhatsApp Receipt {comp.tracking_number}",
        body=reply,
        recipient_address=payload.from_phone,
    )
    db.commit()
    return {
        "action": "COMPLAINT_CREATED",
        "tracking_number": comp.tracking_number,
        "claim_token": claim_token,
        "category_code": triage.get("suggested_category_code"),
        "priority": comp.priority,
        "reply": reply,
    }


@router.post("/webhook")
@limiter.limit(settings.rate_limit_default)
def handle_whatsapp_webhook(
    request: Request,
    payload: WhatsAppInboundMessage,
    db: Session = Depends(get_db),
) -> dict:
    """Process an inbound WhatsApp message (HELP, TRACK, or new grievance intake)."""
    cfg = get_settings()
    if cfg.whatsapp_webhook_secret:
        sig = request.headers.get("X-WhatsApp-Secret", "")
        if not hmac.compare_digest(sig, cfg.whatsapp_webhook_secret):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Invalid WhatsApp webhook secret"
            )
    return _process_inbound_whatsapp(
        db, payload=payload, ip_address=request.client.host if request.client else None
    )


@router.post("/simulate")
@limiter.limit(settings.rate_limit_default)
def simulate_whatsapp_bot(
    request: Request,
    payload: WhatsAppInboundMessage,
    db: Session = Depends(get_db),
) -> dict:
    """Interactive sandbox simulator endpoint for testing WhatsApp bot workflows locally."""
    cfg = get_settings()
    if cfg.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="WhatsApp simulator disabled in production",
        )
    return _process_inbound_whatsapp(
        db, payload=payload, ip_address=request.client.host if request.client else None
    )
