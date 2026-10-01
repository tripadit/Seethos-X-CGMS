#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality CGMS - Go-Live Shortcut
# Switches SMS runtime mode to LIVE for all citizens
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${SCRIPT_DIR}/deploy/sms_mode.sh" live "$@"
