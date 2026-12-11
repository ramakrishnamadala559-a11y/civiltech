"""Pure-Python PDF acknowledgement receipt generator for CivicPulse AP grievances."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime


def _escape_pdf_text(text: str) -> str:
    ascii_text = text.encode("ascii", "replace").decode("ascii")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_lines(lines: Iterable[str], max_chars: int = 86) -> list[str]:
    wrapped: list[str] = []
    for raw in lines:
        line = str(raw).strip()
        if not line:
            wrapped.append("")
            continue
        while len(line) > max_chars:
            split_at = line.rfind(" ", 0, max_chars)
            if split_at <= 0:
                split_at = max_chars
            wrapped.append(line[:split_at].rstrip())
            line = line[split_at:].lstrip()
        wrapped.append(line)
    return wrapped[:44]


def build_pdf_document(lines: list[str]) -> bytes:
    """Build a valid single-page PDF 1.4 document with Helvetica typography."""
    safe_lines = _wrap_lines(lines)
    content_ops = ["BT", "/F1 11 Tf", "50 760 Td", "15 TL"]
    for idx, line in enumerate(safe_lines):
        if idx == 0:
            content_ops.append("/F2 15 Tf")
            content_ops.append(f"({_escape_pdf_text(line)}) Tj")
            content_ops.append("T*")
            content_ops.append("/F1 10 Tf")
        else:
            content_ops.append(f"({_escape_pdf_text(line)}) Tj")
            content_ops.append("T*")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("ascii")

    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


def _fmt_dt(value: datetime | None) -> str:
    if value is None:
        return "Pending"
    return value.strftime("%Y-%m-%d %H:%M UTC")


def generate_complaint_acknowledgement_pdf(
    *,
    tracking_number: str,
    title: str,
    status: str,
    priority: str,
    category_name: str | None,
    department_name: str | None,
    jurisdiction_name: str | None,
    officer_name: str | None,
    created_at: datetime,
    sla_ack_due_at: datetime | None,
    sla_due_at: datetime | None,
    resolution_summary: str | None = None,
) -> bytes:
    """Render an official CivicPulse AP Grievance Acknowledgement PDF receipt."""
    lines = [
        "CivicPulse AI - Andhra Pradesh Grievance Acknowledgement Receipt",
        "Government of Andhra Pradesh Citizen Grievance Redressal Portal",
        "-" * 78,
        f"Tracking Number        : {tracking_number}",
        f"Current Status         : {status}",
        f"Priority               : {priority}",
        f"Submitted At           : {_fmt_dt(created_at)}",
        f"Expected Ack Target    : {_fmt_dt(sla_ack_due_at)}",
        f"Expected Resolution    : {_fmt_dt(sla_due_at)}",
        "-" * 78,
        f"Grievance Subject      : {title}",
        f"Category               : {category_name or 'General'}",
        f"Assigned Department    : {department_name or 'Pending Routing'}",
        f"Jurisdiction           : {jurisdiction_name or 'Andhra Pradesh'}",
        f"Assigned Officer       : {officer_name or 'Awaiting Officer Allotment'}",
    ]
    if resolution_summary:
        lines.extend(["-" * 78, f"Resolution Summary     : {resolution_summary}"])
    lines.extend(
        [
            "-" * 78,
            "Verify status online using your Tracking Number + OTP or Claim Token.",
            "Please preserve this acknowledgement for citizen reference and appeals.",
        ]
    )
    return build_pdf_document(lines)
