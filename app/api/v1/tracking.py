"""Secure public citizen grievance tracking via OTP or claim token."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.limiter import limiter
from app.db.session import get_db
from app.schemas.complaint import (
    PublicTrackingOut,
    TrackingClaimRequest,
    TrackingOTPRequest,
    TrackingOTPResponse,
    TrackingReceiptDownloadRequest,
    TrackingVerifyOTPRequest,
)
from app.services import complaint_service

router = APIRouter(prefix="/tracking", tags=["Public Citizen Tracking"])
settings = get_settings()


@router.post("/otp/request", response_model=TrackingOTPResponse)
@limiter.limit(settings.rate_limit_otp)
def request_tracking_otp(
    request: Request,
    payload: TrackingOTPRequest,
    db: Session = Depends(get_db),
) -> TrackingOTPResponse:
    return complaint_service.request_tracking_otp_with_metadata(
        db,
        tracking_number=payload.tracking_number,
        phone_last4=payload.phone_last4,
        enforce_cooldown=False,
    )


@router.post("/otp/resend", response_model=TrackingOTPResponse)
@limiter.limit(settings.rate_limit_otp)
def resend_tracking_otp(
    request: Request,
    payload: TrackingOTPRequest,
    db: Session = Depends(get_db),
) -> TrackingOTPResponse:
    return complaint_service.request_tracking_otp_with_metadata(
        db,
        tracking_number=payload.tracking_number,
        phone_last4=payload.phone_last4,
        enforce_cooldown=True,
    )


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


@router.post("/acknowledgement.pdf")
@limiter.limit(settings.rate_limit_auth)
def download_tracking_pdf(
    request: Request,
    payload: TrackingReceiptDownloadRequest,
    db: Session = Depends(get_db),
) -> Response:
    complaint, pdf_bytes = complaint_service.verify_tracking_receipt_download(
        db,
        tracking_number=payload.tracking_number,
        claim_token=payload.claim_token,
        receipt_token=payload.receipt_token,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="CivicPulse-Ack-{complaint.tracking_number}.pdf"'
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )
