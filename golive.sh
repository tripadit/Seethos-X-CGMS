#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality CGMS - Go-Live Shortcut
# Switches SMS runtime mode to LIVE for all citizens
# Usage:
#   sudo /srv/cgms/current/golive.sh
#   (Delegates to: sudo /srv/cgms/current/deploy/sms_mode.sh live)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${SCRIPT_DIR}/deploy/sms_mode.sh" live "$@"
