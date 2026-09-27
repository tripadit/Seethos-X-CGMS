#!/usr/bin/env python3
"""
Setup and seed dedicated load test database: cgms_loadtest
Keeps production and development databases completely isolated from stress testing.
"""
import os
import sys
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / 'backend'
VENV_PYTHON = BASE_DIR / '.venv' / 'bin' / 'python'

if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)

def run_cmd(cmd, env_vars=None, check=True):
    env = os.environ.copy()
    if env_vars:
        env.update(env_vars)
    print(f"[RUN] {' '.join(cmd)}")
    res = subprocess.run(cmd, env=env, cwd=str(BACKEND_DIR))
    if check and res.returncode != 0:
        print(f"[ERROR] Command failed with exit code {res.returncode}")
        sys.exit(res.returncode)

def main():
    print("=" * 70)
    print("SETTING UP DEDICATED LOAD TEST DATABASE: cgms_loadtest")
    print("=" * 70)

    # 1. Create database and extensions if needed via psql
    loadtest_env = {
        'DB_NAME': 'cgms_loadtest',
        'SPARROW_SMS_USE_MOCK': 'true',
        'WHATSAPP_USE_MOCK': 'true',
    }

    subprocess.run(
        ["psql", "-d", "postgres", "-c", "CREATE DATABASE cgms_loadtest;"],
        capture_output=True
    )
    subprocess.run(
        ["psql", "-d", "cgms_loadtest", "-c", "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pg_trgm;"],
        check=True
    )
    print("[OK] Database cgms_loadtest verified with PostGIS & pg_trgm extensions.")

    # 2. Run Migrations
    print("\n--> Applying database migrations to cgms_loadtest...")
    run_cmd([str(VENV_PYTHON), "manage.py", "migrate"], env_vars=loadtest_env)

    # 3. Seed Masterdata
    print("\n--> Seeding categories, wards, and departments into cgms_loadtest...")
    run_cmd([str(VENV_PYTHON), "manage.py", "seed_data"], env_vars=loadtest_env)

    # 4. Create Fake Load Test Accounts and Test Complaints
    print("\n--> Creating dedicated fake load test accounts and test complaints...")
    seed_script = """
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cgms_project.settings')
django.setup()

from authentication.models import User, Citizen
from masterdata.models import Department, Category, Ward
from grievances.models import Complaint

# 1. Fake Department Head
infra_dept = Department.objects.filter(code='DEPT_ROADS').first() or Department.objects.first()
user_infra, _ = User.objects.update_or_create(
    username='loadtest-dept-infra',
    defaults={
        'first_name': 'LoadTest',
        'last_name': 'Staff',
        'phone': '9800000099',
        'role': User.Role.DEPT_HEAD,
        'department': infra_dept,
        'is_staff': True,
        'is_phone_verified': True,
        'must_change_password': False,
    }
)
user_infra.set_password('LoadTestPass2026!')
user_infra.save()

# 2. Fake Super Admin
user_admin, _ = User.objects.update_or_create(
    username='loadtest-admin',
    defaults={
        'first_name': 'LoadTest',
        'last_name': 'Admin',
        'phone': '9800000098',
        'role': User.Role.SUPER_ADMIN,
        'is_staff': True,
        'is_superuser': True,
        'is_phone_verified': True,
        'must_change_password': False,
    }
)
user_admin.set_password('LoadTestPass2026!')
user_admin.save()

# 3. Fake Citizen
user_cit, _ = User.objects.update_or_create(
    username='citizen_9800000001',
    defaults={
        'first_name': 'Test',
        'last_name': 'Citizen',
        'phone': '9800000001',
        'role': User.Role.CITIZEN,
        'is_phone_verified': True,
    }
)
citizen, _ = Citizen.objects.update_or_create(
    user=user_cit,
    defaults={'phone': '9800000001', 'full_name': 'Test Citizen', 'whatsapp_consent': True}
)

# 4. Seed 50 Complaints assigned to loadtest-dept-infra for concurrency testing
cat = Category.objects.filter(default_department=infra_dept).first() or Category.objects.first()
ward = Ward.objects.first()

created_count = 0
for i in range(1, 51):
    token = f"CGMS-LOAD-{i:04d}"
    comp, created = Complaint.objects.update_or_create(
        token=token,
        defaults={
            'title': f'Load Test Road Damage Issue #{i}',
            'description': f'Simulated issue #{i} for concurrency stress testing.',
            'category': cat,
            'department': infra_dept,
            'citizen': citizen,
            'effective_ward': ward,
            'status': Complaint.Status.ASSIGNED,
            'priority': Complaint.Priority.MEDIUM,
        }
    )
    if created:
        created_count += 1

print(f"Successfully seeded loadtest accounts (loadtest-dept-infra, loadtest-admin) and {created_count} complaints.")
"""
    run_cmd([str(VENV_PYTHON), "-c", seed_script], env_vars=loadtest_env)

    print("\n" + "=" * 70)
    print("cgms_loadtest DATABASE READY FOR LOAD TESTING")
    print("To run Gunicorn against this isolated database, execute:")
    print("  export DB_NAME=cgms_loadtest")
    print("  gunicorn -c deploy/gunicorn.conf.py cgms_project.wsgi:application")
    print("=" * 70)

if __name__ == '__main__':
    main()
