import os
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import Polygon
from authentication.models import User, Citizen
from masterdata.models import Ward, Department, Category


class Command(BaseCommand):
    help = "Seeds standard Wards, Departments, 8 Categories, and initial Staff & Citizen accounts."

    def handle(self, *args, **options):
        self.stdout.write("Seeding Kathmandu Metropolitan Wards...")
        
        # Kathmandu Wards with representative bounding polygons
        wards_data = [
            {
                'number': 1,
                'name': 'Naxal / Kamal Pokhari',
                'coords': [
                    (85.3200, 27.7080),
                    (85.3300, 27.7080),
                    (85.3300, 27.7180),
                    (85.3200, 27.7180),
                    (85.3200, 27.7080),
                ]
            },
            {
                'number': 2,
                'name': 'Lazimpat',
                'coords': [
                    (85.3150, 27.7181),
                    (85.3250, 27.7181),
                    (85.3250, 27.7280),
                    (85.3150, 27.7280),
                    (85.3150, 27.7181),
                ]
            },
            {
                'number': 3,
                'name': 'Maharajgunj',
                'coords': [
                    (85.3251, 27.7281),
                    (85.3380, 27.7281),
                    (85.3380, 27.7400),
                    (85.3251, 27.7400),
                    (85.3251, 27.7281),
                ]
            },
            {
                'number': 4,
                'name': 'Baluwatar',
                'coords': [
                    (85.3251, 27.7181),
                    (85.3380, 27.7181),
                    (85.3380, 27.7280),
                    (85.3251, 27.7280),
                    (85.3251, 27.7181),
                ]
            },
            {
                'number': 5,
                'name': 'Tangal / Handigaun',
                'coords': [
                    (85.3301, 27.7080),
                    (85.3450, 27.7080),
                    (85.3450, 27.7180),
                    (85.3301, 27.7180),
                    (85.3301, 27.7080),
                ]
            },
            {
                'number': 6,
                'name': 'Boudha / Chabahil',
                'coords': [
                    (85.3451, 27.7150),
                    (85.3650, 27.7150),
                    (85.3650, 27.7300),
                    (85.3451, 27.7300),
                    (85.3451, 27.7150),
                ]
            },
        ]

        created_wards = {}
        for w in wards_data:
            poly = Polygon(w['coords'])
            ward_obj, _ = Ward.objects.update_or_create(
                number=w['number'],
                defaults={
                    'name': w['name'],
                    'municipality_name': 'Kathmandu Metropolitan City',
                    'boundary': poly
                }
            )
            created_wards[w['number']] = ward_obj
            self.stdout.write(f"  - Ward {ward_obj.number}: {ward_obj.name}")

        self.stdout.write("Seeding Municipal Departments...")
        departments_data = [
            {
                'name': 'Department of Infrastructure & Roads',
                'code': 'DEPT_ROADS',
                'head_name': 'Er. Rajesh Koirala',
                'head_phone': '+9779841111111',
                'username': 'dept_roads',
            },
            {
                'name': 'Department of Water Supply & Sewerage',
                'code': 'DEPT_WATER',
                'head_name': 'Sunita Shakya',
                'head_phone': '+9779842222222',
                'username': 'dept_water',
            },
            {
                'name': 'Department of Energy & Electrical',
                'code': 'DEPT_ELECTRICITY',
                'head_name': 'Bikram Thapa',
                'head_phone': '+9779843333333',
                'username': 'dept_electricity',
            },
            {
                'name': 'Department of Waste Management & Sanitation',
                'code': 'DEPT_SANITATION',
                'head_name': 'Pooja Adhikari',
                'head_phone': '+9779844444444',
                'username': 'dept_sanitation',
            },
            {
                'name': 'Department of Education',
                'code': 'DEPT_EDUCATION',
                'head_name': 'Prof. Narayan Joshi',
                'head_phone': '+9779845555555',
                'username': 'dept_education',
            },
            {
                'name': 'Department of Public Health',
                'code': 'DEPT_HEALTH',
                'head_name': 'Dr. Aruna Gautam',
                'head_phone': '+9779846666666',
                'username': 'dept_health',
            },
            {
                'name': 'Department of Electrical & Street Lighting',
                'code': 'DEPT_LIGHTING',
                'head_name': 'Khem Raj Sharma',
                'head_phone': '+9779847777777',
                'username': 'dept_lighting',
            },
        ]

        created_departments = {}
        for d in departments_data:
            dept_obj, _ = Department.objects.update_or_create(
                code=d['code'],
                defaults={
                    'name': d['name'],
                    'head_name': d['head_name'],
                    'head_phone': d['head_phone'],
                    'is_active': True,
                    'is_phone_confirmed': True,
                }
            )
            created_departments[d['code']] = dept_obj
            self.stdout.write(f"  - Dept: {dept_obj.name} ({dept_obj.code})")

            # Create or update Dept Head user
            user, created = User.objects.update_or_create(
                username=d['username'],
                defaults={
                    'first_name': d['head_name'].split()[0],
                    'last_name': " ".join(d['head_name'].split()[1:]),
                    'phone': d['head_phone'],
                    'role': User.Role.DEPT_HEAD,
                    'department': dept_obj,
                    'is_staff': True,
                }
            )
            user.set_password('StaffPass123!')
            user.save()

        self.stdout.write("Seeding 8 Standard Grievance Categories...")
        categories_data = [
            {
                'name': 'Road & Pothole',
                'code': 'ROAD_POTHOLE',
                'description': 'Potholes, damaged pavement, road cave-ins, and unfinished asphalt works.',
                'dept_code': 'DEPT_ROADS',
                'priority': Category.Priority.HIGH,
                'sla_hours': 48,
                'reply_sla_hours': 24,
            },
            {
                'name': 'Water Supply',
                'code': 'WATER_SUPPLY',
                'description': 'Pipeline leakages, lack of water supply, contamination, and billing meter issues.',
                'dept_code': 'DEPT_WATER',
                'priority': Category.Priority.HIGH,
                'sla_hours': 24,
                'reply_sla_hours': 12,
            },
            {
                'name': 'Electricity Damage',
                'code': 'ELECTRICITY_DAMAGE',
                'description': 'Fallen electrical wires, transformer spark, electric shock hazards, and high voltage risks.',
                'dept_code': 'DEPT_ELECTRICITY',
                'priority': Category.Priority.CRITICAL,
                'sla_hours': 12,
                'reply_sla_hours': 6,
            },
            {
                'name': 'Sanitation & Waste',
                'code': 'SANITATION_WASTE',
                'description': 'Uncollected garbage piles, overflowing public dumpsters, sewage drainage overflow.',
                'dept_code': 'DEPT_SANITATION',
                'priority': Category.Priority.MEDIUM,
                'sla_hours': 36,
                'reply_sla_hours': 24,
            },
            {
                'name': 'Education',
                'code': 'EDUCATION',
                'description': 'Public school infrastructure complaints, teacher absenteeism, mid-day meal issues.',
                'dept_code': 'DEPT_EDUCATION',
                'priority': Category.Priority.LOW,
                'sla_hours': 72,
                'reply_sla_hours': 48,
            },
            {
                'name': 'Health',
                'code': 'HEALTH',
                'description': 'Ward health post service gaps, lack of essential medicines, public health hygiene risks.',
                'dept_code': 'DEPT_HEALTH',
                'priority': Category.Priority.HIGH,
                'sla_hours': 24,
                'reply_sla_hours': 12,
            },
            {
                'name': 'Street Light',
                'code': 'STREET_LIGHT',
                'description': 'Non-functioning street lamps, dark intersections, broken solar lights.',
                'dept_code': 'DEPT_LIGHTING',
                'priority': Category.Priority.MEDIUM,
                'sla_hours': 48,
                'reply_sla_hours': 24,
            },
            {
                'name': 'Others',
                'code': 'OTHERS',
                'description': 'Miscellaneous citizen grievances not covered by primary municipal departments.',
                'dept_code': None,  # Rule: Routes to Super Admin review queue!
                'priority': Category.Priority.MEDIUM,
                'sla_hours': 72,
                'reply_sla_hours': 48,
            },
        ]

        for cat in categories_data:
            dept = created_departments.get(cat['dept_code']) if cat['dept_code'] else None
            cat_obj, _ = Category.objects.update_or_create(
                code=cat['code'],
                defaults={
                    'name': cat['name'],
                    'description': cat['description'],
                    'default_department': dept,
                    'default_priority': cat['priority'],
                    'default_sla_hours': cat['sla_hours'],
                    'default_reply_sla_hours': cat['reply_sla_hours'],
                    'is_active': True
                }
            )
            self.stdout.write(f"  - Category: {cat_obj.name} -> {cat_obj.default_department or 'Super Admin Queue'}")

        self.stdout.write("Seeding Super Admin and Sample Citizen...")
        # Super Admin
        admin_password = os.environ.get('ADMIN_PASSWORD')
        if not admin_password:
            import secrets
            admin_password = secrets.token_urlsafe(24)
            self.stdout.write(f"  - Auto-generated Super Admin password: {admin_password}")

        admin, created = User.objects.update_or_create(
            username='admin',
            defaults={
                'first_name': 'Municipal',
                'last_name': 'SuperAdmin',
                'email': 'admin@kathmandu.gov.np',
                'phone': '+9779800000000',
                'role': User.Role.SUPER_ADMIN,
                'is_staff': True,
                'is_superuser': True,
                'is_phone_verified': True,
            }
        )
        admin.set_password(admin_password)
        admin.save()
        self.stdout.write(f"  - Super Admin: admin (password configured via ADMIN_PASSWORD)")


        # Sample Citizen
        citizen_user, _ = User.objects.update_or_create(
            username='citizen_9812345678',
            defaults={
                'first_name': 'Ram',
                'last_name': 'Shrestha',
                'phone': '+9779812345678',
                'role': User.Role.CITIZEN,
                'is_phone_verified': True,
            }
        )
        citizen_user.set_password('CitizenPass123!')
        citizen_user.save()

        Citizen.objects.update_or_create(
            phone='+9779812345678',
            defaults={
                'user': citizen_user,
                'full_name': 'Ram Bahadur Shrestha',
            }
        )
        self.stdout.write("  - Citizen: +9779812345678 (Ram Bahadur Shrestha)")

        self.stdout.write(self.style.SUCCESS("All seed data successfully loaded!"))
