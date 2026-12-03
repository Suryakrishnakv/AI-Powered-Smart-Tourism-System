from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accommodations.models import (
    Accommodation,
    AccommodationCategory,
    AccommodationVerificationStatus,
)
from core.models import VerificationStatus
from destinations.models import (
    Category,
    City,
    Country,
    Destination,
    DestinationEntryFee,
    DestinationOperatingSchedule,
    DestinationPermit,
    District,
    StateOrUT,
    TransportHub,
)
from safety.models import EmergencyService, SafetyVerificationStatus


# All 28 Indian States + 8 Union Territories (Official Codes, Region Types, Capitals, Reference Coords & Official Portals)
INDIA_STATES_AND_UTS = [
    # 28 States
    ('Andhra Pradesh', 'AP', 'STATE', 'Amaravati', 16.506174, 80.648015, 'https://tourism.ap.gov.in/'),
    ('Arunachal Pradesh', 'AR', 'STATE', 'Itanagar', 27.084368, 93.605316, 'https://arunachaltourism.com/'),
    ('Assam', 'AS', 'STATE', 'Dispur', 26.143310, 91.789764, 'https://tourism.assam.gov.in/'),
    ('Bihar', 'BR', 'STATE', 'Patna', 25.594095, 85.137565, 'https://tourism.bihar.gov.in/'),
    ('Chhattisgarh', 'CG', 'STATE', 'Raipur', 21.251384, 81.629641, 'https://chhattisgarhtourism.in/'),
    ('Goa', 'GA', 'STATE', 'Panaji', 15.490930, 73.827850, 'https://goa-tourism.com/'),
    ('Gujarat', 'GJ', 'STATE', 'Gandhinagar', 23.215635, 72.636941, 'https://www.gujarattourism.com/'),
    ('Haryana', 'HR', 'STATE', 'Chandigarh', 30.733315, 76.779418, 'https://haryanatourism.gov.in/'),
    ('Himachal Pradesh', 'HP', 'STATE', 'Shimla', 31.104815, 77.173403, 'https://himachaltourism.gov.in/'),
    ('Jharkhand', 'JH', 'STATE', 'Ranchi', 23.344100, 85.309562, 'https://tourism.jharkhand.gov.in/'),
    ('Karnataka', 'KA', 'STATE', 'Bengaluru', 12.971599, 77.594563, 'https://karnatakatourism.org/'),
    ('Kerala', 'KL', 'STATE', 'Thiruvananthapuram', 10.850516, 76.271080, 'https://www.keralatourism.org/'),
    ('Madhya Pradesh', 'MP', 'STATE', 'Bhopal', 23.259933, 77.412615, 'https://www.mptourism.com/'),
    ('Maharashtra', 'MH', 'STATE', 'Mumbai', 19.075984, 72.877656, 'https://maharashtratourism.gov.in/'),
    ('Manipur', 'MN', 'STATE', 'Imphal', 24.817011, 93.936844, 'https://manipurtourism.gov.in/'),
    ('Meghalaya', 'ML', 'STATE', 'Shillong', 25.578773, 91.893254, 'https://www.meghalayatourism.in/'),
    ('Mizoram', 'MZ', 'STATE', 'Aizawl', 23.727107, 92.717639, 'https://tourism.mizoram.gov.in/'),
    ('Nagaland', 'NL', 'STATE', 'Kohima', 25.675114, 94.108599, 'https://tourism.nagaland.gov.in/'),
    ('Odisha', 'OD', 'STATE', 'Bhubaneswar', 20.296059, 85.824540, 'https://odishatourism.gov.in/'),
    ('Punjab', 'PB', 'STATE', 'Chandigarh', 30.733315, 76.779418, 'https://punjabtourism.punjab.gov.in/'),
    ('Rajasthan', 'RJ', 'STATE', 'Jaipur', 26.912434, 75.787271, 'https://www.tourism.rajasthan.gov.in/'),
    ('Sikkim', 'SK', 'STATE', 'Gangtok', 27.331356, 88.613811, 'https://sikkimtourism.gov.in/'),
    ('Tamil Nadu', 'TN', 'STATE', 'Chennai', 13.082680, 80.270718, 'https://www.tamilnadutourism.tn.gov.in/'),
    ('Telangana', 'TG', 'STATE', 'Hyderabad', 17.385044, 78.486671, 'https://tourism.telangana.gov.in/'),
    ('Tripura', 'TR', 'STATE', 'Agartala', 23.831457, 91.286778, 'https://tripuratourism.gov.in/'),
    ('Uttar Pradesh', 'UP', 'STATE', 'Lucknow', 26.846694, 80.946166, 'https://uptourism.gov.in/'),
    ('Uttarakhand', 'UK', 'STATE', 'Dehradun', 30.316495, 78.032192, 'https://uttarakhandtourism.gov.in/'),
    ('West Bengal', 'WB', 'STATE', 'Kolkata', 22.572646, 88.363895, 'https://wbtourism.gov.in/'),
    # 8 Union Territories
    ('Andaman and Nicobar Islands', 'AN', 'UT', 'Sri Vijaya Puram (Port Blair)', 11.623377, 92.726486, 'https://www.andamantourism.gov.in/'),
    ('Chandigarh', 'CH', 'UT', 'Chandigarh', 30.733315, 76.779418, 'https://chandigarhtourism.gov.in/'),
    ('Dadra and Nagar Haveli and Daman and Diu', 'DH', 'UT', 'Daman', 20.397373, 72.832800, 'https://ddd.gov.in/'),
    ('Delhi', 'DL', 'UT', 'New Delhi', 28.613939, 77.209021, 'https://delhitourism.gov.in/'),
    ('Jammu and Kashmir', 'JK', 'UT', 'Srinagar / Jammu', 34.083671, 74.797282, 'https://www.jktourism.jk.gov.in/'),
    ('Ladakh', 'LA', 'UT', 'Leh', 34.152586, 77.577054, 'https://ladakh.gov.in/'),
    ('Lakshadweep', 'LD', 'UT', 'Kavaratti', 10.566667, 72.616667, 'https://www.lakshadweeptourism.com/'),
    ('Puducherry', 'PY', 'UT', 'Puducherry', 11.941592, 79.808313, 'https://tourism.py.gov.in/'),
]

NATIONAL_CATEGORIES = [
    ('Hill Stations and Nature', 'hill-stations-and-nature', 'bi-tree-fill', 'Misty peaks, tea gardens & scenic highlands across India.'),
    ('Beaches and Coastal Attractions', 'beaches-and-coastal', 'bi-umbrella', 'Golden beaches and coastlines across India.'),
    ('Dams, Lakes and Backwaters', 'dams-lakes-and-backwaters', 'bi-water', 'Scenic dams, lagoons & backwaters.'),
    ('Waterfalls', 'waterfalls', 'bi-droplet-fill', 'Cascades and waterfalls across India.'),
    ('Wildlife and Ecotourism', 'wildlife-and-ecotourism', 'bi-binoculars-fill', 'Wildlife sanctuaries and ecotourism reserves.'),
    ('Historical Places and Museums', 'historical-places-and-museums', 'bi-bank', 'Monuments, palaces and museums across India.'),
    ('Temples and Religious', 'temples-and-religious', 'bi-flower1', 'Ancient temples, churches, mosques and pilgrimage centres.'),
    ('Parks, Culture and Entertainment', 'parks-culture-and-entertainment', 'bi-palette', 'Cultural complexes, gardens and public promenades.'),
    ('National Parks', 'national-parks', 'bi-tree-fill', 'Protected national parks and biodiversity reserves across India.'),
    ('Forts and Palaces', 'forts-and-palaces', 'bi-bank2', 'Historic royal forts, citadels, and heritage palaces.'),
    ('Heritage Sites', 'heritage-sites', 'bi-columns-gap', 'UNESCO and ASI-protected archaeological and architectural heritage sites.'),
    ('Lakes and Rivers', 'lakes-and-rivers', 'bi-water', 'Scenic natural lakes, sacred riverfronts, and wetland circuits.'),
    ('Adventure Tourism', 'adventure-tourism', 'bi-compass-fill', 'High-altitude passes, trekking peaks, and eco-adventure corridors.'),
    ('Islands', 'islands', 'bi-globe-asia-australia', 'Archipelagos, coral atolls, and coastal island retreats.'),
    ('Cultural Destinations', 'cultural-destinations', 'bi-palette-fill', 'Living heritage quarters, classical arts centres, and historic towns.'),
]

# Representative verified national destinations covering South, West, North, Central, East, North-East & Island circuits
# (Strictly non-Kerala states; Kerala's 14 districts & 627 destinations remain untouched)
NATIONAL_ANCHOR_DESTINATIONS = [
    # South India (multi-state circuit + capitals)
    ('TN', 'Coimbatore', 'Coimbatore', 'Marudhamalai Murugan Hill Temple', 'temples-and-religious', 11.046200, 76.851900, 'Hilltop temple dedicated to Lord Murugan on the Western Ghats foothills.', 'https://www.tamilnadutourism.tn.gov.in/', 'VERIFIED'),
    ('TN', 'The Nilgiris', 'Ooty', 'Government Botanical Garden Ooty', 'hill-stations-and-nature', 11.418400, 76.710900, 'Historic 55-acre botanical garden established in 1848 in Udhagamandalam.', 'https://www.tamilnadutourism.tn.gov.in/', 'VERIFIED'),
    ('TN', 'Chennai', 'Chennai', 'Marina Beach & Heritage Lighthouse', 'beaches-and-coastal', 13.050000, 80.282400, 'Iconic urban beachfront along the Bay of Bengal in Chennai.', 'https://www.tamilnadutourism.tn.gov.in/', 'VERIFIED'),
    ('TN', 'Thanjavur', 'Thanjavur', 'Brihadisvara Temple (UNESCO)', 'heritage-sites', 10.782800, 79.131800, '11th-century Chola Great Living Temple protected by ASI & UNESCO.', 'https://asi.nic.in/', 'VERIFIED'),
    ('KA', 'Mysuru', 'Mysuru', 'Mysore Palace (Amba Vilas)', 'forts-and-palaces', 12.305163, 76.655175, 'Official royal residence and Indo-Saracenic architectural landmark of Mysuru.', 'https://karnatakatourism.org/', 'VERIFIED'),
    ('KA', 'Bengaluru Urban', 'Bengaluru', 'Lalbagh Botanical Garden', 'parks-culture-and-entertainment', 12.950743, 77.584777, '240-acre historic botanical garden and Glass House conservatory in Bengaluru.', 'https://karnatakatourism.org/', 'VERIFIED'),
    ('KA', 'Vijayanagara', 'Hampi', 'Group of Monuments at Hampi (UNESCO)', 'heritage-sites', 15.335013, 76.460024, '14th-century Vijayanagara Empire stone heritage landscape along the Tungabhadra.', 'https://asi.nic.in/', 'VERIFIED'),
    ('AP', 'Tirupati', 'Tirupati', 'Sri Venkateswara Temple Tirumala', 'temples-and-religious', 13.683300, 79.347200, 'Major Vaishnavite hill shrine in the Seshachalam Hills.', 'https://tourism.ap.gov.in/', 'VERIFIED'),
    ('TG', 'Hyderabad', 'Hyderabad', 'Charminar & Old City Heritage Quarter', 'heritage-sites', 17.361564, 78.474665, '1591 Qutb Shahi monument and historic market landmark in Hyderabad.', 'https://tourism.telangana.gov.in/', 'VERIFIED'),
    ('PY', 'Puducherry', 'Puducherry', 'Promenade Beach & White Town Quarter', 'beaches-and-coastal', 11.933800, 79.835500, 'Coastal walkway and French-Tamil colonial heritage quarter.', 'https://tourism.py.gov.in/', 'VERIFIED'),
    ('LD', 'Lakshadweep', 'Kavaratti', 'Kavaratti Marine Lagoon & Aquarium', 'islands', 10.566900, 72.642000, 'Coral lagoon island capital with marine conservation displays (ENTRY PERMIT REQUIRED).', 'https://www.lakshadweeptourism.com/', 'VERIFIED'),
    # West India
    ('GA', 'North Goa', 'Panaji', 'Fort Aguada & Sinquerim Coast', 'forts-and-palaces', 15.492000, 73.773600, '17th-century coastal citadel and lighthouse overlooking the Mandovi estuary.', 'https://asi.nic.in/', 'VERIFIED'),
    ('MH', 'Mumbai City', 'Mumbai', 'Gateway of India & Elephanta Ferry Jetty', 'heritage-sites', 18.921984, 72.834654, 'Iconic 1924 waterfront basalt arch monument on Apollo Bunder.', 'https://maharashtratourism.gov.in/', 'VERIFIED'),
    ('MH', 'Chhatrapati Sambhajinagar', 'Aurangabad', 'Ellora Caves (UNESCO)', 'heritage-sites', 20.026800, 75.177100, 'Rock-cut Buddhist, Hindu, and Jain monastic caves protected by ASI.', 'https://asi.nic.in/', 'VERIFIED'),
    ('GJ', 'Narmada', 'Kevadia', 'Statue of Unity Complex', 'cultural-destinations', 21.838000, 73.719100, 'Monumental Sardar Vallabhbhai Patel memorial by the Narmada basin.', 'https://www.gujarattourism.com/', 'VERIFIED'),
    ('DH', 'Daman', 'Daman', 'Moti Daman Fort Heritage Complex', 'forts-and-palaces', 20.405000, 72.835200, '16th-century coastal fort complex along the Daman Ganga estuary.', 'https://ddd.gov.in/', 'VERIFIED'),
    # North & Central India
    ('DL', 'New Delhi', 'New Delhi', 'Qutub Minar Complex (UNESCO)', 'heritage-sites', 28.524475, 77.185521, '12th-century UNESCO sandstone victory tower and Archaeological Park.', 'https://asi.nic.in/', 'VERIFIED'),
    ('UP', 'Agra', 'Agra', 'Taj Mahal (UNESCO)', 'heritage-sites', 27.175145, 78.042142, '17th-century ivory-white marble mausoleum on the right bank of the Yamuna.', 'https://asi.nic.in/', 'VERIFIED'),
    ('UP', 'Varanasi', 'Varanasi', 'Dashashwamedh Ghat & Kashi Heritage Riverfront', 'cultural-destinations', 25.306900, 83.010300, 'Historic sacred ghat promenade along the Ganga.', 'https://uptourism.gov.in/', 'VERIFIED'),
    ('RJ', 'Jaipur', 'Jaipur', 'Amber Fort & Maota Lake', 'forts-and-palaces', 26.985487, 75.851345, '16th-century Rajput hillside palace-fort complex (UNESCO Hill Forts of Rajasthan).', 'https://www.tourism.rajasthan.gov.in/', 'VERIFIED'),
    ('MP', 'Chhatarpur', 'Khajuraho', 'Khajuraho Group of Monuments (UNESCO)', 'heritage-sites', 24.852000, 79.921700, '10th-century Chandela architectural temple ensemble protected by ASI.', 'https://asi.nic.in/', 'VERIFIED'),
    ('CG', 'Bastar', 'Jagdalpur', 'Chitrakote Waterfalls', 'waterfalls', 19.207200, 81.701100, 'Broad horseshoe waterfall on the Indravati River.', 'https://chhattisgarhtourism.in/', 'VERIFIED'),
    ('HR', 'Kurukshetra', 'Kurukshetra', 'Brahma Sarovar Heritage Tank', 'lakes-and-rivers', 29.961500, 76.829100, 'Historic architectural sacred water tank and museum belt.', 'https://haryanatourism.gov.in/', 'VERIFIED'),
    ('PB', 'Amritsar', 'Amritsar', 'Sri Harmandir Sahib & Heritage Complex', 'temples-and-religious', 31.619980, 74.876485, 'Foremost spiritual landmark and architectural complex of Amritsar.', 'https://punjabtourism.punjab.gov.in/', 'VERIFIED'),
    ('CH', 'Chandigarh', 'Chandigarh', 'Sukhna Lake & Rock Garden Promenade', 'lakes-and-rivers', 30.742100, 76.818800, 'Le Corbusier planned catchment lake and Nek Chand sculptural garden.', 'https://chandigarhtourism.gov.in/', 'VERIFIED'),
    ('UK', 'Nainital', 'Ramnagar', 'Jim Corbett National Park (Dhikala Zone Gate)', 'national-parks', 29.530000, 78.774700, 'India\'s oldest national park and Project Tiger reserve (advance forest permit mandatory).', 'https://uttarakhandtourism.gov.in/', 'VERIFIED'),
    ('HP', 'Shimla', 'Shimla', 'The Ridge & Christ Church Heritage Walk', 'hill-stations-and-nature', 31.104500, 77.175300, 'Open heritage promenade overlooking the Dhauladhar and Himalayan foothills.', 'https://himachaltourism.gov.in/', 'VERIFIED'),
    ('JK', 'Srinagar', 'Srinagar', 'Dal Lake & Mughal Gardens (Shalimar Bagh)', 'lakes-and-rivers', 34.149200, 74.873200, '17th-century terraced Mughal garden overlooking Dal Lake.', 'https://www.jktourism.jk.gov.in/', 'VERIFIED'),
    ('LA', 'Leh', 'Leh', 'Pangong Tso & Leh Palace Heritage Sector', 'adventure-tourism', 34.166100, 77.586500, 'High-altitude Himalayan heritage sector (Inner Line / Protected permit compliance for Pangong).', 'https://ladakh.gov.in/', 'VERIFIED'),
    # East & North-East & Islands
    ('WB', 'Kolkata', 'Kolkata', 'Victoria Memorial Hall & Gardens', 'historical-places-and-museums', 22.544808, 88.342558, '1921 white Makrana marble museum and architectural garden on Maidan.', 'https://wbtourism.gov.in/', 'VERIFIED'),
    ('WB', 'Darjeeling', 'Darjeeling', 'Darjeeling Himalayan Railway Heritage Station', 'hill-stations-and-nature', 27.041000, 88.266300, 'UNESCO World Heritage mountain narrow-gauge railway hub.', 'https://wbtourism.gov.in/', 'VERIFIED'),
    ('OD', 'Puri', 'Konark', 'Konark Sun Temple (UNESCO)', 'heritage-sites', 19.887600, 86.094500, '13th-century Kalinga sandstone chariot monument protected by ASI.', 'https://asi.nic.in/', 'VERIFIED'),
    ('BR', 'Gaya', 'Bodh Gaya', 'Mahabodhi Temple Complex (UNESCO)', 'heritage-sites', 24.696100, 84.991400, 'UNESCO World Heritage spiritual complex at Bodh Gaya.', 'https://tourism.bihar.gov.in/', 'VERIFIED'),
    ('JH', 'Latehar', 'Betla', 'Betla National Park & Palamau Gate', 'national-parks', 23.886000, 84.190000, 'Wildlife reserve in the Chota Nagpur plateau (forest dept permit regulated).', 'https://tourism.jharkhand.gov.in/', 'VERIFIED'),
    ('SK', 'Gangtok', 'Gangtok', 'Tsomgo (Changu) Lake High-Altitude Reserve', 'lakes-and-rivers', 27.374600, 88.763400, 'Glacial mountain lake along the Nathula corridor (permit mandatory).', 'https://sikkimtourism.gov.in/', 'VERIFIED'),
    ('AS', 'Golaghat', 'Kaziranga', 'Kaziranga National Park (UNESCO / Kohora Gate)', 'national-parks', 26.577500, 93.171100, 'UNESCO World Heritage sanctuary famed for Indian one-horned rhinoceros.', 'https://tourism.assam.gov.in/', 'VERIFIED'),
    ('ML', 'East Khasi Hills', 'Sohra', 'Nohkalikai Falls & Sohra Plateau', 'waterfalls', 25.275700, 91.686900, 'Dramatic plunge waterfall overlooking the East Khasi escarpment.', 'https://www.meghalayatourism.in/', 'VERIFIED'),
    ('AR', 'Tawang', 'Tawang', 'Tawang Monastery Heritage Precinct', 'temples-and-religious', 27.586100, 91.859400, 'Historic 17th-century Himalayan Buddhist monastery (Inner Line Permit mandatory).', 'https://arunachaltourism.com/', 'VERIFIED'),
    ('MN', 'Bishnupur', 'Moirang', 'Loktak Lake & Keibul Lamjao Gateway', 'national-parks', 24.513000, 93.816000, 'Freshwater phumdi lake and world\'s only floating national park habitat.', 'https://manipurtourism.gov.in/', 'VERIFIED'),
    ('MZ', 'Aizawl', 'Reiek', 'Reiek Tlang & Mizo Heritage Village', 'cultural-destinations', 23.679000, 92.603000, 'Scenic mountain crest and preserved traditional Mizo architectural village.', 'https://tourism.mizoram.gov.in/', 'VERIFIED'),
    ('NL', 'Kohima', 'Kisama', 'Kisama Naga Heritage Village', 'cultural-destinations', 25.622700, 94.115700, 'Official cultural complex hosting the annual Hornbill Heritage Festival.', 'https://tourism.nagaland.gov.in/', 'VERIFIED'),
    ('TR', 'Gomati', 'Udaipur', 'Neermahal Water Palace (Rudrasagar Lake)', 'forts-and-palaces', 23.496100, 91.312500, '1930 royal water palace situated in the middle of Rudrasagar Lake.', 'https://tripuratourism.gov.in/', 'VERIFIED'),
    ('AN', 'South Andaman', 'Sri Vijaya Puram', 'Cellular Jail National Memorial', 'historical-places-and-museums', 11.674400, 92.747800, 'National heritage monument commemorating India\'s freedom struggle.', 'https://www.andamantourism.gov.in/', 'VERIFIED'),
]

NATIONAL_GATEWAY_HUBS = [
    ('DL', 'New Delhi', 'Indira Gandhi International Airport (DEL)', 'AIRPORT', 'DEL', 28.556160, 77.100281, 'https://www.newdelhiairport.in/', 'Airports Authority of India / DIAL'),
    ('MH', 'Mumbai City', 'Chhatrapati Shivaji Maharaj International Airport (BOM)', 'AIRPORT', 'BOM', 19.088686, 72.867919, 'https://csmia.adaniairports.com/', 'AAI / CSMIA Official'),
    ('KA', 'Bengaluru Urban', 'Kempegowda International Airport (BLR)', 'AIRPORT', 'BLR', 13.198635, 77.706593, 'https://www.bengaluruairport.com/', 'AAI / BIAL Official'),
    ('KA', 'Bengaluru Urban', 'Krantivira Sangolli Rayanna (Bengaluru City) Railway Station', 'RAILWAY', 'SBC', 12.978400, 77.571200, 'https://indianrailways.gov.in/', 'Indian Railways Official'),
    ('KA', 'Mysuru', 'Mysuru Junction Railway Station', 'RAILWAY', 'MYS', 12.316800, 76.644800, 'https://indianrailways.gov.in/', 'Indian Railways / SWR'),
    ('TN', 'Coimbatore', 'Coimbatore International Airport (CJB)', 'AIRPORT', 'CJB', 11.030031, 77.043382, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('TN', 'Coimbatore', 'Coimbatore Junction Railway Station', 'RAILWAY', 'CBE', 10.997400, 76.966900, 'https://indianrailways.gov.in/', 'Southern Railway'),
    ('TN', 'Chennai', 'Chennai International Airport (MAA)', 'AIRPORT', 'MAA', 12.994112, 80.170867, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('TG', 'Hyderabad', 'Rajiv Gandhi International Airport (HYD)', 'AIRPORT', 'HYD', 17.240263, 78.429385, 'https://www.hyderabad.aero/', 'AAI / GHIAL Official'),
    ('WB', 'Kolkata', 'Netaji Subhas Chandra Bose International Airport (CCU)', 'AIRPORT', 'CCU', 22.654738, 88.446722, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('RJ', 'Jaipur', 'Jaipur International Airport (JAI)', 'AIRPORT', 'JAI', 26.824191, 75.812161, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('AS', 'Golaghat', 'Guwahati / Lokpriya Gopinath Bordoloi Airport (GAU)', 'AIRPORT', 'GAU', 26.106092, 91.585938, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('JK', 'Srinagar', 'Sheikh ul-Alam International Airport Srinagar (SXR)', 'AIRPORT', 'SXR', 33.987100, 74.774200, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('LA', 'Leh', 'Kushok Bakula Rimpochee Airport Leh (IXL)', 'AIRPORT', 'IXL', 34.135872, 77.546514, 'https://www.aai.aero/', 'Airports Authority of India'),
    ('AN', 'South Andaman', 'Veer Savarkar International Airport (IXZ)', 'AIRPORT', 'IXZ', 11.641160, 92.729744, 'https://www.aai.aero/', 'Airports Authority of India'),
]


class Command(BaseCommand):
    help = 'Safely seeds Country (India), all 28 States + 8 UTs, national categories, cities, flagship monuments, and national hubs without duplicating Kerala records.'

    @transaction.atomic
    def handle(self, *args, **options):
        today = timezone.now().date()

        # 1. Country: India
        india, _ = Country.objects.update_or_create(
            iso_code='IN',
            defaults={
                'name': 'India',
                'slug': 'india',
                'iso3_code': 'IND',
                'capital': 'New Delhi',
                'source_name': 'Government of India Official Portal',
                'source_url': 'https://www.india.gov.in/',
                'verification_status': VerificationStatus.VERIFIED,
                'last_verified_date': today,
            },
        )

        # 2. All 28 States + 8 UTs (Kerala row enriched in place; ID untouched)
        state_map = {}
        for name, code, rtype, cap, lat, lng, url in INDIA_STATES_AND_UTS:
            st, _ = StateOrUT.objects.update_or_create(
                code=code,
                defaults={
                    'country': india,
                    'name': name,
                    'slug': slugify(name),
                    'region_type': rtype,
                    'capital': cap,
                    'latitude': Decimal(f'{lat:.6f}'),
                    'longitude': Decimal(f'{lng:.6f}'),
                    'official_tourism_website': url,
                    'tourism_helpline': '1800-425-4747' if code == 'KL' else '1800-11-1363',
                    'source_name': f'{name} Official Tourism / Govt of India',
                    'source_url': url,
                    'verification_status': VerificationStatus.VERIFIED,
                    'last_verified_date': today,
                },
            )
            state_map[code] = st

        # Ensure existing 14 Kerala districts are linked cleanly to Kerala state without duplication
        kerala = state_map['KL']
        District.objects.filter(state__isnull=True).update(state=kerala)

        # 3. Expand national categories non-destructively
        for cname, cslug, icon, desc in NATIONAL_CATEGORIES:
            Category.objects.get_or_create(
                slug=cslug,
                defaults={'name': cname, 'icon': icon, 'description': desc},
            )
        cat_map = {c.slug: c for c in Category.objects.all()}

        # 4. Anchor districts, cities, and curated official national flagship destinations (outside Kerala)
        created_dests = 0
        for s_code, dist_name, city_name, d_name, cat_slug, lat, lng, desc, src_url, v_status in NATIONAL_ANCHOR_DESTINATIONS:
            st = state_map[s_code]
            dist_slug = slugify(f'{dist_name}-{s_code.lower()}')
            dist_obj, _ = District.objects.get_or_create(
                state=st,
                name=dist_name,
                defaults={
                    'slug': dist_slug,
                    'headquarters': city_name,
                    'description': f'{dist_name} tourism district in {st.name}, India.',
                    'latitude': Decimal(f'{lat:.6f}'),
                    'longitude': Decimal(f'{lng:.6f}'),
                    'official_dtpc_website': src_url,
                    'source_name': f'{st.name} Official Portal',
                    'source_url': src_url,
                    'verification_status': VerificationStatus.VERIFIED,
                    'last_verified_date': today,
                },
            )
            city_slug = slugify(f'{city_name}-{s_code.lower()}')
            city_obj, _ = City.objects.get_or_create(
                state=st,
                name=city_name,
                defaults={
                    'slug': city_slug,
                    'district': dist_obj,
                    'latitude': Decimal(f'{lat:.6f}'),
                    'longitude': Decimal(f'{lng:.6f}'),
                    'is_major_hub': True,
                    'source_name': f'{st.name} Tourism Portal',
                    'source_url': src_url,
                    'verification_status': VerificationStatus.VERIFIED,
                    'last_verified_date': today,
                },
            )
            dest_slug = slugify(f'{d_name}-{s_code.lower()}')[:195]
            cat_obj = cat_map.get(cat_slug) or cat_map.get('historical-places-and-museums') or next(iter(cat_map.values()))
            dest_obj, was_created = Destination.objects.get_or_create(
                slug=dest_slug,
                defaults={
                    'name': d_name,
                    'country': india,
                    'state': st,
                    'district': dist_obj,
                    'city': city_obj,
                    'category': cat_obj,
                    'short_description': desc[:490],
                    'detailed_description': f'{desc} Located in {city_name}, {dist_name} ({st.name}). Refer to official portal for live visiting schedule and fees.',
                    'village_locality': city_name,
                    'latitude': Decimal(f'{lat:.6f}'),
                    'longitude': Decimal(f'{lng:.6f}'),
                    'official_website': src_url,
                    'source_name': f'{st.name} Tourism / ASI / Govt of India',
                    'source_url': src_url,
                    'verification_status': v_status,
                    'last_verified_date': today,
                },
            )
            if was_created:
                created_dests += 1
            DestinationEntryFee.objects.get_or_create(destination=dest_obj, defaults={'fee_status': 'UNKNOWN'})
            DestinationOperatingSchedule.objects.get_or_create(destination=dest_obj, defaults={'is_verified': False})
            DestinationPermit.objects.get_or_create(
                destination=dest_obj,
                defaults={
                    'permit_required': 'YES' if s_code in ('LA', 'AR', 'SK', 'LD') else 'NO',
                    'issuing_authority': f'{st.name} Administration / Forest Dept',
                },
            )

        # 5. National gateway transport hubs (reusing existing TransportHub table cleanly)
        for s_code, dist_name, h_name, h_type, iata, lat, lng, site, src in NATIONAL_GATEWAY_HUBS:
            st = state_map[s_code]
            dist_obj = District.objects.filter(state=st, name=dist_name).first() or st.districts.first()
            if not dist_obj:
                continue
            TransportHub.objects.get_or_create(
                district=dist_obj,
                name=h_name,
                hub_type=h_type,
                defaults={
                    'state': st,
                    'code': iata,
                    'locality': dist_name,
                    'official_website': site,
                    'latitude': Decimal(f'{lat:.6f}'),
                    'longitude': Decimal(f'{lng:.6f}'),
                    'source_name': src,
                    'source_url': site,
                    'verification_status': VerificationStatus.VERIFIED,
                    'last_verified_date': today,
                },
            )

        # 6. National 24x7 Ministry of Tourism Toll-Free Helpline (1800-11-1363 / 1363) + sample Heritage/KTDC/State stays
        EmergencyService.objects.get_or_create(
            organization_name='Incredible India Tourist Info Line (24x7 Multilingual)',
            category=EmergencyService.ServiceCategory.TOURIST_ASSISTANCE,
            defaults={
                'phone_number': '1800-11-1363',
                'alternate_phone': '1363',
                'is_statewide_helpline': True,
                'notes': 'Ministry of Tourism, Government of India 24x7 national tourist assistance helpline.',
                'source_name': 'Ministry of Tourism, Government of India',
                'source_url': 'https://tourism.gov.in/',
                'verification_status': SafetyVerificationStatus.VERIFIED,
                'last_verified_date': today,
            },
        )
        stay_cat_hotel = AccommodationCategory.objects.filter(slug='hotel').first() or AccommodationCategory.objects.first()
        if stay_cat_hotel:
            for s_code, d_name, p_name, p_slug, lat, lng, url in [
                ('KA', 'Mysuru', 'KSTDC Hotel Mayura Hoysala, Mysuru', 'kstdc-mayura-hoysala-mysuru', 12.313200, 76.642500, 'https://www.kstdc.co/'),
                ('TN', 'The Nilgiris', 'TTDC Hotel Tamilnadu, Ooty', 'ttdc-hotel-tamilnadu-ooty', 11.408500, 76.706100, 'https://www.ttdconline.com/'),
                ('RJ', 'Jaipur', 'RTDC Hotel Teej, Jaipur', 'rtdc-hotel-teej-jaipur', 26.921000, 75.792000, 'https://rtdc.tourism.rajasthan.gov.in/'),
            ]:
                st = state_map[s_code]
                d_obj = District.objects.filter(state=st, name=d_name).first()
                if d_obj:
                    Accommodation.objects.get_or_create(
                        slug=p_slug,
                        defaults={
                            'name': p_name,
                            'category': stay_cat_hotel,
                            'state': st,
                            'district': d_obj,
                            'locality': d_name,
                            'latitude': Decimal(f'{lat:.6f}'),
                            'longitude': Decimal(f'{lng:.6f}'),
                            'description': f'State Tourism Development Corporation property in {d_name}, {st.name}. Verify live tariff and room inventory at the official booking portal.',
                            'official_website': url,
                            'booking_url': url,
                            'source_name': f'{st.name} State Tourism Development Corporation',
                            'source_url': url,
                            'verification_status': AccommodationVerificationStatus.VERIFIED,
                            'last_verified_date': today,
                        },
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f'All-India geography seed complete: Country=India, '
                f'States={StateOrUT.objects.filter(region_type="STATE").count()}, '
                f'UTs={StateOrUT.objects.filter(region_type="UT").count()}, '
                f'Districts={District.objects.count()} (Kerala={District.objects.filter(state__code="KL").count()}), '
                f'Cities={City.objects.count()}, '
                f'Destinations={Destination.objects.count()} (+{created_dests} national anchors), '
                f'Hubs={TransportHub.objects.count()}.'
            )
        )
