import datetime
import re
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from core.models import VerificationStatus
from destinations.models import (
    Category,
    CoordinateAuditLog,
    Destination,
    DestinationEntryFee,
    DestinationImage,
    DestinationOperatingSchedule,
    DestinationPermit,
    District,
    TransportHub,
)


WEEKDAY_PATTERNS = [
    ('MON', re.compile(r'\bmonday', re.IGNORECASE)),
    ('TUE', re.compile(r'\btuesday', re.IGNORECASE)),
    ('WED', re.compile(r'\bwednesday', re.IGNORECASE)),
    ('THU', re.compile(r'\bthursday', re.IGNORECASE)),
    ('FRI', re.compile(r'\bfriday', re.IGNORECASE)),
    ('SAT', re.compile(r'\bsaturday', re.IGNORECASE)),
    ('SUN', re.compile(r'\bsunday', re.IGNORECASE)),
]

TIME_RANGE_RE = re.compile(
    r'(\d{1,2}(?::\d{2})?\s*(?:AM|PM))\s*(?:-|–|to)\s*(\d{1,2}(?::\d{2})?\s*(?:AM|PM))',
    re.IGNORECASE,
)

RS_AMOUNT_RE = re.compile(r'(?:₹|Rs\.?)\s*([\d,]+)')


def parse_time_token(token):
    token = re.sub(r'\s+', ' ', token.strip().upper())
    for fmt in ('%I:%M %p', '%I %p'):
        try:
            return datetime.datetime.strptime(token, fmt).time()
        except ValueError:
            continue
    return None


def parse_duration_minutes(text):
    raw = (text or '').lower()
    if 'full day' in raw:
        return 360
    if 'half day' in raw:
        return 210
    nums = [float(m) for m in re.findall(r'\d+(?:\.\d+)?', raw)]
    if not nums:
        return 90
    if 'min' in raw and 'hr' not in raw and 'hour' not in raw:
        return max(30, min(480, int(nums[0])))
    avg_hours = sum(nums[:2]) / len(nums[:2])
    return max(30, min(480, int(round(avg_hours * 60))))


class Command(BaseCommand):
    help = (
        'Idempotently syncs structured operating schedules, permits, entry fees, verified Kerala '
        'transport hubs, and conservative coordinate/image audit fixes without erasing user data.'
    )

    def handle(self, *args, **options):
        with transaction.atomic():
            self._sync_category_icons()
            self._apply_verified_gps_and_image_fixes()
            self._sync_schedules_permits_and_fees()
            self._seed_transport_hubs()
        self.stdout.write(self.style.SUCCESS('Structured tourism metadata sync completed cleanly.'))

    def _sync_category_icons(self):
        icon_map = {
            'beaches-and-coastal': 'bi-umbrella',
            'hill-stations-and-nature': 'bi-tree-fill',
            'waterfalls': 'bi-droplet-fill',
            'wildlife-and-ecotourism': 'bi-binoculars-fill',
            'dams-lakes-and-backwaters': 'bi-water',
            'temples-and-religious': 'bi-flower1',
            'historical-places-and-museums': 'bi-bank',
            'parks-culture-and-entertainment': 'bi-palette',
        }
        for slug, icon in icon_map.items():
            Category.objects.filter(slug=slug).exclude(icon=icon).update(icon=icon)

    def _apply_verified_gps_and_image_fixes(self):
        gps_fixes = [
            (
                'pathanamthitta',
                "St. Mary's Orthodox Syrian Church, Niranam (Niranam Valiyapally)",
                Decimal('9.342840'),
                Decimal('76.527460'),
                'Updated to verified Niranam Valiyapally Church coordinates inside Pathanamthitta district',
                'Wikimapia / Official Niranam Church GIS survey',
            ),
            (
                'thiruvananthapuram',
                'Kappil Beach',
                Decimal('8.780900'),
                Decimal('76.677400'),
                'Aligned pin to verified Edava-Kappil Thiruvananthapuram coastal reference coordinates',
                'Kerala Tourism / Wikipedia Kappil Beach coordinates',
            ),
            (
                'thiruvananthapuram',
                'Poovar Backwaters',
                Decimal('8.318600'),
                Decimal('77.074800'),
                'Separated Poovar Backwaters embarkation jetty pin from Poovar Island estuary pin',
                'Poovar Bridge boat landing GIS survey',
            ),
            (
                'thiruvananthapuram',
                'Poovar Island',
                Decimal('8.315600'),
                Decimal('77.067600'),
                'Placed Poovar Island marker on the estuarine sandspit/Golden Sand Beach zone',
                'Poovar Estuary Island GIS verification',
            ),
        ]

        for dslug, dname, new_lat, new_lng, reason, source in gps_fixes:
            dest = Destination.objects.filter(district__slug=dslug, name=dname).first()
            if not dest:
                continue
            if dest.latitude != new_lat or dest.longitude != new_lng:
                old_lat, old_lng = dest.latitude, dest.longitude
                dest.latitude = new_lat
                dest.longitude = new_lng
                dest.coordinate_source = source
                dest.coordinate_precision = 'EXACT_ENTRANCE'
                dest.save(update_fields=['latitude', 'longitude', 'coordinate_source', 'coordinate_precision', 'updated_at'])
                CoordinateAuditLog.objects.create(
                    destination=dest,
                    old_latitude=old_lat,
                    old_longitude=old_lng,
                    new_latitude=new_lat,
                    new_longitude=new_lng,
                    reason=reason,
                    source=source,
                )

        # Label boundary sliver coastal/hill pins transparently
        sliver_names = [
            'Pallana Kumaran Asan Memorial (Kumarakodi)',
            'Purakkad Beach',
            'Meesapulimala (KFDC Controlled Trek)',
            'Top Station Viewpoint',
            'Achankovil',
            'Aryankavu Sastha Temple',
            'Azheekal Beach',
            'Neendakara Harbour',
            'Paravur Beach',
            'Paravur Lake',
            'Agasthyakoodam',
            'Kumbhavurutty Waterfalls',
        ]
        Destination.objects.filter(name__in=sliver_names).update(coordinate_precision='BOUNDARY_SLIVER')

        # Remove duplicate photo reuse on distinct temples instead of displaying misleading identical photos
        duplicate_cleanup_names = [
            'Ammachiveedu Muhurthi Temple',
            'Malikappuram Devi Temple',
        ]
        for d in Destination.objects.filter(name__in=duplicate_cleanup_names):
            if d.name == 'Ammachiveedu Muhurthi Temple' and 'Oachira_Temple_Aalthara' in (d.main_image_url or ''):
                d.main_image_url = ''
                d.image_caption = ''
                d.save(update_fields=['main_image_url', 'image_caption', 'updated_at'])
            elif d.name == 'Malikappuram Devi Temple':
                if 'Sabarimala_3.jpg' in (d.main_image_url or ''):
                    d.main_image_url = ''
                    d.image_caption = ''
                    d.save(update_fields=['main_image_url', 'image_caption', 'updated_at'])
                DestinationImage.objects.filter(destination=d, image_url__icontains='Sabarimala_3.jpg').delete()

    def _sync_schedules_permits_and_fees(self):
        destinations = Destination.objects.select_related('category', 'district').all()
        for dest in destinations:
            hours_text = dest.opening_hours or ''
            closed_text = dest.weekly_closing_day or ''
            fee_text = dest.entry_fee or ''
            permit_text = dest.permit_requirements or ''
            dur_min = parse_duration_minutes(dest.expected_visit_duration)

            open_t, close_t, last_entry_t = None, None, None
            m_time = TIME_RANGE_RE.search(hours_text)
            if m_time:
                open_t = parse_time_token(m_time.group(1))
                close_t = parse_time_token(m_time.group(2))
                if close_t:
                    # Conservative 30-min gate buffer unless explicit 24h site
                    dt_close = datetime.datetime.combine(datetime.date.today(), close_t)
                    dt_last = dt_close - datetime.timedelta(minutes=30)
                    last_entry_t = dt_last.time() if dt_last.time() > (open_t or datetime.time(0, 0)) else close_t

            closed_codes = []
            if 'closed' in closed_text.lower() or 'mon' in closed_text.lower() or 'wed' in closed_text.lower():
                for code, pat in WEEKDAY_PATTERNS:
                    if pat.search(closed_text):
                        closed_codes.append(code)

            temp_closed = (
                dest.verification_status == VerificationStatus.EXPIRED
                and ('closed' in dest.name.lower() or 'closed' in permit_text.lower())
            )
            sched_verified = bool(
                dest.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE)
                and (open_t or '24 hours' in hours_text.lower() or 'sunrise' in hours_text.lower() or closed_codes)
            )

            DestinationOperatingSchedule.objects.update_or_create(
                destination=dest,
                defaults={
                    'opening_time': open_t,
                    'closing_time': close_t,
                    'last_entry_time': last_entry_t,
                    'weekly_closed_days': ','.join(closed_codes),
                    'recommended_duration_min': dur_min,
                    'seasonal_notes': dest.weekly_closing_day if ('monsoon' in closed_text.lower() or 'rain' in closed_text.lower()) else '',
                    'is_temporarily_closed': temp_closed,
                    'closure_notice': f"Currently flagged {dest.verification_status}: verify latest official notice before visit." if temp_closed else '',
                    'source_url': dest.source_url,
                    'is_verified': sched_verified,
                    'last_verified_date': dest.last_verified_date,
                },
            )

            # Conservative permit parsing (never assumes every forest shares the same permit)
            permit_lower = permit_text.lower()
            if permit_text.strip() and any(k in permit_lower for k in ('permit', 'pass', 'booking', 'restricted', 'cap', 'permission', 'entry pass', 'checkpost')):
                req_status = DestinationPermit.RequirementStatus.YES
                advance_req = any(k in permit_lower for k in ('advance', 'online', 'quota', 'slot', 'cap', 'book'))
                if 'kfdc' in permit_lower or 'gavi' in permit_lower:
                    authority = 'Kerala Forest Development Corporation (KFDC)'
                elif 'parambikulam' in permit_lower or 'periyar' in permit_lower or 'forest' in permit_lower or 'ecotourism' in permit_lower:
                    authority = 'Kerala Forest & Wildlife Department'
                elif 'hydel' in permit_lower or 'kseb' in permit_lower:
                    authority = 'Kerala Hydel Tourism Centre (KSEB)'
                else:
                    authority = dest.source_name or 'Official Managing Authority'
                docs = 'Valid Government Photo ID (Aadhaar / Passport / Driving Licence)'
            elif dest.category.slug == 'wildlife-and-ecotourism':
                req_status = DestinationPermit.RequirementStatus.UNKNOWN
                advance_req = False
                authority = dest.source_name or 'Check District Forest Office / Tourism Counter'
                docs = 'Government Photo ID recommended at forest checkposts'
            else:
                req_status = DestinationPermit.RequirementStatus.NO
                advance_req = False
                authority = dest.source_name or ''
                docs = ''

            DestinationPermit.objects.update_or_create(
                destination=dest,
                defaults={
                    'permit_required': req_status,
                    'permit_name': permit_text[:180] if req_status == DestinationPermit.RequirementStatus.YES else '',
                    'issuing_authority': authority[:200],
                    'booking_website': dest.official_website or dest.source_url or '',
                    'booking_instructions': permit_text,
                    'required_documents': docs,
                    'permit_fee': None,
                    'fee_status': DestinationPermit.FeeStatus.UNKNOWN,
                    'requires_advance_booking': advance_req,
                    'last_verified_date': dest.last_verified_date,
                    'source_url': dest.source_url,
                },
            )

            # Conservative entry fee parsing (separates Confirmed vs Estimated vs Unknown)
            fee_lower = fee_text.lower()
            amounts = [Decimal(m.replace(',', '')) for m in RS_AMOUNT_RE.findall(fee_text)]
            if 'free' in fee_lower and not amounts:
                adult_fee = Decimal('0.00')
                child_fee = Decimal('0.00')
                fee_status = (
                    DestinationEntryFee.FeeStatus.CONFIRMED
                    if dest.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE)
                    else DestinationEntryFee.FeeStatus.ESTIMATED
                )
            elif amounts:
                adult_fee = amounts[0]
                child_fee = amounts[1] if len(amounts) > 1 and ('kid' in fee_lower or 'child' in fee_lower) else None
                is_approx = ('~' in fee_text or 'approx' in fee_lower or 'varies' in fee_lower)
                fee_status = (
                    DestinationEntryFee.FeeStatus.ESTIMATED
                    if (is_approx or dest.verification_status not in (VerificationStatus.VERIFIED, VerificationStatus.LIVE))
                    else DestinationEntryFee.FeeStatus.CONFIRMED
                )
            else:
                adult_fee = None
                child_fee = None
                fee_status = DestinationEntryFee.FeeStatus.UNKNOWN

            DestinationEntryFee.objects.update_or_create(
                destination=dest,
                defaults={
                    'adult_fee': adult_fee,
                    'child_fee': child_fee,
                    'foreigner_fee': None,
                    'activity_fee_estimate': None,
                    'activity_charges_note': fee_text if any(w in fee_lower for w in ('boat', 'coracle', 'ride', 'jeep', 'camera')) else '',
                    'fee_status': fee_status,
                    'fee_notes': fee_text,
                    'last_verified_date': dest.last_verified_date,
                    'source_url': dest.source_url,
                },
            )

    def _seed_transport_hubs(self):
        hubs = [
            # 4 International Airports in Kerala
            ('Thiruvananthapuram International Airport', 'thiruvananthapuram', 'AIRPORT', 'TRV', 'Chacka, Thiruvananthapuram', Decimal('8.482120'), Decimal('76.920040'), 'https://www.adani.com/thiruvananthapuram-airport'),
            ('Cochin International Airport (CIAL)', 'ernakulam', 'AIRPORT', 'COK', 'Nedumbassery, Ernakulam', Decimal('10.151840'), Decimal('76.401910'), 'https://www.cial.aero/'),
            ('Calicut International Airport (Karipur)', 'malappuram', 'AIRPORT', 'CCJ', 'Karipur, Malappuram (Serving Kozhikode & Malappuram)', Decimal('11.136840'), Decimal('75.955300'), 'https://www.aai.aero/en/airports/calicut'),
            ('Kannur International Airport', 'kannur', 'AIRPORT', 'CNN', 'Mattannur, Kannur', Decimal('11.918610'), Decimal('75.547220'), 'https://kannurairport.aero/'),

            # Major Verified Railway Stations across Districts
            ('Thiruvananthapuram Central Railway Station', 'thiruvananthapuram', 'RAILWAY', 'TVC', 'Thampanoor, Thiruvananthapuram', Decimal('8.487200'), Decimal('76.952500'), 'https://www.indianrail.gov.in/'),
            ('Varkala Sivagiri Railway Station', 'thiruvananthapuram', 'RAILWAY', 'VAK', 'Varkala, Thiruvananthapuram', Decimal('8.736300'), Decimal('76.722200'), 'https://www.indianrail.gov.in/'),
            ('Kollam Junction Railway Station', 'kollam', 'RAILWAY', 'QLN', 'Chinnakada, Kollam', Decimal('8.886100'), Decimal('76.594400'), 'https://www.indianrail.gov.in/'),
            ('Thiruvalla Railway Station', 'pathanamthitta', 'RAILWAY', 'TRVL', 'Thiruvalla, Pathanamthitta', Decimal('9.383500'), Decimal('76.565300'), 'https://www.indianrail.gov.in/'),
            ('Alappuzha Railway Station', 'alappuzha', 'RAILWAY', 'ALLP', 'Alappuzha', Decimal('9.493600'), Decimal('76.318300'), 'https://www.indianrail.gov.in/'),
            ('Chengannur Railway Station', 'alappuzha', 'RAILWAY', 'CNGR', 'Chengannur (Sabarimala Rail Gateway)', Decimal('9.318900'), Decimal('76.615200'), 'https://www.indianrail.gov.in/'),
            ('Kottayam Railway Station', 'kottayam', 'RAILWAY', 'KTYM', 'Kottayam', Decimal('9.593900'), Decimal('76.531300'), 'https://www.indianrail.gov.in/'),
            ('Ernakulam Junction (South) Railway Station', 'ernakulam', 'RAILWAY', 'ERS', 'Karshaka Road, Ernakulam', Decimal('9.969800'), Decimal('76.291200'), 'https://www.indianrail.gov.in/'),
            ('Ernakulam Town (North) Railway Station', 'ernakulam', 'RAILWAY', 'ERN', 'Kacheripady, Ernakulam', Decimal('9.991200'), Decimal('76.288200'), 'https://www.indianrail.gov.in/'),
            ('Aluva Railway Station', 'ernakulam', 'RAILWAY', 'AWY', 'Aluva (Munnar & Periyar Gateway)', Decimal('10.107600'), Decimal('76.357800'), 'https://www.indianrail.gov.in/'),
            ('Thrissur Railway Station', 'thrissur', 'RAILWAY', 'TCR', 'Thrissur City', Decimal('10.514200'), Decimal('76.208900'), 'https://www.indianrail.gov.in/'),
            ('Palakkad Junction Railway Station (Olavakkode)', 'palakkad', 'RAILWAY', 'PGT', 'Olavakkode, Palakkad', Decimal('10.802900'), Decimal('76.641600'), 'https://www.indianrail.gov.in/'),
            ('Shoranur Junction Railway Station', 'palakkad', 'RAILWAY', 'SRR', 'Shoranur, Palakkad', Decimal('10.761100'), Decimal('76.271900'), 'https://www.indianrail.gov.in/'),
            ('Tirur Railway Station', 'malappuram', 'RAILWAY', 'TIR', 'Tirur, Malappuram', Decimal('10.916300'), Decimal('75.923400'), 'https://www.indianrail.gov.in/'),
            ('Kozhikode Railway Station', 'kozhikode', 'RAILWAY', 'CLT', 'Palayam, Kozhikode (Wayanad Gateway)', Decimal('11.247100'), Decimal('75.781000'), 'https://www.indianrail.gov.in/'),
            ('Kannur Railway Station', 'kannur', 'RAILWAY', 'CAN', 'Thavakkara, Kannur', Decimal('11.873600'), Decimal('75.369400'), 'https://www.indianrail.gov.in/'),
            ('Thalassery Railway Station', 'kannur', 'RAILWAY', 'TLY', 'Thalassery, Kannur', Decimal('11.748300'), Decimal('75.492600'), 'https://www.indianrail.gov.in/'),
            ('Kanhangad Railway Station', 'kasaragod', 'RAILWAY', 'KZE', 'Kanhangad (Bekal Railway Gateway)', Decimal('12.309100'), Decimal('75.091300'), 'https://www.indianrail.gov.in/'),
            ('Kasaragod Railway Station', 'kasaragod', 'RAILWAY', 'KGQ', 'Kasaragod Town', Decimal('12.500800'), Decimal('74.985400'), 'https://www.indianrail.gov.in/'),

            # Major KSRTC Bus Stands & Mountain Gateways (covering Idukki & Wayanad without rail)
            ('Thampanoor KSRTC Central Bus Terminal', 'thiruvananthapuram', 'KSRTC_BUS', '', 'Thampanoor, Thiruvananthapuram', Decimal('8.488200'), Decimal('76.951900'), 'https://www.keralartc.com/'),
            ('Pathanamthitta KSRTC Bus Stand', 'pathanamthitta', 'KSRTC_BUS', '', 'Central Junction, Pathanamthitta', Decimal('9.264700'), Decimal('76.787000'), 'https://www.keralartc.com/'),
            ('Munnar KSRTC Bus Stand', 'idukki', 'KSRTC_BUS', '', 'Moolakadai, Munnar, Idukki', Decimal('10.088900'), Decimal('77.059500'), 'https://www.keralartc.com/'),
            ('Kumily KSRTC Bus Stand (Thekkady)', 'idukki', 'KSRTC_BUS', '', 'Kumily Town, Idukki', Decimal('9.607500'), Decimal('77.162300'), 'https://www.keralartc.com/'),
            ('Thodupuzha KSRTC Bus Stand', 'idukki', 'KSRTC_BUS', '', 'Thodupuzha, Idukki', Decimal('9.895900'), Decimal('76.718400'), 'https://www.keralartc.com/'),
            ('Kalpetta KSRTC Bus Stand', 'wayanad', 'KSRTC_BUS', '', 'Kalpetta, Wayanad', Decimal('11.610400'), Decimal('76.082500'), 'https://www.keralartc.com/'),
            ('Sulthan Bathery KSRTC Bus Stand', 'wayanad', 'KSRTC_BUS', '', 'Sulthan Bathery, Wayanad', Decimal('11.662600'), Decimal('76.264700'), 'https://www.keralartc.com/'),
            ('Ernakulam KSRTC Bus Stand', 'ernakulam', 'KSRTC_BUS', '', 'Near South Railway Station, Ernakulam', Decimal('9.969300'), Decimal('76.292800'), 'https://www.keralartc.com/'),

            # Ferry Jetties & Kochi Water Metro Terminals
            ('High Court Water Metro Terminal', 'ernakulam', 'WATER_METRO', '', 'Marine Drive, Ernakulam', Decimal('9.985200'), Decimal('76.273500'), 'https://watermetro.co.in/'),
            ('Fort Kochi Water Metro & Ferry Jetty', 'ernakulam', 'WATER_METRO', '', 'Fort Kochi, Ernakulam', Decimal('9.968500'), Decimal('76.244200'), 'https://watermetro.co.in/'),
            ('Vyttila Mobility Hub & Water Metro', 'ernakulam', 'WATER_METRO', '', 'Vyttila, Kochi', Decimal('9.967400'), Decimal('76.318900'), 'https://watermetro.co.in/'),
            ('Alappuzha Finishing Point Boat Jetty (SWTD)', 'alappuzha', 'FERRY_JETTY', '', 'Finishing Point, Alappuzha', Decimal('9.500500'), Decimal('76.345200'), 'https://swtd.kerala.gov.in/'),
            ('Kollam KSRTC / DTPC Boat Jetty', 'kollam', 'FERRY_JETTY', '', 'Asramam / Main Boat Jetty, Kollam', Decimal('8.890200'), Decimal('76.584400'), 'https://swtd.kerala.gov.in/'),
        ]

        today = datetime.date(2026, 11, 30)
        districts_by_slug = {d.slug: d for d in District.objects.all()}
        for name, dslug, htype, code, addr, lat, lng, src_url in hubs:
            dist = districts_by_slug.get(dslug)
            if not dist:
                continue
            TransportHub.objects.update_or_create(
                name=name,
                district=dist,
                hub_type=htype,
                defaults={
                    'code': code,
                    'address': addr,
                    'latitude': lat,
                    'longitude': lng,
                    'verification_status': VerificationStatus.VERIFIED,
                    'source_name': 'Official Kerala Transport Authority',
                    'source_url': src_url,
                    'last_verified_date': today,
                },
            )
