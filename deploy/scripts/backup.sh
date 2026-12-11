#!/usr/bin/env bash
set -euo pipefail

# Encrypted PostgreSQL + PostGIS backup script for CivicPulse AI
BACKUP_DIR="${BACKUP_DIR:-/var/backups/civicpulse}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DB_CONTAINER="${DB_CONTAINER:-deploy-postgres-1}"
POSTGRES_DB="${POSTGRES_DB:-civicpulse}"
POSTGRES_USER="${POSTGRES_USER:-civicpulse}"

mkdir -p "$BACKUP_DIR"
DUMP_FILE="$BACKUP_DIR/civicpulse_${TIMESTAMP}.dump"

echo "[$(date -u)] Starting PostgreSQL/PostGIS custom-format backup..."
docker exec "$DB_CONTAINER" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -Z 6 > "$DUMP_FILE"
sha256sum "$DUMP_FILE" > "${DUMP_FILE}.sha256"

if [[ -n "${BACKUP_GPG_RECIPIENT:-}" ]]; then
  gpg --batch --yes --encrypt --recipient "$BACKUP_GPG_RECIPIENT" "$DUMP_FILE"
  rm -f "$DUMP_FILE"
  echo "Encrypted backup created: ${DUMP_FILE}.gpg"
else
  echo "Backup created (set BACKUP_GPG_RECIPIENT to encrypt): $DUMP_FILE"
fi

# Retain last 30 daily backups
find "$BACKUP_DIR" -type f -name "civicpulse_*" -mtime +30 -delete
