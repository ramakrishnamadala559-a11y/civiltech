# External Services Requiring Credentials, Licensing, or Approval

CivicPulse AI never invents credentials or fakes external deliveries. In `sandbox` / `signature_fallback` modes, adapters log locally for safe testing. Live production operation requires provisioning and credentials for the following external systems:

| Category | Provider / Component | Required Environment Variables / Artifacts | Approval / Licensing Requirement |
|---|---|---|---|
| **Database** | PostgreSQL 16 + PostGIS 3.4 | `DATABASE_URL` | Managed/hosted DB provisioning & network firewall ACLs |
| **SMS Gateway** | MSG91 / Twilio / Govt SMS Gateway | `SMS_PROVIDER`, `SMS_API_KEY`, `SMS_SENDER_ID` (or `TWILIO_*`, `SMS_WEBHOOK_URL`) | DLT Sender ID & template registration (TRAI DLT compliance in India) |
| **Email Relay** | SMTP / AWS SES | `EMAIL_PROVIDER`, `EMAIL_FROM`, `SMTP_*` or IAM role | Domain SPF/DKIM/DMARC verification (`ap.gov.in` sender approval) |
| **Push Notifications** | Firebase Cloud Messaging (FCM) | `PUSH_PROVIDER=fcm`, `FCM_PROJECT_ID`, `FCM_SERVICE_ACCOUNT_JSON_PATH` | Firebase project + `google-auth` OAuth2 service account key |
| **Object Storage** | AWS S3 or MinIO | `STORAGE_BACKEND=s3`, `S3_ENDPOINT_URL`, `S3_BUCKET_NAME`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Encrypted bucket provisioning & lifecycle policies |
| **Malware Scanner** | ClamAV (`clamd`) | `MALWARE_SCANNER_BACKEND=clamav`, `CLAMAV_HOST`, `CLAMAV_PORT` | Freshclam signature database update network access |
| **GIS Boundaries** | APSRAC / Survey of India / LGD | GeoJSON/GPKG file imported via `import_gis_boundaries` | Licensed authoritative Andhra Pradesh state/district/mandal/ward/secretariat polygons |
| **TLS & Domain** | Government SSL/TLS Certificates | Mounted at `deploy/nginx/certs` | NIC / Cert-In compliant TLS certificate issuance |
