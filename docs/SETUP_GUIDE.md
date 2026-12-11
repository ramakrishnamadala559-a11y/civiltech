# CivicPulse AI — Setup & Deployment Guide

## Prerequisites

- **Local Development / Testing**: Python 3.11+ (tested on Python 3.15.3), `pip`, `venv`
- **Production Deployment**:
  - Docker Engine & Docker Compose v2
  - PostgreSQL 16 + PostGIS 3.4
  - ClamAV (`clamav/clamav:1.4`) for live malware scanning
  - S3-compatible object storage (MinIO or AWS S3)
  - TLS termination certificate (mounted at `deploy/nginx/certs`)
  - Authoritative licensed Andhra Pradesh administrative boundary GeoJSON/GPKG

## 1. Local Development Setup

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install runtime and dev dependencies
pip install -r requirements.txt -r requirements-dev.txt

# 3. Configure environment
copy .env.example .env
# Edit .env and set strong 32+ char JWT_SECRET_KEY and HMAC_SECRET_KEY

# 4. Run database migrations
alembic upgrade head

# 5. Seed Andhra Pradesh departments, categories, and default SLA policies
# (Optionally add --include-synthetic-boundaries for local non-authoritative test polygons)
python -m app.cli.seed_ap_reference --include-synthetic-boundaries

# 6. Create initial Super Admin
python -m app.cli.create_super_admin --email superadmin@ap.gov.in --full-name "AP State Admin"

# 7. Start the API server
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000/` for the accessible web interface, or `http://127.0.0.1:8000/docs` for OpenAPI Swagger UI.

## 2. Production Docker Deployment

1. Copy `.env.example` to `.env` and set **all** production values:
   - `APP_ENV=production`
   - Strong random `JWT_SECRET_KEY`, `HMAC_SECRET_KEY`, and `FIELD_ENCRYPTION_KEY` (Fernet key)
   - `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
   - `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`
   - `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`
   - External SMS, Email, and Push credentials (see [EXTERNAL_SERVICES.md](EXTERNAL_SERVICES.md))
2. Start the production stack:
   ```bash
   cd deploy
   docker compose up -d --build
   ```
3. Import authoritative licensed AP boundaries:
   ```bash
   docker compose exec api python -m app.cli.import_gis_boundaries \
     --file /path/to/ap_authoritative_boundaries.geojson \
     --dataset-name "AP Official Administrative Boundaries" \
     --source-name "APSRAC / Survey of India" \
     --license-name "Govt of AP Licensed Spatial Data" \
     --authoritative
   ```
4. Bootstrap initial Super Admin:
   ```bash
   docker compose exec api python -m app.cli.create_super_admin \
     --email nodal.admin@ap.gov.in --full-name "State Super Admin"
   ```
5. Enable automated backups via cron using `deploy/scripts/backup.sh` and perform periodic DR verification using `deploy/scripts/dr_drill.sh`.
