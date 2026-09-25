#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality CGMS Automated Backup Script
# Backs up PostgreSQL database and uploaded media files with 14-day retention.
# Designed to run via daily cron (e.g. 02:00 AM).
# ==============================================================================
set -euo pipefail

# Configuration
BACKUP_DIR="/var/backups/cgms"
TIMESTAMP="$(date +'%Y%m%d_%H%M%S')"
RETENTION_DAYS=14

# Database credentials (read from environment or .env)
ENV_FILE="/var/www/cgms/backend/.env"
if [ -f "$ENV_FILE" ]; then
    export $(grep -v '^#' "$ENV_FILE" | xargs)
fi

DB_NAME="${DB_NAME:-cgms_prod_db}"
DB_USER="${DB_USER:-cgms_db_user}"
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-5432}"

MEDIA_SRC="/var/www/cgms/backend/media"

# Create backup directories
mkdir -p "${BACKUP_DIR}/db"
mkdir -p "${BACKUP_DIR}/media"

echo "[$(date +'%Y-%m-%d %H:%M:%S')] Starting CGMS automated backup..."

# 1. PostgreSQL Database Dump (Custom compressed format)
DB_BACKUP_FILE="${BACKUP_DIR}/db/cgms_db_${TIMESTAMP}.dump"
echo "[1/3] Dumping PostgreSQL database '${DB_NAME}'..."
PGPASSWORD="${DB_PASSWORD:-}" pg_dump \
    -h "$DB_HOST" \
    -p "$DB_PORT" \
    -U "$DB_USER" \
    -F c \
    -b \
    -v \
    -f "$DB_BACKUP_FILE" \
    "$DB_NAME"
echo "Database dump complete: ${DB_BACKUP_FILE} ($(du -h "$DB_BACKUP_FILE" | cut -f1))"

# 2. Uploaded Media Backup (Photos, voice notes, resolution proofs)
MEDIA_BACKUP_FILE="${BACKUP_DIR}/media/cgms_media_${TIMESTAMP}.tar.gz"
echo "[2/3] Archiving media files from '${MEDIA_SRC}'..."
if [ -d "$MEDIA_SRC" ]; then
    tar -czf "$MEDIA_BACKUP_FILE" -C "/var/www/cgms/backend" media/
    echo "Media backup complete: ${MEDIA_BACKUP_FILE} ($(du -h "$MEDIA_BACKUP_FILE" | cut -f1))"
else
    echo "Media directory not found; skipping media archive."
fi

# 3. Retention Cleanup: Prune backups older than 14 days
echo "[3/3] Pruning backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}/db" -type f -name "cgms_db_*.dump" -mtime +"$RETENTION_DAYS" -exec rm -v {} \;
find "${BACKUP_DIR}/media" -type f -name "cgms_media_*.tar.gz" -mtime +"$RETENTION_DAYS" -exec rm -v {} \;

echo "[$(date +'%Y-%m-%d %H:%M:%S')] CGMS automated backup completed successfully."
