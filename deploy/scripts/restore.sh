#!/usr/bin/env bash
set -euo pipefail

# Restore PostgreSQL + PostGIS dump after verifying SHA-256 checksum
DUMP_FILE="${1:?Usage: restore.sh <path/to/civicpulse_TIMESTAMP.dump>}"
DB_CONTAINER="${DB_CONTAINER:-deploy-postgres-1}"
POSTGRES_DB="${POSTGRES_DB:-civicpulse}"
POSTGRES_USER="${POSTGRES_USER:-civicpulse}"

if [[ -f "${DUMP_FILE}.sha256" ]]; then
  sha256sum -c "${DUMP_FILE}.sha256"
fi

echo "Restoring $DUMP_FILE into $POSTGRES_DB..."
cat "$DUMP_FILE" | docker exec -i "$DB_CONTAINER" pg_restore \
  -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner

echo "Restore completed. Run alembic current and audit verification."
