"""Secure public citizen grievance tracking via OTP or claim token."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.limiter import limiter
from app.db.session import get_db
from app.schemas.complaint import (
    PublicTrackingOut,
    TrackingClaimRequest,
    TrackingOTPRequest,
    TrackingVerifyOTPRequest,
)
from app.services import complaint_service

router = APIRouter(prefix="/tracking", tags=["Public Citizen Tracking"])
settings = get_settings()


@router.post("/otp/request")
@limiter.limit(settings.rate_limit_otp)
def request_tracking_otp(
    request: Request,
    payload: TrackingOTPRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    complaint_service.request_tracking_otp(
        db, tracking_number=payload.tracking_number, phone_last4=payload.phone_last4
    )
    return {
        "message": "A 6-digit tracking OTP has been sent to the citizen phone number on record."
    }


@router.post("/otp/verify", response_model=PublicTrackingOut)
@limiter.limit(settings.rate_limit_auth)
def verify_tracking_otp(
    request: Request,
    payload: TrackingVerifyOTPRequest,
    db: Session = Depends(get_db),
) -> PublicTrackingOut:
    return complaint_service.verify_tracking_otp(
        db, tracking_number=payload.tracking_number, otp=payload.otp
    )


@router.post("/claim", response_model=PublicTrackingOut)
@limiter.limit(settings.rate_limit_auth)
def track_with_claim_token(
    request: Request,
    payload: TrackingClaimRequest,
    db: Session = Depends(get_db),
) -> PublicTrackingOut:
    return complaint_service.verify_tracking_claim_token(
        db, tracking_number=payload.tracking_number, claim_token=payload.claim_token
    )
