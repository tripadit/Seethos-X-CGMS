import os
import json
import secrets
from pathlib import Path
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import GEOSGeometry
from django.utils import timezone
from authentication.models import User, Citizen
from masterdata.models import Ward, Department, Category, DepartmentContactHistory
from grievances.models import Complaint


DEPARTMENTS_DATA = [
    {
        'id': 1,
        'code': 'DEPT_URBAN_INFRA',
        'name': 'Urban Development & Infrastructure',
        'name_ne': 'शहरी विकास तथा पूर्वाधार महाशाखा',
        'head_name': 'सुनिल महर्जन',
        'head_name_en': 'Sunil Maharjan',
        'designation': 'बरिष्ठ इन्जिनियर',
        'designation_en': 'Senior Engineer',
        'username': 'dept-urban-infra',
        'phone': '9851237818',
        'email': 'infrabudhanilkanthamun@gmail.com',
    },
    {
        'id': 2,
        'code': 'DEPT_SANITATION',
        'name': 'Environment & Sanitation',
        'name_ne': 'वातावरण तथा सरसफाई',
        'head_name': 'बिनोद पाठक',
        'head_name_en': 'Binod Pathak',
        'designation': 'सहायकस्तर पाँचौ',
        'designation_en': 'Assistant 5th Level',
        'username': 'dept-sanitation',
        'phone': '9849525165',
        'email': 'bunapa.env@gmail.com',
    },
    {
        'id': 3,
        'code': 'DEPT_HEALTH',
        'name': 'Public Health',
        'name_ne': 'जनस्वास्थ्य महाशाखा',
        'head_name': 'रेवतीराज कार्की',
        'head_name_en': 'Rewatiraj Karki',
        'designation': 'अधिकृतस्तर आठौँ',
        'designation_en': 'Officer 8th Level',
        'username': 'dept-health',
        'phone': '9851155475',
        'email': 'publichealth.budhanilkantha@gmail.com',
    },
    {
        'id': 4,
        'code': 'DEPT_EDUCATION',
        'name': 'Education, Youth & Sports',
        'name_ne': 'शिक्षा युवा तथा खेलकुद महाशाखा',
        'head_name': 'ललित विक्रम सिंह',
        'head_name_en': 'Lalit Bikram Singh',
        'designation': 'अधिकृतस्तर नवौं',
        'designation_en': 'Officer 9th Level',
        'username': 'dept-education',
        'phone': '9849876691',
        'email': 'edubudhanilkantha2076@gmail.com',
    },
    {
        'id': 5,
        'code': 'DEPT_ADMIN',
        'name': 'Administration',
        'name_ne': 'प्रशासन महाशाखा',
        'head_name': 'महेश प्रसाद पाठक',
        'head_name_en': 'Mahesh Prasad Pathak',
        'designation': 'प्रशासकीय अधिकृत',
        'designation_en': 'Administrative Officer',
        'username': 'dept-admin',
        'phone': '9851077826',
        'email': 'budhanilkanthamun@gmail.com',
    },
    {
        'id': 6,
        'code': 'DEPT_REVENUE',
        'name': 'Revenue Management',
        'name_ne': 'राजस्व व्यवस्थापन शाखा',
        'head_name': 'सन्जय ढुंगाना',
        'head_name_en': 'Sanjay Dhungana',
        'designation': 'अधिकृतस्तर आठौँ',
        'designation_en': 'Officer 8th Level',
        'username': 'dept-revenue',
        'phone': '9843072969',
        'email': 'rajaswabudhanilkanthamun@gmail.com',
    },
    {
        'id': 7,
        'code': 'DEPT_VITAL_REG',
        'name': 'Vital Registration',
        'name_ne': 'पंजीकरण शाखा',
        'head_name': 'दुर्गा कार्की',
        'head_name_en': 'Durga Karki',
        'designation': 'अधिकृतस्तर सातौँ',
        'designation_en': 'Officer 7th Level',
        'username': 'dept-vital-reg',
        'phone': '9843420499',
        'email': 'budhanilkanthap@gmail.com',
    },
    {
        'id': 8,
        'code': 'DEPT_SOCIAL_INCLUSION',
        'name': 'Social Inclusion (women, children, senior citizens, disability)',
        'name_ne': 'जनसंख्या तथा सामाजिक समावेशिकरण महाशाखा',
        'head_name': 'पुष्पा बम',
        'head_name_en': 'Pushpa Bam',
        'designation': 'अधिकृतस्तर आठौँ',
        'designation_en': 'Officer 8th Level',
        'username': 'dept-social-inclusion',
        'phone': '9849288272',
        'email': 'wncbudhanilkanthamun@gmail.com',
    },
    {
        'id': 9,
        'code': 'DEPT_POLICE',
        'name': 'Municipal Police (encroachment, street vending, noise)',
        'name_ne': 'नगर प्रहरी शाखा',
        'head_name': 'दिनेश देउजा',
        'head_name_en': 'Dinesh Deuja',
        'designation': 'नगर प्रहरी निरीक्षक',
        'designation_en': 'Municipal Police Inspector',
        'username': 'dept-police',
        'phone': '9849417511',
        'email': 'bunapacitypolice123@gmail.com',
    },
    {
        'id': 10,
        'code': 'DEPT_DISASTER',
        'name': 'Disaster Management',
        'name_ne': 'विपद व्यवस्थापन शाखा',
        'head_name': 'भोलाराज ढुंगाना',
        'head_name_en': 'Bholaraj Dhungana',
        'designation': 'अधिकृतस्तर सातौँ',
        'designation_en': 'Officer 7th Level',
        'username': 'dept-disaster',
        'phone': '9843138273',
        'email': None,
    },
    {
        'id': 11,
        'code': 'DEPT_AGRICULTURE',
        'name': 'Agriculture',
        'name_ne': 'कृषि विकास शाखा',
        'head_name': 'मेनका तिवारी भट्टराई',
        'head_name_en': 'Menuka Tiwari Bhattarai',
        'designation': 'A.S.I',
        'designation_en': 'A.S.I.',
        'username': 'dept-agriculture',
        'phone': '9846098790',
        'email': 'agribudhanilkanthamun@gmail.com',
    },
    {
        'id': 12,
        'code': 'DEPT_LIVESTOCK',
        'name': 'Livestock & Animals (stray animals)',
        'name_ne': 'पशु विकास शाखा',
        'head_name': 'ओम कुमारी गुरुङ',
        'head_name_en': 'Om Kumari Gurung',
        'designation': 'अधिकृत छैटौँ',
        'designation_en': 'Officer 6th Level',
        'username': 'dept-livestock',
        'phone': '9841263520',
        'email': 'pashusakha.bunapa@gmail.com',
    },
    {
        'id': 13,
        'code': 'DEPT_PUBLIC_LAND',
        'name': 'Public Land Protection',
        'name_ne': 'सार्वजनिक जग्गा संरक्षण शाखा',
        'head_name': 'सावित्रा गौतम',
        'head_name_en': 'Sabitra Gautam',
        'designation': 'अधिकृत छैटौँ',
        'designation_en': 'Officer 6th Level',
        'username': 'dept-public-land',
        'phone': '9865070370',
        'email': None,
    },
    {
        'id': 14,
        'code': 'DEPT_TOURISM',
        'name': 'Industry & Tourism',
        'name_ne': 'उद्योग पर्यटन शाखा',
        'head_name': 'सत्यराज जोशी',
        'head_name_en': 'Satyaraj Joshi',
        'designation': 'अधिकृत छैटौँ',
        'designation_en': 'Officer 6th Level',
        'username': 'dept-tourism',
        'phone': '9857062804',
        'email': 'udhyogbudhanilkantha@gmail.com',
    },
    {
        'id': 15,
        'code': 'DEPT_ECONOMIC_DEV',
        'name': 'Economic Development',
        'name_ne': 'आर्थिक विकास महाशाखा',
        'head_name': 'केदार कुमार खड्का',
        'head_name_en': 'Kedar Kumar Khadka',
        'designation': 'बरिष्ठ अधिकृत',
        'designation_en': 'Senior Officer',
        'username': 'dept-economic-dev',
        'phone': '9851223230',
        'email': 'bunapa.aarthikbikas@gmail.com',
    },
    {
        'id': 16,
        'code': 'DEPT_PLANNING',
        'name': 'Planning, Monitoring & Evaluation',
        'name_ne': 'योजना अनुगमन तथा मुल्याङ्कन महाशाखा',
        'head_name': 'युवराज विष्ट',
        'head_name_en': 'Yubaraj Bisht',
        'designation': 'सहायक पाँचौं',
        'designation_en': 'Assistant 5th Level',
        'username': 'dept-planning',
        'phone': '9843262566',
        'email': 'yojanabudhanilkanthamun@gmail.com',
    },
    {
        'id': 17,
        'code': 'DEPT_JUDICIAL',
        'name': 'Judicial Committee (disputes)',
        'name_ne': 'उजुरी/अभिलेख शाखा – न्यायिक समिति',
        'head_name': 'मणि राम राई',
        'head_name_en': 'Mani Ram Rai',
        'designation': 'अधिकृत छैटौँ',
        'designation_en': 'Officer 6th Level',
        'username': 'dept-judicial',
        'phone': '9849306742',
        'email': 'bnkjudicial@gmail.com',
    },
    {
        'id': 18,
        'code': 'DEPT_IT',
        'name': 'IT (website, online services)',
        'name_ne': 'सूचना तथा प्रविधि शाखा',
        'head_name': 'शान्त पौडेल',
        'head_name_en': 'Shanta Paudel',
        'designation': 'सुचना प्रबिधि अधिकृत',
        'designation_en': 'Information Technology Officer',
        'username': 'dept-it',
        'phone': '9861082362',
        'email': 'ito.budhanilkanthamun@gmail.com',
    },
    {
        'id': 19,
        'code': 'DEPT_EMPLOYMENT',
        'name': 'Employment Service Centre',
        'name_ne': 'रोजगार सेवा केन्द्र',
        'head_name': 'राजिव गाैतम',
        'head_name_en': 'Rajiv Gautam',
        'designation': 'रोजगार संयोजक',
        'designation_en': 'Employment Coordinator',
        'username': 'dept-employment',
        'phone': '9841863354',
        'email': 'rojgarbudhanilkanthamun@gmail.com',
    },
    {
        'id': 20,
        'code': 'DEPT_COOPERATIVES',
        'name': 'Cooperatives',
        'name_ne': 'सहकारी शाखा',
        'head_name': 'भारती मिश्र',
        'head_name_en': 'Bharati Mishra',
        'designation': 'सहायकस्तर पाँचौ',
        'designation_en': 'Assistant 5th Level',
        'username': 'dept-cooperatives',
        'phone': '9846002918',
        'email': None,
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

    def add_arguments(self, parser):
        parser.add_argument(
            '--deactivate-unlisted',
            action='store_true',
            help='Deactivate departments not in the official seed list and reassign their complaints/categories'
        )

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

        creds_file = Path(__file__).resolve().parent.parent.parent.parent / 'initial_credentials.txt'
        from masterdata.credential_utils import read_credentials_file
        existing_creds = read_credentials_file(creds_file)

        for d in DEPARTMENTS_DATA:
            existing_dept = Department.objects.filter(code=d['code']).first()
            old_name = existing_dept.head_name if existing_dept else ''
            old_phone = existing_dept.head_phone if existing_dept else ''
            old_desig = existing_dept.designation if existing_dept else ''
            old_email = existing_dept.email if existing_dept else None

            dept_obj, dept_created = Department.objects.update_or_create(
                code=d['code'],
                defaults={
                    'name': d['name'],
                    'name_ne': d['name_ne'],
                    'head_name': d['head_name'],
                    'head_name_en': d['head_name_en'],
                    'designation': d['designation'],
                    'designation_en': d['designation_en'],
                    'head_phone': d['phone'],
                    'email': d.get('email'),
                    'is_phone_confirmed': True,
                    'is_active': True,
                }
            )
            created_departments[d['code']] = dept_obj

            # Record contact history if newly created or if contact person, phone, designation, or email changed
            has_changed = (
                dept_created
                or (old_name and old_name != d['head_name'])
                or (old_phone and old_phone != d['phone'])
                or (old_desig and old_desig != d['designation'])
                or (old_email != d.get('email'))
            )
            if has_changed:
                DepartmentContactHistory.objects.create(
                    department=dept_obj,
                    old_name=old_name,
                    new_name=d['head_name'],
                    old_phone=old_phone or d['phone'],
                    new_phone=d['phone'],
                    reason="Corrected designation from municipality staff page",
                    confirmation_code='SEED',
                    status=DepartmentContactHistory.Status.CONFIRMED,
                    confirmed_at=timezone.now()
                )

            first_name = d['head_name_en'].split()[0]
            last_name = " ".join(d['head_name_en'].split()[1:]) if len(d['head_name_en'].split()) > 1 else ""

            user, user_created = User.objects.update_or_create(
                username=d['username'],
                defaults={
                    'first_name': first_name,
                    'last_name': last_name,
                    'phone': d['phone'],
                    'email': d.get('email') or '',
                    'role': User.Role.DEPT_HEAD,
                    'department': dept_obj,
                    'is_staff': True,
                    'must_change_password': True,
                    'is_phone_verified': True,
                }
            )

            # Preserve existing credentials ONLY if verified in DB; otherwise set new in DB
            temp_pass = existing_creds.get(d['username'])
            if not temp_pass or not user.check_password(temp_pass):
                temp_pass = f"Cgms@{secrets.token_urlsafe(12)}#"
                user.set_password(temp_pass)
                user.must_change_password = True
                user.save(update_fields=['password', 'must_change_password'])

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

        # Handle unlisted departments ONLY with explicit --deactivate-unlisted flag
        if options.get('deactivate_unlisted', False):
            valid_dept_codes = [d['code'] for d in DEPARTMENTS_DATA]
            legacy_depts = Department.objects.exclude(code__in=valid_dept_codes)
            if legacy_depts.exists():
                urban_dept = created_departments.get('DEPT_URBAN_INFRA')
                for ld in legacy_depts:
                    Complaint.objects.filter(department=ld).update(department=urban_dept)
                    Category.objects.filter(default_department=ld).update(default_department=urban_dept)
                    ld.is_active = False
                    ld.save(update_fields=['is_active'])
                self.stdout.write(f"  - Deactivated {legacy_depts.count()} legacy departments not in official list.")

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
        admin, admin_created = User.objects.update_or_create(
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
        admin_temp_pass = existing_creds.get('admin')
        if not admin_temp_pass or not admin.check_password(admin_temp_pass):
            admin_temp_pass = f"Admin@{secrets.token_urlsafe(14)}!"
            admin.set_password(admin_temp_pass)
            admin.must_change_password = True
            admin.save(update_fields=['password', 'must_change_password'])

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
