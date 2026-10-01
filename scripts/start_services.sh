#!/usr/bin/env bash
# Start all CGMS services in background
set -e
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONUNBUFFERED=1

echo "Checking Redis..."
brew services start redis 2>/dev/null || redis-server --daemonize yes 2>/dev/null || true

echo "Starting Django API Server on http://localhost:8000..."
cd "$PROJECT_ROOT/backend"
nohup ../.venv/bin/python manage.py runserver 0.0.0.0:8000 --insecure </dev/null > "$PROJECT_ROOT/logs_django.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_django"
disown || true

echo "Starting Celery Worker..."
nohup ../.venv/bin/celery -A cgms_project worker -P solo -Q default,sms,celery -l info </dev/null > "$PROJECT_ROOT/logs_celery_worker.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_celery_worker"
disown || true

echo "Starting Celery Beat..."
nohup ../.venv/bin/celery -A cgms_project beat -l info </dev/null > "$PROJECT_ROOT/logs_celery_beat.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_celery_beat"
disown || true

echo "Starting Citizen Portal on http://localhost:5173..."
cd "$PROJECT_ROOT/citizen-portal"
nohup npx vite --host 0.0.0.0 --port 5173 </dev/null > "$PROJECT_ROOT/logs_citizen_portal.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_citizen"
disown || true

echo "Starting Staff Dashboard on http://localhost:5174..."
cd "$PROJECT_ROOT/staff-dashboard"
nohup npx vite --host 0.0.0.0 --port 5174 </dev/null > "$PROJECT_ROOT/logs_staff_dashboard.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_staff"
disown || true

echo ""
echo "========================================================="
echo "All CGMS services started successfully!"
echo "  Citizen Portal:  http://localhost:5173"
echo "  Staff Dashboard: http://localhost:5174"
echo "  Django API Docs: http://localhost:8000/api/docs/"
echo ""
echo "  Logs: $PROJECT_ROOT/logs_*.log"
echo "  To stop all services: ./scripts/stop_services.sh"
echo "========================================================="
