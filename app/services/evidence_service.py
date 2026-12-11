"""Secure evidence upload validation, malware scanning, storage backends, and retention."""

from __future__ import annotations

import hashlib
import os
import re
import socket
import struct
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import boto3
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utcnow
from app.db.models.complaint import Complaint
from app.db.models.evidence import EvidenceAttachment, MalwareScanStatus
from app.db.models.user import User
from app.schemas.admin import EvidenceRetentionUpdateRequest
from app.services.audit_service import record_audit_event
from app.services.complaint_service import assert_complaint_access

EICAR_SIGNATURE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"

_MAGIC_SIGNATURES: dict[str, tuple[str, ...]] = {
    "image/jpeg": ("jpg", "jpeg"),
    "image/png": ("png",),
    "image/webp": ("webp",),
    "application/pdf": ("pdf",),
    "video/mp4": ("mp4",),
}


@dataclass
class ScanResult:
    status: MalwareScanStatus
    engine: str
    details: str


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "evidence.bin")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:200] or "evidence.bin"


def detect_magic_mime(data: bytes) -> str | None:
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 5 and data[:5] == b"%PDF-":
        return "application/pdf"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "video/mp4"
    return None


def scan_bytes_for_malware(data: bytes) -> ScanResult:
    """Scan uploaded evidence bytes via ClamAV clamd or fallback signature scanner."""
    settings = get_settings()
    if settings.malware_scanner_backend == "clamav":
        try:
            with socket.create_connection(
                (settings.clamav_host, settings.clamav_port),
                timeout=settings.clamav_timeout_seconds,
            ) as sock:
                sock.sendall(b"zINSTREAM\0")
                chunk_size = 8192
                for idx in range(0, len(data), chunk_size):
                    chunk = data[idx : idx + chunk_size]
                    sock.sendall(struct.pack("!I", len(chunk)) + chunk)
                sock.sendall(struct.pack("!I", 0))
                resp = sock.recv(4096).decode("utf-8", errors="replace").strip()

            if "FOUND" in resp:
                return ScanResult(
                    status=MalwareScanStatus.INFECTED,
                    engine="clamav",
                    details=resp,
                )
            if resp.endswith("OK") or "OK" in resp:
                return ScanResult(
                    status=MalwareScanStatus.CLEAN,
                    engine="clamav",
                    details=resp,
                )
            return ScanResult(
                status=MalwareScanStatus.ERROR,
                engine="clamav",
                details=f"Unexpected clamd response: {resp}",
            )
        except Exception as exc:
            return ScanResult(
                status=MalwareScanStatus.ERROR,
                engine="clamav",
                details=f"ClamAV unreachable: {exc}",
            )

    # Signature fallback scanner (checks EICAR + executable/script payloads)
    if EICAR_SIGNATURE in data:
        return ScanResult(
            status=MalwareScanStatus.INFECTED,
            engine="signature_fallback",
            details="EICAR antivirus test signature detected",
        )
    if data.startswith(b"MZ") or data.startswith(b"\x7fELF"):
        return ScanResult(
            status=MalwareScanStatus.INFECTED,
            engine="signature_fallback",
            details="Executable binary header prohibited",
        )
    lowered_head = data[:4096].lower()
    if b"<script" in lowered_head or b"<?php" in lowered_head:
        return ScanResult(
            status=MalwareScanStatus.INFECTED,
            engine="signature_fallback",
            details="Active script payload detected inside upload",
        )
    return ScanResult(
        status=MalwareScanStatus.CLEAN,
        engine="signature_fallback",
        details="Passed magic-byte and signature checks (ClamAV daemon not enabled)",
    )


def _store_bytes(storage_key: str, data: bytes, *, quarantine: bool = False) -> str:
    settings = get_settings()
    if settings.storage_backend == "s3" and not quarantine:
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id or None,
            aws_secret_access_key=settings.s3_secret_access_key or None,
            use_ssl=settings.s3_use_ssl,
        )
        client.put_object(
            Bucket=settings.s3_bucket_name,
            Key=storage_key,
            Body=data,
            ServerSideEncryption="AES256",
        )
        return "s3"

    base_dir = Path(
        settings.quarantine_storage_dir if quarantine else settings.local_storage_dir
    ).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    target = (base_dir / storage_key).resolve()
    if not str(target).startswith(str(base_dir)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return "local"


def read_evidence_bytes(attachment: EvidenceAttachment) -> bytes:
    settings = get_settings()
    if attachment.is_quarantined or attachment.scan_status != MalwareScanStatus.CLEAN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evidence file is quarantined or not verified clean",
        )
    if attachment.purged_at is not None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Evidence file has been purged"
        )

    if attachment.storage_backend == "s3":
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id or None,
            aws_secret_access_key=settings.s3_secret_access_key or None,
            use_ssl=settings.s3_use_ssl,
        )
        obj = client.get_object(Bucket=settings.s3_bucket_name, Key=attachment.storage_key)
        return obj["Body"].read()

    base_dir = Path(settings.local_storage_dir).resolve()
    target = (base_dir / attachment.storage_key).resolve()
    if not str(target).startswith(str(base_dir)) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence object missing")
    return target.read_bytes()


def delete_stored_object(attachment: EvidenceAttachment) -> None:
    settings = get_settings()
    if attachment.storage_backend == "s3":
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id or None,
            aws_secret_access_key=settings.s3_secret_access_key or None,
            use_ssl=settings.s3_use_ssl,
        )
        client.delete_object(Bucket=settings.s3_bucket_name, Key=attachment.storage_key)
        return

    base_dir = Path(
        settings.quarantine_storage_dir if attachment.is_quarantined else settings.local_storage_dir
    ).resolve()
    target = (base_dir / attachment.storage_key).resolve()
    if str(target).startswith(str(base_dir)) and target.is_file():
        target.unlink()


async def upload_evidence_file(
    db: Session,
    *,
    complaint: Complaint,
    file: UploadFile,
    actor: User | None = None,
    ip_address: str | None = None,
    verify_access: bool = True,
) -> EvidenceAttachment:
    if verify_access:
        if actor is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to upload evidence",
            )
        assert_complaint_access(db, complaint, actor)
    settings = get_settings()

    existing_count = db.execute(
        select(func.count(EvidenceAttachment.id)).where(
            EvidenceAttachment.complaint_id == complaint.id,
            EvidenceAttachment.purged_at.is_(None),
        )
    ).scalar_one()
    if existing_count >= settings.max_evidence_per_complaint:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Maximum {settings.max_evidence_per_complaint} evidence files "
                "allowed per complaint"
            ),
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file rejected")
    if len(data) > settings.max_evidence_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds max size of {settings.max_evidence_size_bytes} bytes",
        )

    safe_name = sanitize_filename(file.filename or "evidence")
    sha256_hex = hashlib.sha256(data).hexdigest()

    scan_res = scan_bytes_for_malware(data)
    if scan_res.status == MalwareScanStatus.INFECTED:
        quarantine_key = f"quarantine/{complaint.id}/{uuid.uuid4()}_{safe_name}"
        backend = _store_bytes(quarantine_key, data, quarantine=True)
        record = EvidenceAttachment(
            complaint_id=complaint.id,
            uploaded_by_id=actor.id if actor else None,
            original_filename=safe_name,
            storage_backend=backend,
            storage_key=quarantine_key,
            content_type=(file.content_type or "application/octet-stream")[:120],
            size_bytes=len(data),
            sha256_checksum=sha256_hex,
            scan_status=MalwareScanStatus.INFECTED.value,
            scanner_engine=scan_res.engine,
            scan_details=scan_res.details,
            scanned_at=utcnow(),
            is_quarantined=True,
            retain_until=utcnow() + timedelta(days=30),
        )
        db.add(record)
        record_audit_event(
            db,
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else "PUBLIC_CITIZEN",
            action="EVIDENCE_QUARANTINED",
            resource_type="evidence",
            resource_id=str(complaint.id),
            details={"filename": safe_name, "details": scan_res.details},
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="File rejected and quarantined by malware scanner",
        )

    if scan_res.status == MalwareScanStatus.ERROR:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Malware scanning failed: {scan_res.details}",
        )

    detected_mime = detect_magic_mime(data)
    if detected_mime is None or detected_mime not in settings.allowed_mime_types_set:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported or invalid file content signature",
        )

    ext = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    allowed_exts = _MAGIC_SIGNATURES.get(detected_mime, ())
    if ext and ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension .{ext} does not match detected content type {detected_mime}",
        )

    storage_key = f"{complaint.id}/{uuid.uuid4()}_{safe_name}"
    backend = _store_bytes(storage_key, data, quarantine=False)

    attachment = EvidenceAttachment(
        complaint_id=complaint.id,
        uploaded_by_id=actor.id if actor else None,
        original_filename=safe_name,
        storage_backend=backend,
        storage_key=storage_key,
        content_type=detected_mime,
        size_bytes=len(data),
        sha256_checksum=sha256_hex,
        scan_status=MalwareScanStatus.CLEAN.value,
        scanner_engine=scan_res.engine,
        scan_details=scan_res.details,
        scanned_at=utcnow(),
        is_quarantined=False,
        retain_until=utcnow() + timedelta(days=settings.default_evidence_retention_days),
    )
    db.add(attachment)
    record_audit_event(
        db,
        actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else "PUBLIC_CITIZEN",
        action="EVIDENCE_UPLOADED",
        resource_type="evidence",
        resource_id=str(complaint.id),
        details={"filename": safe_name, "mime": detected_mime, "sha256": sha256_hex},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(attachment)
    return attachment


def update_evidence_retention(
    db: Session,
    *,
    attachment: EvidenceAttachment,
    payload: EvidenceRetentionUpdateRequest,
    actor: User,
) -> EvidenceAttachment:
    if payload.legal_hold is not None:
        attachment.legal_hold = payload.legal_hold
    if payload.is_redacted is not None:
        attachment.is_redacted = payload.is_redacted
    if payload.retain_until is not None:
        attachment.retain_until = payload.retain_until

    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="EVIDENCE_RETENTION_UPDATED",
        resource_type="evidence",
        resource_id=str(attachment.id),
        details={
            "legal_hold": attachment.legal_hold,
            "is_redacted": attachment.is_redacted,
            "retain_until": attachment.retain_until.isoformat(),
        },
    )
    db.commit()
    db.refresh(attachment)
    return attachment


def purge_expired_evidence(db: Session, *, actor: User | None = None) -> int:
    """Purge expired evidence objects that are not under legal hold."""
    now = utcnow()
    candidates = (
        db.execute(
            select(EvidenceAttachment).where(
                EvidenceAttachment.purged_at.is_(None),
                EvidenceAttachment.legal_hold.is_(False),
                EvidenceAttachment.retain_until < now,
            )
        )
        .scalars()
        .all()
    )
    purged = 0
    for item in candidates:
        delete_stored_object(item)
        item.purged_at = now
        purged += 1

    if purged > 0:
        record_audit_event(
            db,
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else "SYSTEM_RETENTION",
            action="EVIDENCE_RETENTION_PURGED",
            resource_type="evidence",
            resource_id="batch",
            details={"purged_count": purged},
        )
        db.commit()
    return purged


def _extract_image_dimensions(data: bytes, content_type: str) -> tuple[int | None, int | None]:
    """Parse width and height from PNG or JPEG binary headers without external dependencies."""
    if content_type == "image/png" and len(data) >= 24 and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    if content_type == "image/jpeg" and data.startswith(b"\xff\xd8"):
        idx = 2
        while idx + 4 < len(data):
            if data[idx] != 0xFF:
                break
            marker = data[idx + 1]
            if marker in (0xC0, 0xC1, 0xC2) and idx + 9 < len(data):
                h, w = struct.unpack(">HH", data[idx + 5 : idx + 9])
                return int(w), int(h)
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                idx += 2
                continue
            seg_len = struct.unpack(">H", data[idx + 2 : idx + 4])[0]
            if seg_len < 2:
                break
            idx += 2 + seg_len
    return None, None


def analyze_evidence_photo(
    db: Session,
    *,
    attachment: EvidenceAttachment,
    complaint: Complaint,
) -> dict:
    """Inspect evidence photo integrity, resolution, EXIF/GPS presence, and reuse."""
    data = read_evidence_bytes(attachment)
    width, height = _extract_image_dimensions(data, attachment.content_type)
    has_exif = b"Exif\x00\x00" in data[:65536]
    has_gps_exif = has_exif and (b"GPS" in data[:65536] or b"\x88\x25" in data[:65536])

    # Check if exact same photo checksum was uploaded on another complaint
    dup_refs = (
        db.execute(
            select(Complaint.tracking_number)
            .join(EvidenceAttachment, EvidenceAttachment.complaint_id == Complaint.id)
            .where(
                EvidenceAttachment.sha256_checksum == attachment.sha256_checksum,
                EvidenceAttachment.complaint_id != complaint.id,
            )
            .limit(5)
        )
        .scalars()
        .all()
    )

    flags: list[str] = []
    quality_score = 72
    if width and height:
        pixels = width * height
        if pixels >= 1280 * 720:
            quality_score += 18
        elif pixels < 320 * 240:
            quality_score -= 25
            flags.append("Low image resolution; details may be unclear")
    elif attachment.size_bytes < 4096:
        quality_score -= 20
        flags.append("Very small file size; may be a thumbnail or placeholder")

    if has_exif:
        quality_score += 5
    if has_gps_exif:
        quality_score += 5
    elif complaint.latitude is not None:
        flags.append("Photo lacks embedded EXIF GPS metadata (using complaint coordinates)")

    if dup_refs:
        quality_score -= 30
        flags.append(f"Identical image hash reused on: {', '.join(dup_refs)}")

    quality_score = max(10, min(100, quality_score))

    combined_ctx = (
        f"{attachment.original_filename} {complaint.title} {complaint.description}".lower()
    )
    detected_context: list[str] = []
    for label, kws in (
        ("Water / Pipeline Leak", ("water", "pipe", "leak", "tap", "muddy")),
        ("Road / Pothole Damage", ("road", "pothole", "crater", "asphalt")),
        ("Electrical / Transformer", ("power", "wire", "transformer", "pole", "light")),
        ("Sanitation / Drainage", ("garbage", "waste", "drain", "sewer", "overflow")),
    ):
        if any(k in combined_ctx for k in kws):
            detected_context.append(label)

    verdict = "VERIFIED_CLEAR" if quality_score >= 70 and not dup_refs else "REVIEW_RECOMMENDED"
    return {
        "evidence_id": str(attachment.id),
        "filename": attachment.original_filename,
        "content_type": attachment.content_type,
        "size_bytes": attachment.size_bytes,
        "width": width,
        "height": height,
        "has_exif": has_exif,
        "has_gps_exif": has_gps_exif,
        "duplicate_photo_complaints": list(dup_refs),
        "quality_score": quality_score,
        "verdict": verdict,
        "detected_context": detected_context or ["General Civic Evidence"],
        "flags": flags,
    }
