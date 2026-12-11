# CivicPulse AI — API Documentation

Base URL prefix: `/api/v1`  
Interactive OpenAPI docs (non-production): `/docs` (Swagger UI), `/redoc`, `/openapi.json`.

## 1. Observability
- `GET /api/v1/health` — Liveness probe returning service status, version, and state (`AP`).
- `GET /api/v1/ready` — Readiness probe verifying database connectivity (`SELECT 1`).
- `GET /api/v1/metrics` — Prometheus metrics (`civicpulse_http_requests_total`, `civicpulse_open_complaints`, `civicpulse_overdue_complaints`). Optional `METRICS_BEARER_TOKEN`.

## 2. Authentication, Verification, MFA & Sessions (`/api/v1/auth`)
- `POST /auth/register` — Register a `CITIZEN` account (min 12-char strong password).
- `POST /auth/verify/request` — Request `email_verify` or `phone_otp` token.
- `POST /auth/verify/confirm` — Confirm email or phone verification token.
- `POST /auth/login` — Authenticate with email/password (and optional `totp_code`); returns JWT pair or `mfa_required: true` + `mfa_challenge_token`.
- `POST /auth/mfa/verify` — Complete MFA challenge using TOTP code or single-use backup code.
- `POST /auth/mfa/enroll` — Generate encrypted TOTP secret, `otpauth://` URI, and 8 backup codes.
- `POST /auth/mfa/confirm` — Activate MFA after verifying first 6-digit TOTP code.
- `POST /auth/mfa/disable` — Disable MFA (requires password + valid MFA code).
- `POST /auth/refresh` — Rotate refresh token; detects replay/reuse and revokes entire token family & session.
- `POST /auth/logout` — Revoke current access token JTI, refresh token, and session (`revoke_all_sessions` supported).
- `POST /auth/password-reset/request` & `POST /auth/password-reset/confirm` — Password recovery (revokes all existing sessions).
- `POST /auth/password/change` — Change password for authenticated user.
- `GET /auth/me` — Current user profile.
- `GET /auth/sessions` & `DELETE /auth/sessions/{session_id}` — List and revoke active sessions.

## 3. Users & Officers (`/api/v1/users`)
- `GET /users` — Scoped user listing (`USER_READ_SCOPED`).
- `POST /users/officials` — Create official user with role, department, and jurisdiction (`USER_MANAGE`).
- `PATCH /users/{user_id}` — Update role/department/jurisdiction or deactivate account + revoke sessions (`USER_MANAGE`).

## 4. Complaints & Appeals (`/api/v1/complaints`)
- `POST /complaints` — Register complaint (authenticated or public); returns `claim_token` once and auto-routes via GIS + SLA policy.
- `GET /complaints` — Scoped grievance list filtered by `status`, `priority`, `department_id`, `overdue_only`.
- `GET /complaints/{complaint_id}` — Detailed complaint view (server-side RBAC + department/jurisdiction authorization + PII masking for non-authorized/auditor views).
- `POST /complaints/{complaint_id}/assign` — Assign/reassign officer & record `ComplaintAssignmentHistory`.
- `PATCH /complaints/{complaint_id}/status` — Validated state-machine transition (`SUBMITTED -> ACKNOWLEDGED -> ASSIGNED -> IN_PROGRESS -> PENDING_CITIZEN -> RESOLVED -> CLOSED`, `ESCALATED`, `REOPENED`, `REJECTED`).
- `POST /complaints/{complaint_id}/escalate` — Manual escalation.
- `GET /complaints/{complaint_id}/history/assignments` & `GET /complaints/{complaint_id}/history/status` — Assignment and status history.
- `POST /complaints/{complaint_id}/comments` & `GET /complaints/{complaint_id}/comments` — Public/internal comments.
- `POST /complaints/{complaint_id}/appeals` & `POST /complaints/appeals/{appeal_id}/review` — Citizen appeal and supervisory review.
- `POST /complaints/{complaint_id}/feedback` — Citizen resolution rating (1–5) and feedback.

## 5. Public Citizen Tracking (`/api/v1/tracking`)
- `POST /tracking/otp/request` — Request 6-digit tracking OTP (optional `phone_last4` verification).
- `POST /tracking/otp/verify` — Verify OTP and return sanitized public timeline (no private PII).
- `POST /tracking/claim` — Verify `tracking_number` + `claim_token` and return sanitized public timeline.

## 6. Evidence Storage & Scanning (`/api/v1/evidence`)
- `POST /evidence/complaints/{complaint_id}/upload` — Upload evidence (`image/jpeg`, `image/png`, `image/webp`, `application/pdf`, `video/mp4`) with magic-byte check & malware scan.
- `GET /evidence/complaints/{complaint_id}` — List evidence metadata.
- `GET /evidence/{evidence_id}/download` — Download verified clean evidence.
- `PATCH /evidence/{evidence_id}/retention` — Manage `legal_hold`, `is_redacted`, and `retain_until`.
- `POST /evidence/purge-expired` — Purge expired attachments not under `legal_hold`.

## 7. Departments, Categories, Jurisdictions & GIS (`/api/v1`)
- `GET/POST /departments`, `GET/POST /categories`, `GET/POST /jurisdictions`
- `GET /gis/lookup?lat=...&lon=...` — Point-in-polygon lookup (PostGIS `ST_Contains` / Shapely fallback).
- `POST /gis/import` & `GET /gis/imports` — Import GeoJSON FeatureCollection with provenance & license metadata.

## 8. SLA Policies, Notifications, Analytics & Audit (`/api/v1`)
- `GET/POST/DELETE /sla/policies` & `POST /sla/process-escalations`
- `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`
- `GET /analytics/dashboard` & `GET /analytics/export.csv`
- `GET /audit/logs` & `GET /audit/verify`
