#!/usr/bin/env bash
# Start all CGMS services in background
set -e
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONUNBUFFERED=1

echo "Checking Redis..."
brew services start redis 2>/dev/null || redis-server --daemonize yes 2>/dev/null || true

echo "Starting Django API Server on http://localhost:8000..."
cd "$PROJECT_ROOT/backend"
nohup ../.venv/bin/python manage.py runserver 0.0.0.0:8000 > "$PROJECT_ROOT/logs_django.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_django"

echo "Starting Celery Worker..."
nohup ../.venv/bin/celery -A cgms_project worker -P solo -l info > "$PROJECT_ROOT/logs_celery_worker.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_celery_worker"

echo "Starting Celery Beat..."
nohup ../.venv/bin/celery -A cgms_project beat -l info > "$PROJECT_ROOT/logs_celery_beat.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_celery_beat"

echo "Starting Citizen Portal on http://localhost:5173..."
cd "$PROJECT_ROOT/citizen-portal"
nohup npm run dev > "$PROJECT_ROOT/logs_citizen_portal.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_citizen"

echo "Starting Staff Dashboard on http://localhost:5174..."
cd "$PROJECT_ROOT/staff-dashboard"
nohup npm run dev > "$PROJECT_ROOT/logs_staff_dashboard.log" 2>&1 &
echo $! > "$PROJECT_ROOT/.pid_staff"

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
