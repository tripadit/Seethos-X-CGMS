# CGMS Load & Concurrency Testing Guide

## Database Isolation & Safety Architecture

To strictly protect real municipal records and production databases (`cgms_db`) from data corruption, row bloat, and accidental status mutations:

1. **Dedicated Database (`cgms_loadtest`):**
   All load testing scripts (`k6_browse_track.js`, `k6_citizen_file.js`, `k6_dept_head_resolve.js`, and `run_local_benchmark.py`) run **exclusively** against `cgms_loadtest`.
2. **Hard Runtime Guard:**
   Before executing a single virtual user iteration, every load test script queries `GET /api/v1/config-status/` and verifies:
   - `db_name == "cgms_loadtest"`
   If the target server is connected to any other database (such as `cgms_db`), the scripts **strictly refuse to run and exit with code 1**.
3. **Dedicated Test Accounts:**
   - Department Head: `loadtest-dept-infra` (Password: `LoadTestPass2026!`)
   - Super Admin: `loadtest-admin` (Password: `LoadTestPass2026!`)
   - Test Citizens: `citizen_9800000001` through `citizen_9800000050`

---

## Setting Up the Isolated Load Test Database

Run the automated provisioning script:
```bash
python scripts/setup_loadtest_db.py
```
This script:
- Creates `cgms_loadtest` with PostgreSQL `postgis` and `pg_trgm` extensions.
- Applies all migrations.
- Seeds categories, wards, and departments.
- Seeds fake accounts and 50 isolated load-test complaints.

---

## Running the Server for Load Testing

Start Gunicorn or runserver using the dedicated loadtest settings module (`cgms_project.settings_loadtest`). This module enforces the `cgms_loadtest` database, configures high rate limits, and installs the in-memory fake Sparrow SMS client so zero carrier calls or SMS charges occur:
```bash
export DJANGO_SETTINGS_MODULE=cgms_project.settings_loadtest
gunicorn -c deploy/gunicorn.conf.py cgms_project.wsgi:application
```
Or with `manage.py runserver`:
```bash
python manage.py runserver 0.0.0.0:8000 --settings=cgms_project.settings_loadtest
```

---

## Executing the Load Tests

```bash
# 1. Public Browse & Track (50 VUs, 30s)
k6 run --vus 50 --duration 30s loadtest/k6_browse_track.js

# 2. Citizen Grievance Filing (50 VUs, 30s)
k6 run --vus 50 --duration 30s loadtest/k6_citizen_file.js

# 3. Department Head Listing & Resolution (50 VUs, 30s)
k6 run --vus 50 --duration 30s loadtest/k6_dept_head_resolve.js

# 4. Quick 100-request Concurrency Benchmark
python loadtest/run_local_benchmark.py
```

---

## Teardown & Media File Cleanup

To clean up complaints, uploaded media files, and temporary records created during load testing:
```bash
python scripts/cleanup_loadtest.py
```
This unlinks all uploaded image and media files from `backend/media/` and purges load test grievance records from `cgms_loadtest`.
