#!/usr/bin/env bash
# Stop all CGMS services
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "Stopping CGMS services..."
for pidfile in "$PROJECT_ROOT"/.pid_*; do
    if [ -f "$pidfile" ]; then
        PID=$(cat "$pidfile")
        if kill -0 "$PID" 2>/dev/null; then
            kill "$PID" 2>/dev/null || true
        fi
        rm -f "$pidfile"
    fi
done

# Fallback cleanup by port and process name
lsof -ti:8000 | xargs kill -9 2>/dev/null || true
lsof -ti:5173 | xargs kill -9 2>/dev/null || true
lsof -ti:5174 | xargs kill -9 2>/dev/null || true
pkill -9 -f "manage.py runserver" 2>/dev/null || true
pkill -9 -f "celery -A cgms_project" 2>/dev/null || true
pkill -9 -f "vite" 2>/dev/null || true

echo "All CGMS services stopped."
