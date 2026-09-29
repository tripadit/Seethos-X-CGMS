#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality CGMS Automated Backup & Replication Script
# Backs up PostgreSQL database and uploaded media files with 30-day retention
# and optional offsite S3 / remote rsync replication.
# Designed to run via daily cron (e.g. 02:00 AM).
# ==============================================================================
set -euo pipefail

# Configuration
BACKUP_DIR="${CGMS_BACKUP_DIR:-/var/backups/cgms}"
TIMESTAMP="$(date +'%Y%m%d_%H%M%S')"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"

# Database credentials (read from environment or .env)
ENV_FILE="${ENV_FILE:-/var/www/cgms/backend/.env}"
if [ -f "$ENV_FILE" ]; then
    export $(grep -v '^#' "$ENV_FILE" | xargs)
fi

DB_NAME="${DB_NAME:-cgms_db}"
DB_USER="${DB_USER:-adittripathi}"
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-5432}"

MEDIA_SRC="${MEDIA_SRC:-/var/www/cgms/backend/media}"

# Create backup directories
mkdir -p "${BACKUP_DIR}/db"
mkdir -p "${BACKUP_DIR}/media"

echo "[$(date +'%Y-%m-%d %H:%M:%S')] Starting CGMS automated backup..."

# 1. PostgreSQL Database Dump (Custom compressed format)
DB_BACKUP_FILE="${BACKUP_DIR}/db/cgms_db_${TIMESTAMP}.dump"
echo "[1/4] Dumping PostgreSQL database '${DB_NAME}'..."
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
if [ "${USE_S3:-false}" = "true" ]; then
    echo "[2/4] USE_S3=true. Uploaded media is durably stored and versioned in private S3 bucket '${MEDIA_BUCKET:-}'. Skipping local filesystem tar."
    MEDIA_BACKUP_FILE=""
elif [ -d "$MEDIA_SRC" ]; then
    echo "[2/4] Archiving media files from '${MEDIA_SRC}'..."
    tar -czf "$MEDIA_BACKUP_FILE" -C "$(dirname "$MEDIA_SRC")" "$(basename "$MEDIA_SRC")"
    echo "Media backup complete: ${MEDIA_BACKUP_FILE} ($(du -h "$MEDIA_BACKUP_FILE" | cut -f1))"
else
    echo "[2/4] Media directory '${MEDIA_SRC}' not found; skipping media archive."
    MEDIA_BACKUP_FILE=""
fi

# 3. Generate SHA256 checksums
echo "[3/4] Generating checksums..."
sha256sum "$DB_BACKUP_FILE" > "${DB_BACKUP_FILE}.sha256"
if [ -f "$MEDIA_BACKUP_FILE" ]; then
    sha256sum "$MEDIA_BACKUP_FILE" > "${MEDIA_BACKUP_FILE}.sha256"
fi

# 4. Offsite Cloud Replication (Optional hook)
# Set OFFSITE_BACKUP_S3_URI="s3://cgms-backups-budhanilkantha/production" in .env
if [ -n "${OFFSITE_BACKUP_S3_URI:-}" ]; then
    echo "[*] Syncing backups to offsite storage: ${OFFSITE_BACKUP_S3_URI}..."
    if command -v aws &>/dev/null; then
        aws s3 cp "$DB_BACKUP_FILE" "${OFFSITE_BACKUP_S3_URI}/db/"
        aws s3 cp "${DB_BACKUP_FILE}.sha256" "${OFFSITE_BACKUP_S3_URI}/db/"
        if [ -f "$MEDIA_BACKUP_FILE" ]; then
            aws s3 cp "$MEDIA_BACKUP_FILE" "${OFFSITE_BACKUP_S3_URI}/media/"
            aws s3 cp "${MEDIA_BACKUP_FILE}.sha256" "${OFFSITE_BACKUP_S3_URI}/media/"
        fi
        echo "[+] Offsite S3 replication completed successfully."
    else
        echo "[-] WARNING: aws CLI not installed. Skipping offsite sync."
    fi
fi

# 5. Retention Cleanup: Prune backups older than RETENTION_DAYS days
echo "[4/4] Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}/db" -type f -name "cgms_db_*" -mtime +"$RETENTION_DAYS" -exec rm -v {} \;
find "${BACKUP_DIR}/media" -type f -name "cgms_media_*" -mtime +"$RETENTION_DAYS" -exec rm -v {} \;

echo "[$(date +'%Y-%m-%d %H:%M:%S')] CGMS automated backup completed successfully."
