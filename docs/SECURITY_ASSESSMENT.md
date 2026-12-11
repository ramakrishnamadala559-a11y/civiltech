# CivicPulse AI — Security Assessment

## 1. Threat Model & Implemented Controls

| Control Domain | Implementation | Verification Evidence |
|---|---|---|
| **Password Security** | Argon2id (`time_cost=3, memory_cost=65536, parallelism=2`), 12+ char complexity policy | Verified in `tests/test_auth_and_mfa.py` |
| **Account Lockout** | Lockout (`HTTP 423`) after 5 failed logins (`ACCOUNT_LOCKOUT_MINUTES=15`) | Verified in `tests/test_auth_and_mfa.py` |
| **MFA (TOTP)** | RFC 6238 TOTP (`pyotp`), Fernet-encrypted secret at rest, 8 HMAC-hashed single-use backup codes | Verified in `tests/test_auth_and_mfa.py` |
| **Token Rotation & Replay Protection** | Rotating refresh tokens with `family_id`; reuse of used token revokes entire family & session (`AUTH_TOKEN_REUSE_DETECTED`) | Verified in `tests/test_auth_and_mfa.py` |
| **Token Revocation** | Explicit JTI blacklisting (`revoked_tokens`) on logout; admin deactivation and password reset revoke all active sessions | Verified in `tests/test_auth_and_mfa.py`, `tests/test_endpoints_and_security.py` |
| **RBAC & Jurisdiction Isolation** | Server-side permission matrix + department + hierarchical AP jurisdiction enforcement | Verified in `tests/test_rbac_and_boundaries.py` |
| **Citizen PII Protection** | Phone/email masking on non-authorized views; public OTP/claim tracking exposes zero private contact PII; internal notes hidden from citizens | Verified in `tests/test_tracking_evidence_notifications.py`, `tests/test_endpoints_and_security.py` |
| **Evidence Upload Security** | Magic-byte + extension verification, path traversal sanitization, ClamAV `INSTREAM` / fallback signature scan, quarantine isolation, `legal_hold` retention | Verified in `tests/test_tracking_evidence_notifications.py` |
| **Immutable Audit Trail** | Sequential SHA-256 hash chain (`audit_logs`) + PostgreSQL `BEFORE UPDATE OR DELETE` immutability trigger (`0001_initial_schema.py`) | Hash chain & tamper detection verified in `tests/test_audit_analytics_concurrency_perf.py` |
| **HTTP & Export Hardening** | Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, strict `CSP`, `Referrer-Policy`), zero-`innerHTML` DOM rendering, CSV formula-injection neutralization | Verified in `tests/test_endpoints_and_security.py`, `tests/test_audit_analytics_concurrency_perf.py` |

## 2. Static Analysis & Dependency Vulnerability Scan Results

- **Ruff (`ruff check app tests`)**: `All checks passed!` (exit code `0`)
- **Bandit (`bandit -c pyproject.toml -r app`)**: `6744` lines scanned — `No issues identified` (`0` High, `0` Medium, `0` Low; 2 explicit `# nosec` annotations for non-secret enum/token-type labels).
- **Dependency Audit (`python -m pip_audit --local`)**: `No known vulnerabilities found` (exit code `0`) after upgrading `cryptography` to `51.0.1` and `pytest` to `9.2.0`.

## 3. Residual Risks & Required Hardening Before Go-Live

1. **ClamAV Live Daemon**: Local verification used `signature_fallback` (checks EICAR, `MZ`, ELF, script headers). Production must run `MALWARE_SCANNER_BACKEND=clamav` against `clamav/clamav` with fresh virus definitions.
2. **PostgreSQL Trigger & PostGIS Verification**: `0001_initial_schema.py` SQLite upgrade/downgrade was executed and verified locally; PostgreSQL-specific PostGIS `GIST` indexes, geometry sync triggers, and `prevent_audit_log_mutation` trigger must be verified against live PostgreSQL 16 + PostGIS 3.4.
3. **TLS Termination & Secrets Management**: Deploy behind Nginx TLS (`deploy/nginx/nginx.conf`) with valid certificates and injected secrets (never commit `.env`).
4. **Container Image Scan**: Run Trivy (`ci.yml` `container-scan` job) against the built Docker image in CI/CD before deploying.
