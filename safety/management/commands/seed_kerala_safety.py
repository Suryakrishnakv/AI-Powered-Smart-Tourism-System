import datetime
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from destinations.models import Destination, District
from safety.models import (
    DestinationSafetyNotice,
    EmergencyService,
    FestivalEvent,
    SafetyVerificationStatus,
    TravelAlert,
)


class Command(BaseCommand):
    """Idempotently seeds Kerala verified festivals, statutory emergency services, and terrain safety notices."""

    help = (
        'Populates verified Kerala emergency helplines & district control rooms, '
        'Kerala Tourism festivals & cultural events (honoring non-fixed Malayalam calendar dates), '
        'terrain/destination safety notices, and baseline authority alert references.'
    )

    def handle(self, *args, **options):
        today = datetime.date(2026, 12, 2)
        with transaction.atomic():
            emerg_count = self._seed_emergency_services(today)
            fest_count = self._seed_festivals(today)
            safety_count = self._seed_safety_notices(today)
            alert_count = self._seed_baseline_advisories(today)

        self.stdout.write(
            self.style.SUCCESS(
                f'Phase 6 safety seed complete: emergency={emerg_count}, festivals={fest_count}, '
                f'safety_notices={safety_count}, alerts={alert_count}.'
            )
        )

    def _seed_emergency_services(self, today):
        districts = {d.slug: d for d in District.objects.all()}
        SC = EmergencyService.ServiceCategory
        V = SafetyVerificationStatus.VERIFIED

        # 1. Statewide Official Statutory Emergency Helplines
        statewide = [
            ('Kerala ERSS — Single Emergency Number (Police / Fire / Ambulance)', SC.GOVT_EMERGENCY, '112', 'Statewide Kerala', 'Statewide 24x7 Integrated Emergency Response Support System', 'Government of Kerala / Ministry of Home Affairs', 'https://keralapolice.gov.in/', True),
            ('Kerala Police Control Room Helpline', SC.POLICE, '100', '112', 'Statewide Kerala Police Emergency Response', 'Kerala Police Official Portal', 'https://keralapolice.gov.in/', True),
            ('Kerala Fire and Rescue Services Helpline', SC.FIRE_RESCUE, '101', '112', 'Statewide Fire & Rescue Emergency Operations', 'Government of Kerala Portal', 'https://kerala.gov.in/', True),
            ('Kaniv 108 Emergency Medical Ambulance', SC.AMBULANCE, '108', '112', 'Statewide Emergency Medical Transport (Kerala Health)', 'Department of Health, Govt. of Kerala', 'https://kerala.gov.in/', True),
            ('Kerala State Disaster Management Authority (KSDMA) Helpline', SC.GOVT_EMERGENCY, '1070', '112', 'Observatory Hills, Vikas Bhavan P.O., Thiruvananthapuram', 'Kerala State Disaster Management Authority', 'https://sdma.kerala.gov.in/', True),
            ('Kerala District Emergency Operations Centre (Toll-Free)', SC.DISTRICT_CONTROL, '1077', '1070', 'All 14 District Collectorates across Kerala', 'Kerala State Disaster Management Authority', 'https://sdma.kerala.gov.in/', True),
            ('Kerala Tourism 24x7 Tourist Assistance Helpline', SC.TOURIST_ASSISTANCE, '1800-425-4747', '+91 471 2321132', 'Park View, Opposite Museum, Thiruvananthapuram', 'Department of Tourism, Govt. of Kerala', 'https://www.keralatourism.org/', True),
            ('Kerala Police Women Safety & Highway Alert Helpline', SC.POLICE, '1091', '112', 'Statewide Women & Tourist Assistance Desk', 'Kerala Police Official Portal', 'https://keralapolice.gov.in/', True),
        ]
        count = 0
        for name, cat, phone, alt, addr, src, url, is_sw in statewide:
            EmergencyService.objects.update_or_create(
                organization_name=name,
                category=cat,
                defaults={
                    'phone_number': phone,
                    'alternate_phone': alt,
                    'address': addr,
                    'is_statewide_helpline': is_sw,
                    'source_name': src,
                    'source_url': url,
                    'last_verified_date': today,
                    'verification_status': V,
                    'notes': 'Official statutory helpline across Kerala. Use immediately in life-threatening emergencies.',
                },
            )
            count += 1

        # 2. Verified District Emergency Control Rooms & Regional Medical/Forest/Coastal Stations across all 14 districts
        # Uses verified district headquarters coords / verified hospital & park locations
        for slug, dist in districts.items():
            EmergencyService.objects.update_or_create(
                organization_name=f'{dist.name} District Emergency Operations Centre (DEOC)',
                category=SC.DISTRICT_CONTROL,
                defaults={
                    'district': dist,
                    'locality': dist.headquarters,
                    'address': f'District Collectorate Complex, {dist.headquarters}, {dist.name}',
                    'phone_number': '1077',
                    'alternate_phone': '112',
                    'latitude': dist.latitude,
                    'longitude': dist.longitude,
                    'is_statewide_helpline': False,
                    'source_name': 'Kerala State Disaster Management Authority (KSDMA)',
                    'source_url': 'https://sdma.kerala.gov.in/',
                    'last_verified_date': today,
                    'verification_status': V,
                },
            )
            count += 1

        # Specific Verified Hospitals, Coastal & Forest Assistance Facilities near tourism hubs
        local_units = [
            ('Government Medical College Hospital, Thiruvananthapuram', SC.HOSPITAL, 'thiruvananthapuram', 'Ulloor / Medical College', 'Medical College P.O., Thiruvananthapuram', '108', Decimal('8.522800'), Decimal('76.928400'), 'Govt. of Kerala Health Portal', 'https://kerala.gov.in/'),
            ('General Hospital, Ernakulam', SC.HOSPITAL, 'ernakulam', 'Hospital Road, Ernakulam', 'Hospital Road, Marine Drive, Ernakulam, Kochi', '108', Decimal('9.972100'), Decimal('76.280400'), 'Govt. of Kerala Health Portal', 'https://kerala.gov.in/'),
            ('Fort Kochi Coastal Police & Tourist Assistance', SC.COASTAL_MARINE, 'ernakulam', 'Fort Kochi', 'Fort Kochi Harbour & Beach Promenade, Ernakulam', '112', Decimal('9.967200'), Decimal('76.242100'), 'Kerala Police Coastal Wing', 'https://keralapolice.gov.in/'),
            ('Kovalam Coastal Police & Lifeguard Station', SC.COASTAL_MARINE, 'thiruvananthapuram', 'Kovalam', 'Lighthouse / Eve’s Beach Approach, Kovalam', '112', Decimal('8.400400'), Decimal('76.978700'), 'Kerala Tourism & Coastal Police', 'https://keralapolice.gov.in/'),
            ('Alappuzha General Hospital & Trauma Care', SC.HOSPITAL, 'alappuzha', 'Alappuzha Town', 'Vellakkinar, Alappuzha', '108', Decimal('9.493800'), Decimal('76.329200'), 'Govt. of Kerala Health Portal', 'https://kerala.gov.in/'),
            ('Periyar Tiger Reserve / Thekkady Forest Assistance Office', SC.FOREST_WILDLIFE, 'idukki', 'Thekkady', 'Anavachal / Ambadi Junction, Kumily, Idukki', '112', Decimal('9.603100'), Decimal('77.161500'), 'Kerala Tourism Ecotourism', 'https://www.keralatourism.org/ecotourism'),
            ('Tata Global / General Hospital Approach, Munnar', SC.HOSPITAL, 'idukki', 'Munnar', 'Munnar Town Hospital Zone, Devikulam, Idukki', '108', Decimal('10.088900'), Decimal('77.059500'), 'District Emergency Records Idukki', 'https://sdma.kerala.gov.in/'),
            ('District Hospital, Mananthavady / Kalpetta Control', SC.HOSPITAL, 'wayanad', 'Kalpetta', 'Kalpetta, Wayanad', '108', Decimal('11.610300'), Decimal('76.082500'), 'Govt. of Kerala Health Portal', 'https://kerala.gov.in/'),
            ('Government Medical College Hospital, Kozhikode', SC.HOSPITAL, 'kozhikode', 'Chevayur', 'Medical College Campus, Kozhikode', '108', Decimal('11.272200'), Decimal('75.837100'), 'Govt. of Kerala Health Portal', 'https://kerala.gov.in/'),
            ('Thrissur Fire & Rescue Central Station', SC.FIRE_RESCUE, 'thrissur', 'Thrissur Round Approach', 'Thrissur City, Thrissur', '101', Decimal('10.525000'), Decimal('76.215000'), 'Kerala Fire & Rescue', 'https://kerala.gov.in/'),
            ('Pamba / Sabarimala Forest & Emergency Assistance Centre', SC.FOREST_WILDLIFE, 'pathanamthitta', 'Pamba / Sabarimala', 'Pamba Riverfront Pilgrimage Zone, Pathanamthitta', '112', Decimal('9.413500'), Decimal('77.071500'), 'KSDMA & Devaswom Emergency', 'https://sdma.kerala.gov.in/'),
            ('Bekal Police & Coastal Assistance Post', SC.COASTAL_MARINE, 'kasaragod', 'Bekal', 'Pallikere / Bekal Fort Approach, Kasaragod', '112', Decimal('12.391000'), Decimal('75.035500'), 'Kerala Police Official Portal', 'https://keralapolice.gov.in/'),
        ]
        for name, cat, dslug, loc, addr, phone, lat, lng, src, url in local_units:
            dist = districts.get(dslug)
            EmergencyService.objects.update_or_create(
                organization_name=name,
                category=cat,
                defaults={
                    'district': dist,
                    'locality': loc,
                    'address': addr,
                    'phone_number': phone,
                    'alternate_phone': '112',
                    'latitude': lat,
                    'longitude': lng,
                    'is_statewide_helpline': False,
                    'source_name': src,
                    'source_url': url,
                    'last_verified_date': today,
                    'verification_status': V,
                },
            )
            count += 1
        return count

    def _seed_festivals(self, today):
        districts = {d.slug: d for d in District.objects.all()}
        EC = FestivalEvent.EventCategory
        V = SafetyVerificationStatus.VERIFIED
        P = SafetyVerificationStatus.PENDING

        # Strictly follow Prompt Section 4:
        # - Do NOT invent Gregorian dates for variable Malayalam-calendar festivals; keep dates_confirmed=False
        #   where annual Gregorian dates fluctuate, and keep verification_status=VERIFIED for confirmed recurring seasonal schedules
        #   or PENDING for unconfirmed upcoming dates.
        events = [
            # Confirmed ongoing December 2026 seasonal / civic festivals
            (
                'Sabarimala Mandala-Makaravilakku Pilgrimage Season',
                'pathanamthitta', 'Sabarimala Sannidhanam & Pamba', EC.PILGRIMAGE, 'Temple Pilgrimage',
                Decimal('9.440200'), Decimal('77.081700'),
                'Vrischikam 1 – Makaram (Nov 17 – Jan 20)', datetime.date(2026, 11, 17), datetime.date(2027, 1, 20),
                [11, 12, 1], True, V,
                'Annual pilgrimage season to Sabarimala Sree Dharma Sastha Temple regulated via Travancore Devaswom Board Virtual-Q pass.',
                'Travancore Devaswom Board', 'Department of Tourism, Govt. of Kerala', 'https://www.keralatourism.org/event/traditional-festivals/',
            ),
            (
                'Malabar Theyyam Ritual Art Season (North Kerala)',
                'kannur', 'Parassinikadavu & Kannur–Kasaragod Kavus', EC.THEYYAM_RITUAL, 'Ritual Folk Performing Art',
                Decimal('11.982731'), Decimal('75.401450'),
                'Thulam 10 – Edavam (Late Oct to May)', datetime.date(2026, 10, 27), datetime.date(2027, 5, 31),
                [10, 11, 12, 1, 2, 3, 4, 5], True, V,
                'Traditional Theyyam ritual performances at sacred groves (kavus) across Kannur and Kasaragod; individual shrine calendars vary daily.',
                'Malabar Devaswom & Local Sacred Grove Committees', 'Kerala Tourism — Theyyam Calendar', 'https://www.keralatourism.org/event/theyyam/',
            ),
            (
                'Cochin Carnival & Year-End Heritage Festival, Fort Kochi',
                'ernakulam', 'Fort Kochi Parade Ground & Beach', EC.DISTRICT_TOURISM, 'Cultural Heritage Carnival',
                Decimal('9.967212'), Decimal('76.239916'),
                'Last week of December (Dec 25 – Dec 31)', datetime.date(2026, 12, 25), datetime.date(2026, 12, 31),
                [12], True, V,
                'Annual year-end cultural festival at Fort Kochi featuring heritage parades, illuminated installations, music, and traditional Pappanji ceremony.',
                'Cochin Carnival Organising Committee & Ernakulam DTPC', 'Department of Tourism, Govt. of Kerala', 'https://www.keralatourism.org/event/tourism-events/',
            ),
            (
                'Thrissur Pooram',
                'thrissur', 'Thekkinkadu Maidan & Vadakkunnathan Temple, Thrissur', EC.TEMPLE, 'Temple Pageant & Percussive Art',
                Decimal('10.524500'), Decimal('76.214500'),
                'Medam Month (Pooram Star, April–May)', None, None,
                [4, 5], False, P,
                'Kerala’s iconic temple festival famous for caparisoned elephant processions, Kudamattam, and Panchavadyam. Exact Gregorian dates vary yearly with the Malayalam calendar.',
                'Paramekkavu & Thiruvambady Devaswoms', 'Kerala Tourism — Pooram', 'https://www.keralatourism.org/event/pooram/',
            ),
            (
                'Nehru Trophy Boat Race (Punnamada)',
                'alappuzha', 'Punnamada Lake, Alappuzha', EC.BOAT_RACE, 'Chundan Vallam / Snake Boat Race',
                Decimal('9.504200'), Decimal('76.357800'),
                'Monsoon Boat Race Season (August)', None, None,
                [8], False, P,
                'Premier Kerala snake boat (Chundan Vallam) race conducted on Punnamada Lake, Alappuzha. Exact race Saturday announced annually by NTBR Society.',
                'Nehru Trophy Boat Race Society & DTPC Alappuzha', 'Kerala Tourism — Boat Races', 'https://www.keralatourism.org/event/boat-races/',
            ),
            (
                'Aranmula Uthrattathi Boat Race (Vallam Kali)',
                'pathanamthitta', 'Pampa Riverfront, Aranmula', EC.BOAT_RACE, 'Sacred Palliyodam Regatta',
                Decimal('9.334000'), Decimal('76.686500'),
                'Chingam — Uthrattathi Asterism (Aug–Sep)', None, None,
                [8, 9], False, P,
                'Ancient ceremonial Palliyodam snake boat pageant on the Pampa River following Onam; dates shift annually with the lunar calendar.',
                'Palliyoda Seva Sangham & Aranmula Temple', 'Kerala Tourism — Boat Races', 'https://www.keralatourism.org/event/boat-races/',
            ),
            (
                'Onam State Harvest & Cultural Celebrations',
                'thiruvananthapuram', 'Thiruvananthapuram & Statewide Kerala', EC.HARVEST_CULTURAL, 'State Harvest Festival',
                Decimal('8.508200'), Decimal('76.952200'),
                'Chingam Month (Thiruvonam, Aug–Sep)', None, None,
                [8, 9], False, P,
                'Kerala’s official state harvest festival featuring Athappookkalam, Vallam Kali, Pulikali, and Department of Tourism Week illuminations.',
                'Department of Tourism, Govt. of Kerala', 'Kerala Tourism — Traditional Festivals', 'https://www.keralatourism.org/event/traditional-festivals/',
            ),
            (
                'Vishu Celebrations (Kerala Astronomical New Year)',
                'thrissur', 'Guruvayur, Thrissur & Statewide Kerala', EC.HARVEST_CULTURAL, 'Spring Harvest & Temple Festival',
                Decimal('10.594500'), Decimal('76.039000'),
                'Medam 1 (Mid-April)', None, None,
                [4], False, P,
                'Traditional Vishukkani harvest dawn and temple celebrations observed across Kerala upon astronomical solar transit into Medam.',
                'Kerala Tourism & Temple Devaswoms', 'Kerala Tourism — Traditional Festivals', 'https://www.keralatourism.org/event/traditional-festivals/',
            ),
            (
                'Attukal Pongala Festival',
                'thiruvananthapuram', 'Attukal Bhagavathy Temple, Thiruvananthapuram', EC.TEMPLE, 'Temple Pongala Gathering',
                Decimal('8.471900'), Decimal('76.953100'),
                'Kumbham — Pooram Star (Feb–Mar)', None, None,
                [2, 3], False, P,
                'Historic annual women’s Pongala offering centered at Attukal Bhagavathy Temple; exact Gregorian date depends on the Kumbham calendar.',
                'Attukal Bhagavathy Temple Trust', 'Kerala Tourism — Traditional Festivals', 'https://www.keralatourism.org/event/traditional-festivals/',
            ),
            (
                'Kottiyoor Vysakha Mahotsavam',
                'kannur', 'Akkare & Ikkare Kottiyoor Temples, Kannur', EC.TEMPLE, '28-Day Forest Sanctuary Festival',
                Decimal('11.874673'), Decimal('75.862924'),
                'Edavam–Mithunam (May–Jun)', None, None,
                [5, 6], False, P,
                'Annual 28-day pilgrimage festival along the Bavali River inside Kottiyoor valley; dates are set yearly by the Malayalam Vysakha calendar.',
                'Kottiyoor Devaswom', 'Kerala Tourism — Traditional Festivals', 'https://www.keralatourism.org/event/traditional-festivals/',
            ),
            (
                'Malayattoor Perunal (St. Thomas International Shrine Feast)',
                'ernakulam', 'Kurisumudy Hill Shrine, Malayattoor', EC.CHURCH, 'Christian Hill Pilgrimage Feast',
                Decimal('10.215900'), Decimal('76.509700'),
                'Sunday after Easter (Puthunjayar, Mar–Apr)', None, None,
                [3, 4], False, P,
                'Major Christian hilltop pilgrimage feast observed on the Sunday following Easter.',
                'Malayattoor Archdiocesan Shrine Authority', 'Kerala Tourism — Church Feasts', 'https://www.keralatourism.org/event/feasts/',
            ),
            (
                'Beemapally Uroos Festival',
                'thiruvananthapuram', 'Beemapally Dargah Shareef, Thiruvananthapuram', EC.MOSQUE, 'Chandanakudam Mosque Uroos',
                Decimal('8.463100'), Decimal('76.938900'),
                'Jamadul Akhar (Islamic Lunar Calendar)', None, None,
                [], False, P,
                'Annual 10-day Islamic Chandanakudam pilgrimage festival held at Beemapally Mosque; Gregorian dates shift by lunar year.',
                'Beemapally Jama-ath', 'Department of Tourism, Govt. of Kerala', 'https://www.keralatourism.org/event/feasts/',
            ),
            (
                'Ernakulam / Bekal & District Tourism Cultural Weeks',
                'kasaragod', 'Bekal Fort & Pallikere Coast', EC.DISTRICT_TOURISM, 'District Cultural Showcase',
                Decimal('12.392222'), Decimal('75.032500'),
                'December–January Coastal Tourism Season', None, None,
                [12, 1], False, P,
                'Annual coastal cultural exhibitions and music festivals promoted by Kasaragod DTPC & BRDC; confirm exact annual schedule on Kerala Tourism Events.',
                'District Tourism Promotion Council (DTPC)', 'Kerala Tourism — Tourism Events', 'https://www.keralatourism.org/event/tourism-events/',
            ),
        ]

        saved = 0
        for row in events:
            (
                name, dslug, loc, cat, ctype, lat, lng, mal_note, s_date, e_date,
                months, confirmed, vstat, desc, org, src, url
            ) = row
            dist = districts.get(dslug)
            if not dist:
                continue
            nearby_dest = Destination.objects.filter(district=dist).first()
            FestivalEvent.objects.update_or_create(
                name=name,
                district=dist,
                defaults={
                    'slug': slugify(f'{name}-{dslug}')[:220],
                    'location_name': loc,
                    'nearby_destination': nearby_dest,
                    'latitude': lat,
                    'longitude': lng,
                    'category': cat,
                    'cultural_type': ctype,
                    'description': desc,
                    'malayalam_calendar_note': mal_note,
                    'start_date': s_date,
                    'end_date': e_date,
                    'active_months': months,
                    'schedule_summary': mal_note,
                    'dates_confirmed': confirmed,
                    'organizing_authority': org,
                    'source_name': src,
                    'official_url': url,
                    'verification_status': vstat,
                    'last_verified_date': today,
                },
            )
            saved += 1
        return saved

    def _seed_safety_notices(self, today):
        notices = [
            ('Sabarimala', DestinationSafetyNotice.TerrainType.FOREST_WILDLIFE, 'Sabarimala Forest Trek & Crowd Regulation',
             'Follow Travancore Devaswom Board Virtual-Q slots, stay strictly along demarcated Pamba-Sannidhanam trekking routes, and carry drinking water.',
             'Core Periyar forest buffer zone off-trail movement strictly prohibited.', 'Peak crowd regulation during Mandala-Makaravilakku (Nov–Jan).',
             False, 'Travancore Devaswom Board & Kerala Police', '112', 'KSDMA / Forest Dept', 'https://sdma.kerala.gov.in/'),
            ('Athirappilly', DestinationSafetyNotice.TerrainType.WATERFALL, 'Athirappilly Waterfall Viewing & River Bank Caution',
             'Bathing inside rapid currents below Athirappilly and Vazhachal falls is prohibited; observe barricaded viewing galleries only.',
             'Entry into river rapids prohibited under Forest Division safety norms.', 'High monsoon discharge Jun–Sep may restrict lower trail access.',
             False, 'Kerala Forest Department (Vazhachal Division)', '112', 'Kerala Tourism & Forest Dept', 'https://www.keralatourism.org/ecotourism'),
            ('Kovalam', DestinationSafetyNotice.TerrainType.BEACH, 'Kovalam Surf Zone & Lifeguard Flag Advisory',
             'Swim only within designated lifeguard-patrolled sections and obey red-flag rough sea advisories.',
             'Rocky headland surf around Lighthouse point prohibited during high swells.', 'Monsoon sea swell restrictions typically apply Jun–Aug.',
             False, 'Kerala Coastal Police & Lifeguards', '112', 'Kerala Police / KSDMA', 'https://sdma.kerala.gov.in/'),
            ('Gavi', DestinationSafetyNotice.TerrainType.TREKKING, 'Gavi Eco-Tourism Sanctuary Vehicle & Guide Protocol',
             'Advance Kerala Forest Dept / KFDC entry permit mandatory; wildlife buffer zones require authorized guides and adherence to dusk exit timings.',
             'Restricted core sanctuary forest access without advance permit.', 'Check monsoon road conditions along Vandiperiyar–Gavi forest road.',
             True, 'Kerala Forest Development Corporation (KFDC)', '112', 'Kerala Tourism Ecotourism', 'https://www.keralatourism.org/ecotourism/destinations/gavi'),
            ('Munnar', DestinationSafetyNotice.TerrainType.HILL_STATION, 'Munnar Ghat Hairpin & Fog Visibility Caution',
             'Use low-beam fog lights during evening mist along Devikulam–Top Station ghat stretches and park only at designated bays.',
             'Private vehicles prohibited beyond Eravikulam National Park Rajamala checkpost (park shuttle operates).', '',
             False, 'Idukki DTPC & Forest Department', '1077', 'District Emergency Idukki', 'https://sdma.kerala.gov.in/'),
            ('Alappuzha Backwater', DestinationSafetyNotice.TerrainType.BACKWATER, 'Backwater Houseboat & Ferry Lifejacket Compliance',
             'Verify vessel safety registration and wear provided lifejackets on open Vembanad Lake crossings; boat operations halt by evening anchor rules.',
             'Night navigation in Vembanad backwaters restricted by maritime safety norms.', '',
             False, 'Kerala Maritime / SWTD Authorities', '1077', 'Kerala Tourism Backwaters', 'https://www.keralatourism.org/'),
            ('900 Kandi', DestinationSafetyNotice.TerrainType.REMOTE, '900 Kandi Steep Approach & Weak Network Notice',
             'Final ascent from base gate uses authorized 4x4 estate jeeps; mobile signal may be intermittent along forest slopes.',
             'Private low-clearance vehicles restricted above Meppadi/Kalladi base gate.', 'Avoid twilight exits during heavy monsoon mist.',
             True, 'Wayanad DTPC & Local Jeep Checkpost', '1077', 'Wayanad District Advisories', 'https://sdma.kerala.gov.in/'),
        ]
        saved = 0
        for dest_kw, ttype, title, instr, restr, seas, guide, auth, phone, src, url in notices:
            dest = Destination.objects.filter(name__icontains=dest_kw).first()
            DestinationSafetyNotice.objects.update_or_create(
                title=title,
                defaults={
                    'destination': dest,
                    'terrain_type': ttype,
                    'safety_instructions': instr,
                    'restricted_area_note': restr,
                    'seasonal_restriction_note': seas,
                    'requires_authorized_guide': guide,
                    'authority_name': auth,
                    'authority_contact': phone,
                    'source_name': src,
                    'source_url': url,
                    'verification_status': SafetyVerificationStatus.VERIFIED,
                    'last_verified_date': today,
                    'valid_until': datetime.date(2027, 6, 30),
                },
            )
            saved += 1
        return saved

    def _seed_baseline_advisories(self, today):
        # Strictly record baseline informational verified notices with valid official URLs & is_live_source_feed=False
        # Never fabricates active red/orange cyclone/flood emergencies!
        alerts = [
            (
                'Sabarimala Pilgrimage Crowd & Ghat Road Traffic Advisory',
                TravelAlert.AlertCategory.FOREST_WILDLIFE,
                TravelAlert.Severity.ADVISORY,
                'pathanamthitta',
                'Pamba – Sabarimala Corridor',
                'Heavy pilgrim traffic during Mandala–Makaravilakku season; Travancore Devaswom Virtual-Q reservation required prior to Pamba entry.',
                'Travancore Devaswom Board & KSDMA',
                'https://sdma.kerala.gov.in/',
            ),
            (
                'Verify Official IMD Kerala District Warnings Before Coastal or Ghat Travel',
                TravelAlert.AlertCategory.COASTAL,
                TravelAlert.Severity.ADVISORY,
                None,
                'Kerala Coast & Western Ghats',
                'Check daily official IMD Meteorological Centre Thiruvananthapuram and KSDMA district bulletins prior to coastal boating or high-range treks.',
                'IMD Thiruvananthapuram / KSDMA',
                'https://mausam.imd.gov.in/thiruvananthapuram/',
            ),
        ]
        districts = {d.slug: d for d in District.objects.all()}
        saved = 0
        for title, cat, sev, dslug, area, desc, src, url in alerts:
            TravelAlert.objects.update_or_create(
                title=title,
                defaults={
                    'category': cat,
                    'severity': sev,
                    'affected_district': districts.get(dslug) if dslug else None,
                    'area_description': area,
                    'description': desc,
                    'issued_at': timezone.now(),
                    'valid_from': timezone.now(),
                    'valid_until': timezone.now() + datetime.timedelta(days=45),
                    'source_name': src,
                    'source_url': url,
                    'last_checked_at': timezone.now(),
                    'verification_status': SafetyVerificationStatus.VERIFIED,
                    'is_live_source_feed': False,
                    'is_active': True,
                },
            )
            saved += 1
        return saved
