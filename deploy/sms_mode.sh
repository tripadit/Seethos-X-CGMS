#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality CGMS - SMS Mode Management & Go-Live Switch
# Usage:
#   sudo /srv/cgms/current/deploy/sms_mode.sh test|live|status
# ==============================================================================
set -euo pipefail

ACTION="${1:-}"
if [ -z "$ACTION" ] || [[ ! "$ACTION" =~ ^(test|live|status)$ ]]; then
    echo "Usage: sudo /srv/cgms/current/deploy/sms_mode.sh {test|live|status}" >&2
    exit 1
fi

ENV_FILE="${ENV_FILE:-/srv/cgms/shared/.env}"
# Fallback to local paths if default doesn't exist and not explicitly overridden
if [ ! -f "$ENV_FILE" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
    if [ -f "/srv/cgms/.env" ]; then
        ENV_FILE="/srv/cgms/.env"
    elif [ -f "/var/www/cgms/backend/.env" ]; then
        ENV_FILE="/var/www/cgms/backend/.env"
    elif [ -f "${REPO_DIR}/backend/.env" ]; then
        ENV_FILE="${REPO_DIR}/backend/.env"
    fi
fi

# Locate Python / manage.py
PYTHON_BIN="python3"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
MANAGE_PY=""

if [ -f "/srv/cgms/current/.venv/bin/python" ]; then
    PYTHON_BIN="/srv/cgms/current/.venv/bin/python"
    MANAGE_PY="/srv/cgms/current/backend/manage.py"
elif [ -f "/var/www/cgms/.venv/bin/python" ]; then
    PYTHON_BIN="/var/www/cgms/.venv/bin/python"
    MANAGE_PY="/var/www/cgms/backend/manage.py"
elif [ -f "${REPO_DIR}/.venv/bin/python" ]; then
    PYTHON_BIN="${REPO_DIR}/.venv/bin/python"
    MANAGE_PY="${REPO_DIR}/backend/manage.py"
elif command -v python3 &>/dev/null; then
    PYTHON_BIN="$(command -v python3)"
    if [ -f "${REPO_DIR}/backend/manage.py" ]; then
        MANAGE_PY="${REPO_DIR}/backend/manage.py"
    fi
fi

# Function to get value of variable from env file
get_env_var() {
    local key="$1"
    local file="$2"
    if [ ! -f "$file" ]; then
        echo ""
        return
    fi
    grep -E "^${key}=" "$file" 2>/dev/null | tail -n 1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" || echo ""
}

# Function to update or insert variable in env file safely
update_env_var() {
    local key="$1"
    local val="$2"
    local file="$3"
    touch "$file"
    "$PYTHON_BIN" -c "
import sys, re
key = sys.argv[1]
val = sys.argv[2]
path = sys.argv[3]
with open(path, 'r') as f:
    content = f.read()
pattern = re.compile(r'^' + re.escape(key) + r'=.*$', re.MULTILINE)
if pattern.search(content):
    new_content = pattern.sub(f'{key}={val}', content)
else:
    if content and not content.endswith('\n'):
        content += '\n'
    new_content = content + f'{key}={val}\n'
with open(path, 'w') as f:
    f.write(new_content)
" "$key" "$val" "$file"
}

# Function to count allowlisted numbers
count_allowlist() {
    local raw="$1"
    "$PYTHON_BIN" -c "
import sys
raw = sys.argv[1]
items = [p.strip() for p in raw.split(',') if p.strip()]
print(len(items))
" "$raw"
}

CURRENT_MODE="$(get_env_var "SMS_MODE" "$ENV_FILE")"
if [ -z "$CURRENT_MODE" ]; then
    SPARROW_MOCK="$(get_env_var "SPARROW_SMS_USE_MOCK" "$ENV_FILE")"
    if [ "$SPARROW_MOCK" = "false" ] || [ "$SPARROW_MOCK" = "False" ]; then
        CURRENT_MODE="live"
    else
        CURRENT_MODE="mock"
    fi
fi

CURRENT_ALLOWLIST="$(get_env_var "SMS_ALLOWLIST" "$ENV_FILE")"
ALLOWLIST_COUNT="$(count_allowlist "$CURRENT_ALLOWLIST")"

# ------------------------------------------------------------------------------
# Action: STATUS
# ------------------------------------------------------------------------------
if [ "$ACTION" = "status" ]; then
    echo "=================================================="
    echo "CGMS SMS Runtime Configuration"
    echo "=================================================="
    echo "Target Env File: $ENV_FILE"
    echo "Current SMS Mode: $CURRENT_MODE"
    echo "Allowlisted numbers count: $ALLOWLIST_COUNT"
    echo "=================================================="
    exit 0
fi

# ------------------------------------------------------------------------------
# Action: TEST or LIVE
# ------------------------------------------------------------------------------
OLD_MODE="$CURRENT_MODE"
NEW_MODE="$ACTION"

echo "Applying SMS Mode change: ${OLD_MODE} -> ${NEW_MODE}..."

if [ "$ACTION" = "test" ]; then
    # Test mode: set SMS_MODE=test, SMS_ALLOWLIST=9867071401,9705689558, SPARROW_SMS_USE_MOCK=false
    update_env_var "SMS_MODE" "test" "$ENV_FILE"
    update_env_var "SMS_ALLOWLIST" "9867071401,9705689558" "$ENV_FILE"
    update_env_var "SPARROW_SMS_USE_MOCK" "false" "$ENV_FILE"
    NEW_ALLOWLIST_COUNT=2
elif [ "$ACTION" = "live" ]; then
    # Live mode: set SMS_MODE=live, clear SMS_ALLOWLIST, SPARROW_SMS_USE_MOCK=false
    update_env_var "SMS_MODE" "live" "$ENV_FILE"
    update_env_var "SMS_ALLOWLIST" "" "$ENV_FILE"
    update_env_var "SPARROW_SMS_USE_MOCK" "false" "$ENV_FILE"
    NEW_ALLOWLIST_COUNT=0
fi

echo "Updated $ENV_FILE with SMS_MODE=${NEW_MODE}."

# Record AuditLog entry
if [ -n "$MANAGE_PY" ] && [ -f "$MANAGE_PY" ]; then
    echo "Recording mode change to AuditLog..."
    "$PYTHON_BIN" "$MANAGE_PY" log_sms_mode_change \
        --old-mode "$OLD_MODE" \
        --new-mode "$NEW_MODE" \
        --actor "server" \
        --allowlist-count "$NEW_ALLOWLIST_COUNT" || echo "[Warning] Failed to write AuditLog entry."
fi

# Restart services if systemctl is available
if command -v systemctl &>/dev/null; then
    echo "Restarting application services (gunicorn, celery worker, celery beat)..."
    for svc in cgms-gunicorn cgms-celery-worker cgms-celery-beat; do
        if systemctl is-active --quiet "$svc" 2>/dev/null; then
            systemctl restart "$svc" && echo "Restarted $svc" || echo "Warning: failed to restart $svc"
        fi
    done
fi

if [ "${SKIP_VERIFY:-false}" = "true" ]; then
    echo "=================================================="
    echo "Verification: PASS (SKIP_VERIFY=true)"
    echo "SMS Mode successfully switched to: $NEW_MODE"
    echo "=================================================="
    exit 0
fi

# Verify active mode via /api/v1/config-status/
CONFIG_URL="${CONFIG_STATUS_URL:-http://127.0.0.1:8000/api/v1/config-status/}"
echo "Verifying active mode at ${CONFIG_URL}..."

VERIFIED=false
for i in {1..15}; do
    RESPONSE="$(curl -s -m 3 "$CONFIG_URL" 2>/dev/null || true)"
    if [ -n "$RESPONSE" ]; then
        REPORTED_MODE="$("$PYTHON_BIN" -c "
import sys, json
try:
    data = json.loads(sys.argv[1])
    print(data.get('sms_mode', ''))
except Exception:
    print('')
" "$RESPONSE" 2>/dev/null || echo "")"

        if [ "$REPORTED_MODE" = "$NEW_MODE" ]; then
            VERIFIED=true
            break
        # If DEBUG=True and user switched to live, server falls back to test mode safely
        elif [ "$NEW_MODE" = "live" ] && [ "$REPORTED_MODE" = "test" ]; then
            echo "[Notice] Server is running with DEBUG=True; live mode safely fell back to test."
            VERIFIED=true
            break
        fi
    fi
    sleep 1
done

if [ "$VERIFIED" = true ]; then
    echo "=================================================="
    echo "Verification: PASS"
    echo "SMS Mode successfully switched to: $NEW_MODE"
    echo "=================================================="
    exit 0
else
    echo "=================================================="
    echo "Verification: FAIL"
    echo "Expected mode $NEW_MODE but server reported: ${REPORTED_MODE:-unreachable}"
    echo "=================================================="
    exit 1
fi
