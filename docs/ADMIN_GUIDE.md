# CivicPulse AI — Administrator & Operations Guide

## 1. Role Hierarchy & Access Control

| Role | Scope | Primary Responsibilities |
|---|---|---|
| `CITIZEN` | Own complaints only | File grievances, track via OTP/claim token, upload evidence, appeal, rate resolution |
| `SECRETARIAT_OFFICER` | Assigned Ward/Village Secretariat subtree | Intake verification, initial updates, resolution, escalation |
| `DEPARTMENT_OFFICER` | Assigned department + jurisdiction subtree | Field investigation, status progression, resolution |
| `DEPARTMENT_HEAD` | Entire department (within assigned jurisdiction subtree) | Officer assignment/reassignment, SLA management, appeal review, CSV exports |
| `DISTRICT_COLLECTOR` | Assigned District and all child Mandals/ULBs/Secretariats | Cross-department oversight, overdue tracking, manual/auto escalation, audit review |
| `STATE_NODAL_OFFICER` | Statewide (Andhra Pradesh) | State performance monitoring, SLA policies, GIS boundary governance, retention management |
| `AUDITOR` | Statewide (Read-only, PII masked) | Audit trail inspection, cryptographic hash-chain verification, compliance exports |
| `SUPER_ADMIN` | Full system administration | Official onboarding, role/jurisdiction updates, account deactivation & session revocation |

> **Security Policy**: Administrative roles (`DEPARTMENT_HEAD`, `DISTRICT_COLLECTOR`, `STATE_NODAL_OFFICER`, `AUDITOR`, `SUPER_ADMIN`) should enroll TOTP MFA immediately via `/api/v1/auth/mfa/enroll` and `/api/v1/auth/mfa/confirm`.

## 2. GIS Boundary Management

- Never deploy synthetic dev polygons to production.
- Use `POST /api/v1/gis/import` or `python -m app.cli.import_gis_boundaries` to load licensed GeoJSON FeatureCollections containing `code`, `name`, `level` (`STATE`, `DISTRICT`, `MANDAL`, `ULB`, `WARD_SECRETARIAT`), optional `lgd_code`, and `parent_code`.
- Every import computes a SHA-256 checksum and records provenance in `gis_dataset_imports`.

## 3. SLA Policy & Escalation Worker

- Configure SLA thresholds via `POST /api/v1/sla/policies` (`acknowledgement_hours`, `resolution_hours`, `escalation_l1_hours`, `escalation_l2_hours`, `escalation_l3_hours`).
- Policy resolution order: `Category + Jurisdiction + Priority` > `Department + Priority` > `Priority Default`.
- The `sla-worker` service executes `process_sla_escalations()` every `SLA_WORKER_INTERVAL_SECONDS` (default 60s) and purges expired evidence not under `legal_hold`.

## 4. Audit Integrity & Backups

- Run `GET /api/v1/audit/verify` regularly to verify SHA-256 chain continuity across `audit_logs`.
- PostgreSQL trigger `trg_prevent_audit_log_mutation` blocks `UPDATE` and `DELETE` on `audit_logs`.
- Schedule `deploy/scripts/backup.sh` daily with `BACKUP_GPG_RECIPIENT` set, and test restores monthly with `deploy/scripts/dr_drill.sh`.
