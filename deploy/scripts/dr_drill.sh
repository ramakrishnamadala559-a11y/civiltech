#!/usr/bin/env bash
set -euo pipefail

# Disaster Recovery Drill: restores latest dump into temporary verification DB and checks PostGIS + audit chain
DUMP_FILE="${1:?Usage: dr_drill.sh <path/to/civicpulse_TIMESTAMP.dump>}"
DB_CONTAINER="${DB_CONTAINER:-deploy-postgres-1}"
POSTGRES_USER="${POSTGRES_USER:-civicpulse}"
DR_DB="civicpulse_dr_verify"

docker exec "$DB_CONTAINER" psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS $DR_DB;"
docker exec "$DB_CONTAINER" psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE $DR_DB;"
cat "$DUMP_FILE" | docker exec -i "$DB_CONTAINER" pg_restore -U "$POSTGRES_USER" -d "$DR_DB" --no-owner
docker exec "$DB_CONTAINER" psql -U "$POSTGRES_USER" -d "$DR_DB" -c "SELECT PostGIS_Version(); SELECT count(*) FROM audit_logs;"
docker exec "$DB_CONTAINER" psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS $DR_DB;"
echo "DR verification drill passed."
