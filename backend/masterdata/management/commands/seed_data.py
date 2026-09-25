import os
import json
import secrets
from pathlib import Path
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import GEOSGeometry
from authentication.models import User, Citizen
from masterdata.models import Ward, Department, Category


DEPARTMENTS_DATA = [
    {
        'id': 1,
        'code': 'DEPT_URBAN_INFRA',
        'name': 'Urban Development & Infrastructure',
        'name_ne': 'शहरी विकास तथा पूर्वाधार महाशाखा',
        'head_name': 'सुनिल महर्जन',
        'designation': 'बरिष्ठ इन्जिनियर (Senior Engineer)',
        'username': 'dept-urban-infra',
        'phone': '9705689558',
    },
    {
        'id': 2,
        'code': 'DEPT_SANITATION',
        'name': 'Environment & Sanitation',
        'name_ne': 'वातावरण तथा सरसफाई',
        'head_name': 'बिनोद पाठक',
        'designation': 'वातावरण अधिकृत (Environment Officer)',
        'username': 'dept-sanitation',
        'phone': '9705689558',
    },
    {
        'id': 3,
        'code': 'DEPT_HEALTH',
        'name': 'Public Health',
        'name_ne': 'जनस्वास्थ्य महाशाखा',
        'head_name': 'रेवतीराज कार्की',
        'designation': 'जनस्वास्थ्य निरीक्षक (Public Health Inspector)',
        'username': 'dept-health',
        'phone': '9705689558',
    },
    {
        'id': 4,
        'code': 'DEPT_EDUCATION',
        'name': 'Education, Youth & Sports',
        'name_ne': 'शिक्षा युवा तथा खेलकुद महाशाखा',
        'head_name': 'ललित विक्रम सिंह',
        'designation': 'शिक्षा अधिकृत (Education Officer)',
        'username': 'dept-education',
        'phone': '9705689558',
    },
    {
        'id': 5,
        'code': 'DEPT_ADMIN',
        'name': 'Administration',
        'name_ne': 'प्रशासन महाशाखा',
        'head_name': 'महेश प्रसाद पाठक',
        'designation': 'प्रशासन अधिकृत (Administration Officer)',
        'username': 'dept-admin',
        'phone': '9705689558',
    },
    {
        'id': 6,
        'code': 'DEPT_REVENUE',
        'name': 'Revenue Management',
        'name_ne': 'राजस्व व्यवस्थापन शाखा',
        'head_name': 'सन्जय ढुंगाना',
        'designation': 'राजस्व अधिकृत (Revenue Officer)',
        'username': 'dept-revenue',
        'phone': '9705689558',
    },
    {
        'id': 7,
        'code': 'DEPT_VITAL_REG',
        'name': 'Vital Registration',
        'name_ne': 'पंजीकरण शाखा',
        'head_name': 'दुर्गा कार्की',
        'designation': 'पंजीकरण अधिकृत (Vital Registration Officer)',
        'username': 'dept-vital-reg',
        'phone': '9705689558',
    },
    {
        'id': 8,
        'code': 'DEPT_SOCIAL_INCLUSION',
        'name': 'Social Inclusion (women, children, senior citizens, disability)',
        'name_ne': 'जनसंख्या तथा सामाजिक समावेशिकरण महाशाखा',
        'head_name': 'पुष्पा बम',
        'designation': 'महिला तथा बालबालिका अधिकृत (Social Inclusion Officer)',
        'username': 'dept-social-inclusion',
        'phone': '9705689558',
    },
    {
        'id': 9,
        'code': 'DEPT_POLICE',
        'name': 'Municipal Police (encroachment, street vending, noise)',
        'name_ne': 'नगर प्रहरी शाखा',
        'head_name': 'दिनेश देउजा',
        'designation': 'नगर प्रहरी प्रमुख (Municipal Police Chief)',
        'username': 'dept-police',
        'phone': '9705689558',
    },
    {
        'id': 10,
        'code': 'DEPT_DISASTER',
        'name': 'Disaster Management',
        'name_ne': 'विपद व्यवस्थापन शाखा',
        'head_name': 'भोलाराज ढुंगाना',
        'designation': 'विपद व्यवस्थापन अधिकृत (Disaster Management Officer)',
        'username': 'dept-disaster',
        'phone': '9705689558',
    },
    {
        'id': 11,
        'code': 'DEPT_AGRICULTURE',
        'name': 'Agriculture',
        'name_ne': 'कृषि विकास शाखा',
        'head_name': 'मेनका तिवारी भट्टराई',
        'designation': 'कृषि अधिकृत (Agriculture Officer)',
        'username': 'dept-agriculture',
        'phone': '9705689558',
    },
    {
        'id': 12,
        'code': 'DEPT_LIVESTOCK',
        'name': 'Livestock & Animals (stray animals)',
        'name_ne': 'पशु विकास शाखा',
        'head_name': 'ओम कुमारी गुरुङ',
        'designation': 'पशु विकास अधिकृत (Livestock Officer)',
        'username': 'dept-livestock',
        'phone': '9705689558',
    },
    {
        'id': 13,
        'code': 'DEPT_PUBLIC_LAND',
        'name': 'Public Land Protection',
        'name_ne': 'सार्वजनिक जग्गा संरक्षण शाखा',
        'head_name': 'सावित्रा गौतम',
        'designation': 'जग्गा संरक्षण अधिकृत (Land Protection Officer)',
        'username': 'dept-public-land',
        'phone': '9705689558',
    },
    {
        'id': 14,
        'code': 'DEPT_TOURISM',
        'name': 'Industry & Tourism',
        'name_ne': 'उद्योग पर्यटन शाखा',
        'head_name': 'सत्यराज जोशी',
        'designation': 'उद्योग तथा पर्यटन अधिकृत (Industry & Tourism Officer)',
        'username': 'dept-tourism',
        'phone': '9705689558',
    },
    {
        'id': 15,
        'code': 'DEPT_ECONOMIC_DEV',
        'name': 'Economic Development',
        'name_ne': 'आर्थिक विकास महाशाखा',
        'head_name': 'केदार कुमार खड्का',
        'designation': 'आर्थिक विकास अधिकृत (Economic Development Officer)',
        'username': 'dept-economic-dev',
        'phone': '9705689558',
    },
    {
        'id': 16,
        'code': 'DEPT_PLANNING',
        'name': 'Planning, Monitoring & Evaluation',
        'name_ne': 'योजना अनुगमन तथा मुल्याङ्कन महाशाखा',
        'head_name': 'युवराज विष्ट',
        'designation': 'योजना तथा अनुगमन अधिकृत (Planning & Monitoring Officer)',
        'username': 'dept-planning',
        'phone': '9705689558',
    },
    {
        'id': 17,
        'code': 'DEPT_JUDICIAL',
        'name': 'Judicial Committee (disputes)',
        'name_ne': 'उजुरी/अभिलेख शाखा – न्यायिक समिति',
        'head_name': 'मणि राम राई',
        'designation': 'न्यायिक समिति सचिव (Judicial Committee Secretary)',
        'username': 'dept-judicial',
        'phone': '9705689558',
    },
    {
        'id': 18,
        'code': 'DEPT_IT',
        'name': 'IT (website, online services)',
        'name_ne': 'सूचना तथा प्रविधि शाखा',
        'head_name': 'शान्त पौडेल',
        'designation': 'सूचना प्रविधि अधिकृत (IT Officer)',
        'username': 'dept-it',
        'phone': '9705689558',
    },
    {
        'id': 19,
        'code': 'DEPT_EMPLOYMENT',
        'name': 'Employment Service Centre',
        'name_ne': 'रोजगार सेवा केन्द्र',
        'head_name': 'राजिव गौतम',
        'designation': 'रोजगार संयोजक (Employment Coordinator)',
        'username': 'dept-employment',
        'phone': '9705689558',
    },
    {
        'id': 20,
        'code': 'DEPT_COOPERATIVES',
        'name': 'Cooperatives',
        'name_ne': 'सहकारी शाखा',
        'head_name': 'भारती मिश्र',
        'designation': 'सहकारी अधिकृत (Cooperatives Officer)',
        'username': 'dept-cooperatives',
        'phone': '9705689558',
    },
]

CATEGORIES_DATA = [
    {
        'code': 'ROAD_POTHOLE',
        'name': 'Roads, Potholes & Pavement',
        'name_ne': 'सडक, खाल्डाखुल्डी तथा फुटपाथ',
        'description': 'Damaged roads, potholes, pavement cracks, and asphalt deterioration.',
        'dept_code': 'DEPT_URBAN_INFRA',
        'priority': Category.Priority.HIGH,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'DRAINAGE_SEWERAGE',
        'name': 'Drainage & Sewerage',
        'name_ne': 'ढल तथा निकास व्यवस्थापन',
        'description': 'Blocked drainage, stormwater overflows, sewage backflow, and culvert issues.',
        'dept_code': 'DEPT_URBAN_INFRA',
        'priority': Category.Priority.HIGH,
        'sla_hours': 36,
        'reply_sla_hours': 18,
    },
    {
        'code': 'STREET_LIGHTING',
        'name': 'Street Lights & Electrical Infrastructure',
        'name_ne': 'सडक बत्ती तथा विद्युत पूर्वाधार',
        'description': 'Broken street lights, dark public corridors, and damaged municipal light poles.',
        'dept_code': 'DEPT_URBAN_INFRA',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'BUILDING_PERMITS',
        'name': 'Building Permits & Physical Construction',
        'name_ne': 'भवन निर्माण अनुमति तथा मापदण्ड',
        'description': 'Unauthorized building construction, setback violations, and structural safety.',
        'dept_code': 'DEPT_URBAN_INFRA',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 72,
        'reply_sla_hours': 48,
    },
    {
        'code': 'WASTE_GARBAGE',
        'name': 'Waste & Garbage Management',
        'name_ne': 'फोहोरमैला संकलन तथा सरसफाई',
        'description': 'Uncollected municipal garbage, open dumping, and public bin overflow.',
        'dept_code': 'DEPT_SANITATION',
        'priority': Category.Priority.HIGH,
        'sla_hours': 24,
        'reply_sla_hours': 12,
    },
    {
        'code': 'PUBLIC_HEALTH',
        'name': 'Public Health & Health Posts',
        'name_ne': 'जनस्वास्थ्य सेवा तथा स्वास्थ्य चौकी',
        'description': 'Ward clinic services, lack of basic medicines, and epidemic/dengue prevention.',
        'dept_code': 'DEPT_HEALTH',
        'priority': Category.Priority.HIGH,
        'sla_hours': 24,
        'reply_sla_hours': 12,
    },
    {
        'code': 'COMMUNITY_SCHOOLS',
        'name': 'Community Schools & Education',
        'name_ne': 'शिक्षा तथा सामुदायिक विद्यालय',
        'description': 'Public school infrastructure, teacher absenteeism, and educational resources.',
        'dept_code': 'DEPT_EDUCATION',
        'priority': Category.Priority.LOW,
        'sla_hours': 72,
        'reply_sla_hours': 48,
    },
    {
        'code': 'YOUTH_SPORTS',
        'name': 'Youth & Sports Facilities',
        'name_ne': 'युवा तथा खेलकुद पूर्वाधार',
        'description': 'Maintenance of community playgrounds, sports training, and youth programs.',
        'dept_code': 'DEPT_EDUCATION',
        'priority': Category.Priority.LOW,
        'sla_hours': 96,
        'reply_sla_hours': 48,
    },
    {
        'code': 'MUNICIPAL_ADMIN',
        'name': 'Municipal Administrative Services',
        'name_ne': 'प्रशासनिक सेवा तथा नागरिक सहायता',
        'description': 'Delays in administrative paperwork, recommendation letters, and citizen helpdesk.',
        'dept_code': 'DEPT_ADMIN',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'TAX_REVENUE',
        'name': 'Municipal Tax & Revenue',
        'name_ne': 'सम्पत्ति कर, व्यवसाय कर तथा राजस्व',
        'description': 'Disputes or inquiries regarding local property tax, business tax, and fee receipts.',
        'dept_code': 'DEPT_REVENUE',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'VITAL_REGISTRATION',
        'name': 'Vital Registration (Birth, Death, Marriage)',
        'name_ne': 'पंजीकरण (जन्म, मृत्यु, विवाह दर्ता)',
        'description': 'Delays or discrepancies in birth, death, marriage, and migration certificate processing.',
        'dept_code': 'DEPT_VITAL_REG',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'SOCIAL_INCLUSION',
        'name': 'Social Inclusion & Disability Services',
        'name_ne': 'सामाजिक सुरक्षा, अपाङ्गता तथा समावेशिकरण',
        'description': 'Senior citizen allowances, disability identity cards, and gender inclusion services.',
        'dept_code': 'DEPT_SOCIAL_INCLUSION',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 72,
        'reply_sla_hours': 36,
    },
    {
        'code': 'MUNICIPAL_POLICE',
        'name': 'Municipal Police (Encroachment & Noise)',
        'name_ne': 'नगर प्रहरी (फुटपाथ अतिक्रमण तथा ध्वनि)',
        'description': 'Illegal sidewalk vending, public footpath obstruction, and excessive noise disturbances.',
        'dept_code': 'DEPT_POLICE',
        'priority': Category.Priority.HIGH,
        'sla_hours': 24,
        'reply_sla_hours': 12,
    },
    {
        'code': 'DISASTER_MANAGEMENT',
        'name': 'Disaster Management & Relief',
        'name_ne': 'विपद व्यवस्थापन तथा राहत कार्य',
        'description': 'Flooding, erosion, monsoon landslide hazards, fire response, and immediate relief.',
        'dept_code': 'DEPT_DISASTER',
        'priority': Category.Priority.CRITICAL,
        'sla_hours': 12,
        'reply_sla_hours': 6,
    },
    {
        'code': 'AGRICULTURE_SUPPORT',
        'name': 'Agriculture & Farming Support',
        'name_ne': 'कृषि विकास तथा मलखाद अनुदान',
        'description': 'Subsidized fertilizer availability, seeds distribution, and plant disease inspection.',
        'dept_code': 'DEPT_AGRICULTURE',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 72,
        'reply_sla_hours': 36,
    },
    {
        'code': 'STRAY_ANIMALS',
        'name': 'Livestock & Stray Animals',
        'name_ne': 'छाडा पशुचौपाया तथा कुकुर नियन्त्रण',
        'description': 'Aggressive stray dog packs, rabies vaccination requests, and stray cattle hazards.',
        'dept_code': 'DEPT_LIVESTOCK',
        'priority': Category.Priority.HIGH,
        'sla_hours': 24,
        'reply_sla_hours': 12,
    },
    {
        'code': 'PUBLIC_LAND',
        'name': 'Public Land Protection',
        'name_ne': 'सार्वजनिक जग्गा संरक्षण तथा सिमाना',
        'description': 'Illegal encroachment on municipal public land, government ponds, and open spaces.',
        'dept_code': 'DEPT_PUBLIC_LAND',
        'priority': Category.Priority.HIGH,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'INDUSTRY_TOURISM',
        'name': 'Industry & Tourism',
        'name_ne': 'स्थानीय उद्योग, व्यापार तथा पर्यटन',
        'description': 'Local cottage industry registration, business disputes, and tourism site cleanliness.',
        'dept_code': 'DEPT_TOURISM',
        'priority': Category.Priority.LOW,
        'sla_hours': 96,
        'reply_sla_hours': 48,
    },
    {
        'code': 'ECONOMIC_DEV',
        'name': 'Economic Development & Subsidies',
        'name_ne': 'आर्थिक विकास तथा उद्यमशीलता',
        'description': 'Inquiries regarding micro-enterprise loans, municipal subsidies, and skill training.',
        'dept_code': 'DEPT_ECONOMIC_DEV',
        'priority': Category.Priority.LOW,
        'sla_hours': 96,
        'reply_sla_hours': 48,
    },
    {
        'code': 'PLANNING_MONITORING',
        'name': 'Project Planning & Quality Monitoring',
        'name_ne': 'योजना तर्जुमा तथा गुणस्तर अनुगमन',
        'description': 'Substandard municipal construction materials, contractor delays, and public audits.',
        'dept_code': 'DEPT_PLANNING',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 72,
        'reply_sla_hours': 36,
    },
    {
        'code': 'JUDICIAL_COMMITTEE',
        'name': 'Judicial Committee & Dispute Resolution',
        'name_ne': 'न्यायिक समिति (स्थानीय विवाद निरुपण)',
        'description': 'Property boundary disputes, household disputes, and petitions to Municipal Judicial Committee.',
        'dept_code': 'DEPT_JUDICIAL',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 72,
        'reply_sla_hours': 36,
    },
    {
        'code': 'IT_SERVICES',
        'name': 'IT & Online Municipal Services',
        'name_ne': 'सूचना प्रविधि तथा अनलाइन सेवा',
        'description': 'Technical issues with municipal website, digital tax payment portal, or online forms.',
        'dept_code': 'DEPT_IT',
        'priority': Category.Priority.HIGH,
        'sla_hours': 24,
        'reply_sla_hours': 12,
    },
    {
        'code': 'EMPLOYMENT_CENTRE',
        'name': 'Employment Service Centre',
        'name_ne': 'रोजगार सेवा केन्द्र तथा श्रम सहायता',
        'description': 'Prime Minister Employment Program enrollment, job seeker registration, and labor concerns.',
        'dept_code': 'DEPT_EMPLOYMENT',
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 72,
        'reply_sla_hours': 36,
    },
    {
        'code': 'COOPERATIVES',
        'name': 'Cooperatives Regulation & Oversight',
        'name_ne': 'सहकारी संस्था नियमन तथा बचत सुरक्षा',
        'description': 'Complaints regarding cooperative governance, deposit return issues, and financial audits.',
        'dept_code': 'DEPT_COOPERATIVES',
        'priority': Category.Priority.HIGH,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
    {
        'code': 'OTHERS_UNASSIGNED',
        'name': 'Other / Not sure',
        'name_ne': 'अन्य / अनिश्चित',
        'description': 'General or complex grievances not directly matching a specific municipal department.',
        'dept_code': None, # Explicitly routes to Super Admin "Needs assignment" queue
        'priority': Category.Priority.MEDIUM,
        'sla_hours': 48,
        'reply_sla_hours': 24,
    },
]


class Command(BaseCommand):
    help = "Seeds Budhanilkantha Municipality Wards, 20 Municipal Departments with shared phone 9705689558, Categories, and secure Credentials."

    def handle(self, *args, **options):
        self.stdout.write("Seeding Budhanilkantha Municipality Wards...")
        
        geojson_path = Path(__file__).resolve().parent.parent.parent / 'data' / 'budhanilkantha_wards.geojson'
        if geojson_path.exists():
            with open(geojson_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            for feat in data.get('features', []):
                w_no = feat['properties']['ward_no']
                w_name = feat['properties'].get('name', f"Ward {w_no}")
                geom = GEOSGeometry(json.dumps(feat['geometry']))
                if geom.geom_type == 'MultiPolygon' and len(geom) == 1:
                    geom = geom[0]
                Ward.objects.update_or_create(
                    number=w_no,
                    defaults={
                        'name': w_name,
                        'municipality_name': 'Budhanilkantha Municipality',
                        'boundary': geom
                    }
                )
        self.stdout.write(f"  - Verified {Ward.objects.count()} Wards in database.")

        self.stdout.write("Seeding 20 Municipal Departments (sharing phone 9705689558)...")
        created_departments = {}
        dept_credentials = []

        for d in DEPARTMENTS_DATA:
            dept_obj, _ = Department.objects.update_or_create(
                code=d['code'],
                defaults={
                    'name': d['name'],
                    'name_ne': d['name_ne'],
                    'head_name': d['head_name'],
                    'designation': d['designation'],
                    'head_phone': d['phone'],
                    'is_phone_confirmed': True,
                    'is_active': True,
                }
            )
            created_departments[d['code']] = dept_obj

            # Generate strong random temporary password for department head
            temp_pass = f"Cgms@{secrets.token_urlsafe(12)}#"
            user, created = User.objects.update_or_create(
                username=d['username'],
                defaults={
                    'first_name': d['head_name'].split()[0],
                    'last_name': " ".join(d['head_name'].split()[1:]),
                    'phone': d['phone'],
                    'role': User.Role.DEPT_HEAD,
                    'department': dept_obj,
                    'is_staff': True,
                    'must_change_password': True,
                    'is_phone_verified': True,
                }
            )
            user.set_password(temp_pass)
            user.save()

            dept_credentials.append({
                'id': d['id'],
                'department_en': d['name'],
                'department_ne': d['name_ne'],
                'contact': d['head_name'],
                'designation': d['designation'],
                'username': d['username'],
                'phone': d['phone'],
                'temp_password': temp_pass
            })
            self.stdout.write(f"  - [{d['id']}] {d['name_ne']} / {d['name']} -> {d['username']}")

        self.stdout.write("Seeding 25 Grievance Categories (mapped to 20 Departments + 'Other / Not sure')...")
        for cat in CATEGORIES_DATA:
            dept = created_departments.get(cat['dept_code']) if cat['dept_code'] else None
            cat_obj, _ = Category.objects.update_or_create(
                code=cat['code'],
                defaults={
                    'name': cat['name'],
                    'name_ne': cat['name_ne'],
                    'description': cat['description'],
                    'default_department': dept,
                    'default_priority': cat['priority'],
                    'default_sla_hours': cat['sla_hours'],
                    'default_reply_sla_hours': cat['reply_sla_hours'],
                    'is_active': True
                }
            )
            self.stdout.write(f"  - Category: {cat_obj.name} -> {cat_obj.default_department or 'Super Admin Queue'}")

        self.stdout.write("Configuring Super Admin Account...")
        admin_temp_pass = f"Admin@{secrets.token_urlsafe(14)}!"
        admin, _ = User.objects.update_or_create(
            username='admin',
            defaults={
                'first_name': 'Municipal',
                'last_name': 'SuperAdmin',
                'email': 'superadmin@budhanilkantha.gov.np',
                'phone': '9705689558',
                'role': User.Role.SUPER_ADMIN,
                'is_staff': True,
                'is_superuser': True,
                'is_phone_verified': True,
                'must_change_password': True,
            }
        )
        admin.set_password(admin_temp_pass)
        admin.save()

        # Write credentials strictly to gitignored backend/initial_credentials.txt
        creds_file = Path(__file__).resolve().parent.parent.parent.parent / 'initial_credentials.txt'
        creds_lines = [
            "================================================================================",
            "BUDHANILKANTHA MUNICIPALITY CGMS - INITIAL STAFF & ADMIN CREDENTIALS",
            "CONFIDENTIAL: Never commit this file to version control. Passwords must be changed",
            "upon first login.",
            "================================================================================",
            "",
            "SUPER ADMIN ACCOUNT:",
            f"  Username: admin",
            f"  Temporary Password: {admin_temp_pass}",
            f"  Role: Super Admin",
            f"  Must Change Password: True",
            "",
            "--------------------------------------------------------------------------------",
            "DEPARTMENT HEAD ACCOUNTS (20 Departments, Initial Shared Phone: 9705689558):",
            "--------------------------------------------------------------------------------",
        ]
        for c in dept_credentials:
            creds_lines.extend([
                f"[{c['id']}] {c['department_en']} / {c['department_ne']}",
                f"    Contact: {c['contact']} ({c['designation']})",
                f"    Username: {c['username']}",
                f"    Phone: {c['phone']}",
                f"    Temporary Password: {c['temp_password']}",
                f"    Must Change Password: True",
                "",
            ])
        creds_lines.append("================================================================================")

        with open(creds_file, 'w', encoding='utf-8') as f:
            f.write("\n".join(creds_lines) + "\n")
        os.chmod(creds_file, 0o600)

        self.stdout.write(self.style.SUCCESS(f"Staff credentials securely recorded in gitignored {creds_file.name}"))
        self.stdout.write(self.style.SUCCESS("Seed process completed idempotently with ZERO SMS dispatches."))
