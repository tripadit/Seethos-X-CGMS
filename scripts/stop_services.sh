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

# Fallback cleanup by process name
pkill -f "runserver 0.0.0.0:8000" 2>/dev/null || true
pkill -f "celery -A cgms_project worker" 2>/dev/null || true
pkill -f "celery -A cgms_project beat" 2>/dev/null || true
pkill -f "vite --port 5173" 2>/dev/null || true
pkill -f "vite --port 5174" 2>/dev/null || true

echo "All CGMS services stopped."
