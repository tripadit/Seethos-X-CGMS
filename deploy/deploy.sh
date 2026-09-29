#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality Grievance Management System (CGMS)
# Zero-Downtime Deployment & Automated Rollback Script (deploy/deploy.sh)
#
# Usage:
#   sudo /srv/cgms/current/deploy/deploy.sh <git-tag> [staging|production]
#
# Flow:
#   1. Checks out tag into /srv/cgms/releases/<tag>
#   2. Builds Python venv and installs requirements.txt
#   3. Builds Citizen Portal & Staff Dashboard frontends
#   4. Renders /srv/cgms/.env from AWS SSM Parameter Store
#   5. Runs database migrations and collectstatic
#   6. Gracefully switches /srv/cgms/current symlink
#   7. Reloads Gunicorn (SIGHUP) and restarts Celery workers
#   8. Verifies /health endpoint; automatically rolls back if health check fails
#   9. Retains last 5 releases and prunes older versions
# ==============================================================================
set -euo pipefail

GIT_TAG="${1:-}"
if [ -z "$GIT_TAG" ]; then
    echo "Usage: $0 <git-tag> [staging|production]" >&2
    exit 1
fi

APP_BASE="/srv/cgms"
RELEASES_DIR="${APP_BASE}/releases"
CURRENT_LINK="${APP_BASE}/current"
RELEASE_DIR="${RELEASES_DIR}/${GIT_TAG}"
REPO_DIR="${APP_BASE}/repo"

ENVIRONMENT="${2:-}"
if [ -z "$ENVIRONMENT" ]; then
    if [ -f "${APP_BASE}/.env" ]; then
        ENVIRONMENT=$(grep -E '^ENVIRONMENT=' "${APP_BASE}/.env" | cut -d'=' -f2 | tr -d '"' | tr -d "'" || true)
    fi
    ENVIRONMENT="${ENVIRONMENT:-staging}"
fi

echo "================================================================================"
echo "DEPLOYING CGMS RELEASE: ${GIT_TAG} (${ENVIRONMENT^^})"
echo "Timestamp: $(date -u +'%Y-%m-%d %H:%M:%SZ')"
echo "================================================================================"

mkdir -p "$RELEASES_DIR"
mkdir -p "${APP_BASE}/static"
mkdir -p "${APP_BASE}/media"
mkdir -p "/var/log/cgms"
mkdir -p "/var/run/celery"

PREV_RELEASE=""
if [ -L "$CURRENT_LINK" ]; then
    PREV_RELEASE="$(readlink -f "$CURRENT_LINK" || true)"
fi

cleanup_on_failure() {
    echo ""
    echo "[!] Deployment failed! Initiating rollback..."
    if [ -n "$PREV_RELEASE" ] && [ -d "$PREV_RELEASE" ]; then
        echo "[*] Restoring previous release: ${PREV_RELEASE} -> ${CURRENT_LINK}..."
        ln -sfn "$PREV_RELEASE" "$CURRENT_LINK"
        echo "[*] Reloading Gunicorn and restarting Celery for rollback release..."
        systemctl reload cgms-gunicorn || systemctl restart cgms-gunicorn || true
        systemctl restart cgms-celery-worker || true
        systemctl restart cgms-celery-beat || true
        echo "[+] Rollback to ${PREV_RELEASE} completed."
    else
        echo "[!] No previous release available to rollback to."
    fi
    exit 1
}

# Trap unexpected errors and trigger rollback
trap cleanup_on_failure ERR

# ------------------------------------------------------------------------------
# 1. Fetch and checkout tag
# ------------------------------------------------------------------------------
echo "[1/8] Checking out release ${GIT_TAG}..."
if [ -d "$REPO_DIR/.git" ]; then
    cd "$REPO_DIR"
    git fetch --tags --prune
else
    echo "[*] Cloning repository into ${REPO_DIR}..."
    mkdir -p "$REPO_DIR"
    # Assumes origin is configured or local checkout available
    git clone . "$REPO_DIR" || git clone /srv/cgms/current "$REPO_DIR"
    cd "$REPO_DIR"
fi

rm -rf "$RELEASE_DIR"
mkdir -p "$RELEASE_DIR"
git archive "$GIT_TAG" | tar -x -C "$RELEASE_DIR"
cd "$RELEASE_DIR"

# ------------------------------------------------------------------------------
# 2. Python Virtual Environment & Dependencies
# ------------------------------------------------------------------------------
echo "[2/8] Setting up Python virtual environment..."
python3 -m venv "${RELEASE_DIR}/.venv"
"${RELEASE_DIR}/.venv/bin/pip" install --upgrade pip setuptools wheel --quiet
"${RELEASE_DIR}/.venv/bin/pip" install -r "${RELEASE_DIR}/backend/requirements.txt" --quiet

# ------------------------------------------------------------------------------
# 3. Build Frontends (Vite SPA)
# ------------------------------------------------------------------------------
echo "[3/8] Building Citizen Portal and Staff Dashboard frontends..."
cd "${RELEASE_DIR}/citizen-portal"
npm ci --silent || npm install --silent
npm run build --silent

cd "${RELEASE_DIR}/staff-dashboard"
npm ci --silent || npm install --silent
npm run build --silent

cd "$RELEASE_DIR"

# ------------------------------------------------------------------------------
# 4. Render Environment Configuration from AWS SSM Parameter Store
# ------------------------------------------------------------------------------
echo "[4/8] Fetching secrets and configuration from AWS SSM..."
chmod +x "${RELEASE_DIR}/deploy/render_env.sh"
"${RELEASE_DIR}/deploy/render_env.sh" "$ENVIRONMENT" "${APP_BASE}/.env"

# Symlink .env into backend
ln -sf "${APP_BASE}/.env" "${RELEASE_DIR}/backend/.env"

# ------------------------------------------------------------------------------
# 5. Database Migrations & Collect Static
# ------------------------------------------------------------------------------
echo "[5/8] Running database migrations..."
cd "${RELEASE_DIR}/backend"
"${RELEASE_DIR}/.venv/bin/python" manage.py migrate --noinput

echo "[*] Collecting static assets..."
"${RELEASE_DIR}/.venv/bin/python" manage.py collectstatic --noinput --clear

# ------------------------------------------------------------------------------
# 6. Switch Symlink (Atomic Zero-Downtime Cutover)
# ------------------------------------------------------------------------------
echo "[6/8] Switching live symlink to release ${GIT_TAG}..."
ln -sfn "$RELEASE_DIR" "$CURRENT_LINK"

# Ensure correct file permissions
if id "cgms" &>/dev/null; then
    chown -R cgms:cgms "$RELEASE_DIR"
    chown -h cgms:cgms "$CURRENT_LINK"
    chown -R cgms:cgms "${APP_BASE}/static"
    chown -R cgms:cgms "/var/log/cgms"
    chown -R cgms:cgms "/var/run/celery"
fi

# ------------------------------------------------------------------------------
# 7. Graceful Service Reloads
# ------------------------------------------------------------------------------
echo "[7/8] Gracefully reloading application services..."
if systemctl is-active --quiet cgms-gunicorn; then
    systemctl reload cgms-gunicorn
else
    systemctl restart cgms-gunicorn
fi

systemctl restart cgms-celery-worker
systemctl restart cgms-celery-beat

# Reload nginx configuration if changed
if systemctl is-active --quiet nginx; then
    nginx -t && systemctl reload nginx
fi

# ------------------------------------------------------------------------------
# 8. Health Check Verification
# ------------------------------------------------------------------------------
echo "[8/8] Verifying application health status (/health/)..."
HEALTH_URL="http://127.0.0.1:8000/health/"
HEALTH_OK=false

for i in {1..30}; do
    STATUS_CODE=$(curl -s -o /tmp/cgms_health_response.json -w "%{http_code}" "$HEALTH_URL" || true)
    if [ "$STATUS_CODE" = "200" ]; then
        if grep -q '"status":[[:space:]]*"healthy"' /tmp/cgms_health_response.json 2>/dev/null; then
            HEALTH_OK=true
            break
        fi
    fi
    echo "    Health check attempt ${i}/30 returned HTTP ${STATUS_CODE}. Waiting 2s..."
    sleep 2
done

if [ "$HEALTH_OK" != "true" ]; then
    echo "[!] Health check failed after 30 attempts!"
    cleanup_on_failure
fi

echo "[+] Health check PASSED: backend is healthy and responding."

# ------------------------------------------------------------------------------
# Release Pruning: Retain last 5 releases
# ------------------------------------------------------------------------------
echo "[*] Pruning older releases (keeping latest 5)..."
cd "$RELEASES_DIR"
# List all release directories sorted by modification time, skip the 5 newest
ls -1dt "${RELEASES_DIR}"/* 2>/dev/null | tail -n +6 | while read -r old_release; do
    if [ -d "$old_release" ] && [ "$old_release" != "$RELEASE_DIR" ] && [ "$old_release" != "$PREV_RELEASE" ]; then
        echo "    Removing obsolete release: $(basename "$old_release")"
        rm -rf "$old_release"
    fi
done

# Clear trap
trap - ERR

echo "================================================================================"
echo "DEPLOYMENT COMPLETED SUCCESSFULLY: ${GIT_TAG} (${ENVIRONMENT^^})"
echo "================================================================================"
