#!/usr/bin/env bash
set -e

# Daily Automated PostgreSQL Backup Script for CGMS
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." >/dev/null 2>&1 && pwd )"
cd "$DIR"

echo "Running CGMS daily database backup via Django management command..."
.venv/bin/python backend/manage.py backup_database

echo "Backup complete. Retaining backups in: $DIR/backups"
