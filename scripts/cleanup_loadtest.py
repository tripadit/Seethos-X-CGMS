#!/usr/bin/env python3
"""
Teardown and cleanup script for load test database and media artifacts.
Removes complaints and associated media files generated during load testing.
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / 'backend'
sys.path.insert(0, str(BACKEND_DIR))

os.environ['DJANGO_SETTINGS_MODULE'] = 'cgms_project.settings'
os.environ['DB_NAME'] = 'cgms_loadtest'

import django
django.setup()

from grievances.models import Complaint, ComplaintLink, ReassignmentLog
from authentication.models import User, Citizen, OTPRequest
from notifications.models import NotificationLog

def cleanup_loadtest():
    print("=" * 70)
    print("CLEANING UP LOAD TEST DATABASE & MEDIA ARTIFACTS: cgms_loadtest")
    print("=" * 70)

    # 1. Clean up media files on disk for all complaints in loadtest DB
    complaints = Complaint.objects.all()
    media_count = 0
    for comp in complaints:
        for fld in [comp.image, comp.voice_note, comp.resolution_proof]:
            if fld and hasattr(fld, 'path'):
                try:
                    if os.path.isfile(fld.path):
                        os.remove(fld.path)
                        media_count += 1
                except Exception as e:
                    print(f"Warning: could not delete {fld.path}: {e}")

    print(f"[OK] Removed {media_count} media files associated with load test complaints.")

    # 2. Reset database state
    ComplaintLink.objects.all().delete()
    ReassignmentLog.objects.all().delete()
    complaint_count = complaints.count()
    Complaint.objects.all().delete()
    print(f"[OK] Deleted {complaint_count} load test complaints.")

    # 3. Clean up OTPs and Notification logs
    otps = OTPRequest.objects.all().delete()
    notifs = NotificationLog.objects.all().delete()
    print(f"[OK] Cleaned up load test OTPs and Notification logs.")
    print("=" * 70)
    print("LOAD TEST CLEANUP COMPLETE")
    print("=" * 70)

if __name__ == '__main__':
    cleanup_loadtest()
