# CivicPulse AI — Andhra Pradesh Citizen Grievance Management Platform

CivicPulse AI is a secure, scalable, WCAG 2.1 AA accessible citizen grievance management platform built with **FastAPI**, **PostgreSQL/PostGIS**, **SQLAlchemy 2**, **Alembic**, and **Pydantic v2**, initially configured for **Andhra Pradesh, India**.

## Key Capabilities

- **Authentication & Security**: Argon2id password hashing, email/phone OTP verification, TOTP MFA + backup codes, JWT access tokens + rotating refresh tokens with reuse/replay family revocation, JTI revocation on logout, password reset with session invalidation, and brute-force account lockout.
- **Server-Side RBAC & Jurisdiction Scoping**: 8 roles (`CITIZEN`, `SECRETARIAT_OFFICER`, `DEPARTMENT_OFFICER`, `DEPARTMENT_HEAD`, `DISTRICT_COLLECTOR`, `STATE_NODAL_OFFICER`, `AUDITOR`, `SUPER_ADMIN`) scoped by department and AP administrative hierarchy (`STATE -> DISTRICT -> MANDAL/ULB -> WARD_SECRETARIAT`).
- **Complaint Lifecycle & SLA Escalation**: GIS-routed grievance intake, automatic department/officer assignment, assignment/status history, configurable SLA policies, scheduled L1/L2/L3 escalation worker, citizen appeals, and resolution feedback.
- **Secure Citizen Tracking**: Unauthenticated tracking protected by 6-digit OTP verification or one-time HMAC-signed claim tokens without exposing private citizen PII.
- **Immutable Audit Logs**: SHA-256 hash-chained `audit_logs` with sequence verification and PostgreSQL `BEFORE UPDATE OR DELETE` immutability trigger.
- **Evidence Storage & Malware Scanning**: Magic-byte + extension validation, ClamAV (`INSTREAM`) or signature fallback scanner, quarantine isolation, S3/MinIO or local out-of-webroot storage, and retention purge honoring `legal_hold`.
- **Multi-Channel Notifications**: Adapter architecture for SMS (MSG91, Twilio, Webhook), Email (SMTP, AWS SES), Push (FCM), and In-App notifications, with explicit `sandbox` mode for non-production testing.
- **Analytics & Accessible Frontend**: Role-scoped KPIs, department performance leaderboards, CSV export (with formula-injection protection), and responsive WCAG 2.1 AA web portal (`English` & `తెలుగు`).

## Quick Start (Local Development)

See [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) for full setup and [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) for operations.
