#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality Grievance Management System (CGMS)
# Parameter Store Environment Renderer (deploy/render_env.sh)
#
# Fetches all configuration and secrets from AWS Systems Manager (SSM)
# Parameter Store under /cgms/<environment>/ using the EC2 IAM Instance Profile.
# No secrets or passwords are ever stored in git or printed in logs.
# ==============================================================================
set -euo pipefail

ENVIRONMENT="${1:-staging}"
AWS_REGION="${AWS_REGION:-ap-south-1}"
TARGET_ENV_FILE="${2:-/srv/cgms/.env}"

if [ "$ENVIRONMENT" != "staging" ] && [ "$ENVIRONMENT" != "production" ]; then
    echo "[!] Error: Invalid environment '${ENVIRONMENT}'. Must be 'staging' or 'production'." >&2
    exit 1
fi

echo "[*] Fetching configuration from AWS SSM Parameter Store (/cgms/${ENVIRONMENT}/, region: ${AWS_REGION})..."

# Query SSM Parameter Store recursively under /cgms/<env>/
SSM_OUTPUT=$(aws ssm get-parameters-by-path \
    --path "/cgms/${ENVIRONMENT}/" \
    --with-decryption \
    --recursive \
    --region "$AWS_REGION" \
    --output json 2>/dev/null || true)

if [ -z "$SSM_OUTPUT" ] || [ "$SSM_OUTPUT" = "null" ]; then
    echo "[!] Error: Unable to fetch parameters from SSM at /cgms/${ENVIRONMENT}/." >&2
    echo "    Check IAM instance profile permissions and SSM Parameter Store path." >&2
    exit 1
fi

TARGET_DIR="$(dirname "$TARGET_ENV_FILE")"
mkdir -p "$TARGET_DIR"

TMP_ENV=$(mktemp)
chmod 600 "$TMP_ENV"

cat << EOF > "$TMP_ENV"
# ==============================================================================
# CGMS Environment Configuration (${ENVIRONMENT^^})
# Rendered at $(date -u +'%Y-%m-%d %H:%M:%SZ') by deploy/render_env.sh
# DO NOT EDIT DIRECTLY. Managed via AWS SSM Parameter Store (/cgms/${ENVIRONMENT}/)
# ==============================================================================
ENVIRONMENT=${ENVIRONMENT}
EOF

# Parse parameters using Python (guaranteed present on Ubuntu)
python3 -c "
import json, sys

data = json.loads(sys.argv[1])
params = data.get('Parameters', [])
prefix = f'/cgms/{sys.argv[2]}/'

count = 0
for p in sorted(params, key=lambda x: x['Name']):
    name = p['Name']
    if name.startswith(prefix):
        var_name = name[len(prefix):]
        val = p['Value']
        count += 1
        if '\n' in val or '\"' in val or ' ' in val:
            safe_val = val.replace('\\\\', '\\\\\\\\').replace('\"', '\\\\\"')
            print(f'{var_name}=\"{safe_val}\"')
        else:
            print(f'{var_name}={val}')

if count == 0:
    sys.exit(2)
" "$SSM_OUTPUT" "$ENVIRONMENT" >> "$TMP_ENV"

PARSER_STATUS=$?
if [ $PARSER_STATUS -eq 2 ]; then
    echo "[!] Warning: No parameters found under /cgms/${ENVIRONMENT}/ in SSM." >&2
    rm -f "$TMP_ENV"
    exit 1
fi

# Move atomically into destination
mv -f "$TMP_ENV" "$TARGET_ENV_FILE"
chmod 600 "$TARGET_ENV_FILE"

if id "cgms" &>/dev/null; then
    chown cgms:cgms "$TARGET_ENV_FILE"
fi

echo "[+] Rendered ${TARGET_ENV_FILE} with strict 0600 permissions."
