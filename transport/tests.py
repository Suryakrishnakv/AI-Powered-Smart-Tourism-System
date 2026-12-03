import datetime
import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import VerificationStatus
from destinations.models import Category, Destination, District, SavedTrip, TransportHub
from destinations.services.itinerary import calculate_trip_expenses
from destinations.services.pdf_export import generate_trip_pdf_bytes
from transport.models import (
    DataBasisChoices,
    DestinationTransportConnection,
    FareScopeChoices,
    TransportDataSource,
    TransportFare,
    TransportMode,
    TransportProvider,
    TransportRoute,
    TransportSchedule,
    TransportVerificationHistory,
    TripTransportSegment,
)
from transport.services.connectivity import (
    LIVE_UNAVAILABLE_MSG,
    find_nearest_hubs_grouped,
    get_destination_connectivity,
    get_true_road_metrics,
    resolve_last_mile_guidance,
)


class Phase4TransportConnectivityTests(TestCase):
    """Comprehensive Phase 4 test suite using isolated test fixtures (never mutating live DB)."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='kerala_traveller', password='Password@123')
        cls.other_user = User.objects.create_user(username='other_traveller', password='Password@123')
        cls.staff_user = User.objects.create_superuser(
            username='transport_admin', password='Password@123', email='admin@keralatourism.org'
        )

        cls.ekm = District.objects.create(
            name='Ernakulam', slug='ernakulam', headquarters='Kakkanad', description='Commercial hub.',
            latitude=Decimal('9.981600'), longitude=Decimal('76.299900')
        )
        cls.wyd = District.objects.create(
            name='Wayanad', slug='wayanad', headquarters='Kalpetta', description='Highland district.',
            latitude=Decimal('11.610300'), longitude=Decimal('76.082500')
        )
        cls.knr = District.objects.create(
            name='Kannur', slug='kannur', headquarters='Kannur', description='Coastal heritage.',
            latitude=Decimal('11.874500'), longitude=Decimal('75.370400')
        )
        cls.tvm = District.objects.create(
            name='Thiruvananthapuram', slug='thiruvananthapuram', headquarters='Thiruvananthapuram', description='Capital district.',
            latitude=Decimal('8.524100'), longitude=Decimal('76.936600')
        )

        cls.cat_hill = Category.objects.create(name='Hill Stations', slug='hill-stations-and-nature')
        cls.cat_beach = Category.objects.create(name='Beaches', slug='beaches-and-coastal')

        cls.dest_fort_kochi = Destination.objects.create(
            name='Fort Kochi',
            slug='fort-kochi',
            district=cls.ekm,
            category=cls.cat_beach,
            village_locality='Fort Kochi',
            short_description='Historic coastal quarter in Kochi.',
            detailed_description='Historic coastal quarter with ferry and Water Metro access.',
            latitude=Decimal('9.965800'),
            longitude=Decimal('76.242100'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kerala Tourism',
        )
        cls.dest_900_kandi = Destination.objects.create(
            name='900 Kandi',
            slug='900-kandi',
            district=cls.wyd,
            category=cls.cat_hill,
            village_locality='Meppadi',
            short_description='Forest hill viewpoint in Wayanad.',
            detailed_description='Requires authorized 4x4 jeep ascent.',
            latitude=Decimal('11.503000'),
            longitude=Decimal('76.122000'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='Wayanad DTPC',
        )
        cls.dest_palakkayam = Destination.objects.create(
            name='Palakkayam Thattu',
            slug='palakkayam-thattu',
            district=cls.knr,
            category=cls.cat_hill,
            village_locality='Naduvil',
            short_description='Scenic hill station accessible by paved road.',
            detailed_description='Accessible via paved approach road without mandatory 4x4.',
            latitude=Decimal('12.165000'),
            longitude=Decimal('75.612000'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kannur DTPC',
        )

        # Create multi-modal hubs
        cls.hub_cok = TransportHub.objects.create(
            name='Cochin International Airport',
            hub_type=TransportHub.HubType.AIRPORT,
            code='COK',
            district=cls.ekm,
            locality='Nedumbassery',
            latitude=Decimal('10.152000'),
            longitude=Decimal('76.401900'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='CIAL Official',
        )
        cls.hub_trv = TransportHub.objects.create(
            name='Trivandrum International Airport',
            hub_type=TransportHub.HubType.AIRPORT,
            code='TRV',
            district=cls.tvm,
            locality='Chacka',
            latitude=Decimal('8.482100'),
            longitude=Decimal('76.920100'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='AAI / TRV Official',
        )
        cls.hub_cnn = TransportHub.objects.create(
            name='Kannur International Airport',
            hub_type=TransportHub.HubType.AIRPORT,
            code='CNN',
            district=cls.knr,
            locality='Mattannur',
            latitude=Decimal('11.918600'),
            longitude=Decimal('75.547200'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='KIAL Official',
        )
        cls.hub_ers = TransportHub.objects.create(
            name='Ernakulam Junction Railway Station',
            hub_type=TransportHub.HubType.RAILWAY,
            code='ERS',
            district=cls.ekm,
            locality='South Ernakulam',
            latitude=Decimal('9.968500'),
            longitude=Decimal('76.291300'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='Southern Railway',
        )
        cls.hub_ksrtc_ekm = TransportHub.objects.create(
            name='KSRTC Ernakulam Central Bus Stand',
            hub_type=TransportHub.HubType.KSRTC_BUS,
            code='KSRTC-EKM',
            district=cls.ekm,
            locality='Karikkamuri',
            latitude=Decimal('9.969000'),
            longitude=Decimal('76.294000'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='KSRTC Official',
        )
        cls.hub_ksrtc_kalpetta = TransportHub.objects.create(
            name='KSRTC Kalpetta Bus Stand',
            hub_type=TransportHub.HubType.KSRTC_BUS,
            code='KSRTC-KLP',
            district=cls.wyd,
            locality='Kalpetta',
            latitude=Decimal('11.610200'),
            longitude=Decimal('76.083000'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='KSRTC Official',
        )
        cls.hub_water_metro = TransportHub.objects.create(
            name='Fort Kochi Water Metro Terminal',
            hub_type=TransportHub.HubType.WATER_METRO,
            code='WM-FK',
            district=cls.ekm,
            locality='Fort Kochi',
            latitude=Decimal('9.968200'),
            longitude=Decimal('76.244800'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kochi Water Metro',
        )
        cls.hub_pending = TransportHub.objects.create(
            name='Unverified Temporary Pier',
            hub_type=TransportHub.HubType.FERRY_JETTY,
            district=cls.ekm,
            latitude=Decimal('9.950000'),
            longitude=Decimal('76.250000'),
            verification_status=VerificationStatus.PENDING,
            source_name='Community Draft',
        )
        cls.hub_expired = TransportHub.objects.create(
            name='Expired Bus Shelter',
            hub_type=TransportHub.HubType.PRIVATE_BUS,
            district=cls.ekm,
            latitude=Decimal('9.955000'),
            longitude=Decimal('76.260000'),
            verification_status=VerificationStatus.EXPIRED,
            source_name='Old Survey',
        )

        cls.source_ksrtc = TransportDataSource.objects.create(
            name='KSRTC Portal',
            authority_type=TransportDataSource.AuthorityType.STATE_BUS,
            base_url='https://onlineksrtcswift.com/',
            api_available=False,
            provides_live_schedules=False,
        )
        cls.provider_ksrtc = TransportProvider.objects.create(
            name='Kerala State Road Transport Corporation (KSRTC)',
            code='KSRTC',
            provider_type=TransportMode.BUS,
            data_source=cls.source_ksrtc,
            booking_url='https://onlineksrtcswift.com/',
            verification_status=VerificationStatus.VERIFIED,
            source_name='KSRTC Official',
        )
        cls.route_ekm_kalpetta = TransportRoute.objects.create(
            code='KSRTC-EKM-WYD',
            name='Ernakulam to Kalpetta Super Fast Corridor',
            mode=TransportMode.BUS,
            provider=cls.provider_ksrtc,
            origin_hub=cls.hub_ksrtc_ekm,
            destination_hub=cls.hub_ksrtc_kalpetta,
            service_type='Super Fast / Swift',
            distance_km=Decimal('255.00'),
            estimated_duration_min=390,
            booking_url='https://onlineksrtcswift.com/',
            verification_status=VerificationStatus.VERIFIED,
            source_name='KSRTC Official',
        )
        TransportSchedule.objects.create(
            route=cls.route_ekm_kalpetta,
            schedule_label='Check Live KSRTC Schedule',
            departure_time=None,
            arrival_time=None,
            schedule_basis=DataBasisChoices.UNAVAILABLE,
            verification_status=VerificationStatus.VERIFIED,
            source_name='KSRTC Official',
        )
        TransportFare.objects.create(
            route=cls.route_ekm_kalpetta,
            fare_class='Ordinary / Super Fast Reference',
            amount_inr=Decimal('320.00'),
            fare_basis=DataBasisChoices.HISTORICAL_FARE,
            charge_scope=FareScopeChoices.PER_PERSON,
            verification_status=VerificationStatus.VERIFIED,
            source_name='KSRTC Official',
        )

        # Last-mile verified rules: 900 Kandi mandates 4x4; Palakkayam Thattu is standard paved access
        DestinationTransportConnection.objects.create(
            destination=cls.dest_900_kandi,
            hub=cls.hub_ksrtc_kalpetta,
            mode=TransportMode.JEEP,
            last_mile_options='Authorised DTPC / local 4x4 off-road jeep from Kalladi / Meppadi base',
            requires_special_vehicle=True,
            special_vehicle_note='Final forest estate ascent requires authorised 4x4 jeep; private cars stop at base gate.',
            verification_status=VerificationStatus.VERIFIED,
            source_name='Wayanad DTPC / Forest Guidelines',
        )
        DestinationTransportConnection.objects.create(
            destination=cls.dest_palakkayam,
            hub=cls.hub_cnn,
            mode=TransportMode.TAXI,
            last_mile_options='Paved tarred DTPC road open for cars, taxis, and local buses up to entrance.',
            requires_special_vehicle=False,
            special_vehicle_note='',
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kannur DTPC',
        )

    def test_01_hub_coordinate_bounds_validation(self):
        """1. TransportHub rejects coordinates outside supported India bounding box."""
        bad_hub = TransportHub(
            name='Outside India Hub',
            hub_type=TransportHub.HubType.AIRPORT,
            district=self.ekm,
            latitude=Decimal('51.507400'),
            longitude=Decimal('0.127800'),
            source_name='Invalid Test',
        )
        with self.assertRaises(ValidationError):
            bad_hub.full_clean()

    def test_02_nearest_airport_railway_bus_water_metro_finders(self):
        """2-4. Nearest airport, railway, KSRTC bus & Water Metro grouped accurately, skipping Water Metro > 50km."""
        kochi_grouped = find_nearest_hubs_grouped(
            float(self.dest_fort_kochi.latitude),
            float(self.dest_fort_kochi.longitude),
            include_road=False,
        )
        self.assertEqual(kochi_grouped[TransportHub.HubType.AIRPORT][0]['code'], 'COK')
        self.assertEqual(kochi_grouped[TransportHub.HubType.RAILWAY][0]['code'], 'ERS')
        self.assertEqual(kochi_grouped[TransportHub.HubType.KSRTC_BUS][0]['code'], 'KSRTC-EKM')
        self.assertEqual(kochi_grouped[TransportHub.HubType.WATER_METRO][0]['code'], 'WM-FK')

        # Wayanad (> 50km from Kochi Water Metro) must NOT show irrelevant Water Metro terminals
        wayanad_grouped = find_nearest_hubs_grouped(
            float(self.dest_900_kandi.latitude),
            float(self.dest_900_kandi.longitude),
            include_road=False,
        )
        self.assertEqual(wayanad_grouped[TransportHub.HubType.WATER_METRO], [])

    def test_03_unverified_and_expired_hubs_excluded_from_public_search(self):
        """5. Pending & Expired transport hubs are hidden from public APIs unless staff passes status=all."""
        res_public = self.client.get(reverse('transport:api_hubs_search'))
        self.assertEqual(res_public.status_code, 200)
        names = [h['name'] for h in res_public.json()['hubs']]
        self.assertIn('Cochin International Airport', names)
        self.assertNotIn('Unverified Temporary Pier', names)
        self.assertNotIn('Expired Bus Shelter', names)

        # Unauthenticated request with status=all must still hide unverified
        res_anon_all = self.client.get(reverse('transport:api_hubs_search') + '?status=all')
        names_anon = [h['name'] for h in res_anon_all.json()['hubs']]
        self.assertNotIn('Unverified Temporary Pier', names_anon)

        # Staff user with status=all sees pending/expired for audit
        self.client.force_login(self.staff_user)
        res_staff_all = self.client.get(reverse('transport:api_hubs_search') + '?status=all')
        names_staff = [h['name'] for h in res_staff_all.json()['hubs']]
        self.assertIn('Unverified Temporary Pier', names_staff)
        self.assertIn('Expired Bus Shelter', names_staff)

    def test_04_straight_line_vs_road_distance_never_fabricates_multiplier(self):
        """6. When OSRM/Google routing returns fallback/unavailable, road distance stays None (never multiplied)."""
        with patch(
            'transport.services.connectivity.compute_route',
            return_value={'status': 'success', 'is_fallback': True, 'distance_km': 25.0, 'duration_min': 40},
        ):
            road_km, road_min, provider = get_true_road_metrics(9.9658, 76.2421, 10.152, 76.4019)
            self.assertIsNone(road_km)
            self.assertIsNone(road_min)
            self.assertEqual(provider, 'unavailable')

        with patch(
            'transport.services.connectivity.compute_route',
            return_value={'status': 'success', 'is_fallback': False, 'distance_km': 41.2, 'duration_min': 68, 'provider': 'osrm'},
        ):
            road_km, road_min, provider = get_true_road_metrics(9.9658, 76.2421, 10.152, 76.4019)
            self.assertEqual(road_km, 41.2)
            self.assertEqual(road_min, 68)
            self.assertEqual(provider, 'osrm')

    def test_05_last_mile_special_vehicle_truthfulness(self):
        """7. Verified 900 Kandi 4x4 rule shown; Palakkayam Thattu stays paved without invented 4x4 restriction."""
        lm_kandi = resolve_last_mile_guidance(self.dest_900_kandi)
        self.assertTrue(lm_kandi['requires_special_vehicle'])
        self.assertIn('4x4', lm_kandi['advisories'][0]['special_vehicle_note'])

        lm_palakkayam = resolve_last_mile_guidance(self.dest_palakkayam)
        self.assertFalse(lm_palakkayam['requires_special_vehicle'])
        self.assertEqual(lm_palakkayam['advisories'][0]['special_vehicle_note'], '')

    def test_06_smart_search_multimodal_and_unavailable_live_notice(self):
        """8-10. Transport search, multimodal planner, and unavailable live data notice work cleanly."""
        res_search = self.client.get(reverse('transport:search'), {
            'origin': 'Ernakulam',
            'destination': 'Wayanad',
            'mode': TransportMode.BUS,
            'travellers': 2,
        })
        self.assertEqual(res_search.status_code, 200)
        self.assertContains(res_search, 'Ernakulam to Kalpetta Super Fast Corridor')
        self.assertContains(res_search, LIVE_UNAVAILABLE_MSG)

        with patch(
            'transport.services.connectivity.compute_route',
            return_value={'status': 'success', 'is_fallback': False, 'distance_km': 32.0, 'duration_min': 55, 'provider': 'osrm'},
        ):
            res_plan = self.client.get(reverse('transport:api_multimodal_plan'), {
                'origin': 'Ernakulam',
                'destination_id': self.dest_fort_kochi.id,
                'travellers': 3,
            })
        self.assertEqual(res_plan.status_code, 200)
        self.assertEqual(res_plan.json()['status'], 'success')

    def test_07_fare_estimate_scope_and_missing_fare_transparency(self):
        """11. PER_PERSON, PER_VEHICLE, UNSPECIFIED, and blank live fare work transparently."""
        res_pp = self.client.get(reverse('transport:api_fare_estimate'), {'fare': '250', 'scope': 'PER_PERSON', 'travellers': 4})
        self.assertEqual(res_pp.json()['group_total'], 1000.0)
        self.assertEqual(res_pp.json()['per_person'], 250.0)

        res_pv = self.client.get(reverse('transport:api_fare_estimate'), {'fare': '1200', 'scope': 'PER_VEHICLE', 'travellers': 4})
        self.assertEqual(res_pv.json()['group_total'], 1200.0)
        self.assertEqual(res_pv.json()['per_person'], 300.0)

        res_unspec = self.client.get(reverse('transport:api_fare_estimate'), {'fare': '500', 'scope': 'UNSPECIFIED', 'travellers': 3})
        self.assertIsNone(res_unspec.json()['group_total'])

        res_blank = self.client.get(reverse('transport:api_fare_estimate'), {'travellers': 2})
        self.assertFalse(res_blank.json()['fare_available'])
        self.assertEqual(res_blank.json()['message'], LIVE_UNAVAILABLE_MSG)

    def test_08_interactive_map_and_how_to_reach_views(self):
        """12 & 15. Interactive map renders transport hub filters; How to Reach + Destination Detail render cleanly."""
        res_map = self.client.get(reverse('destinations:kerala_map'))
        self.assertEqual(res_map.status_code, 200)
        self.assertContains(res_map, 'hub-type-check')
        self.assertContains(res_map, 'Cochin International Airport')

        res_detail = self.client.get(reverse('destinations:destination_detail', args=[self.ekm.slug, self.dest_fort_kochi.slug]))
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, 'How to Reach This Destination')
        self.assertContains(res_detail, 'Fort Kochi Water Metro Terminal')

        res_how = self.client.get(reverse('transport:how_to_reach', args=[self.dest_900_kandi.id]))
        self.assertEqual(res_how.status_code, 200)
        self.assertContains(res_how, '900 Kandi')

    def test_09_trip_starting_hub_segments_expenses_and_pdf(self):
        """13. SavedTrip starting_transport_hub + TripTransportSegment updates expenses + exports in PDF."""
        trip = SavedTrip.objects.create(
            user=self.user,
            title='Multi-Modal Wayanad Run',
            starting_location_name='COK Airport',
            starting_transport_hub=self.hub_cok,
            starting_latitude=self.hub_cok.latitude,
            starting_longitude=self.hub_cok.longitude,
            number_of_travellers=3,
            total_distance_km=Decimal('250.00'),
        )
        self.client.force_login(self.user)
        url_seg = reverse('transport:api_trip_segments', args=[trip.id])

        # Add PER_PERSON bus leg (320 * 3 = 960)
        r1 = self.client.post(
            url_seg,
            data=json.dumps({
                'mode': TransportMode.BUS,
                'origin_label': 'KSRTC Ernakulam',
                'destination_label': 'KSRTC Kalpetta',
                'fare_amount': '320.00',
                'fare_basis': DataBasisChoices.HISTORICAL_FARE,
                'charge_scope': FareScopeChoices.PER_PERSON,
            }),
            content_type='application/json',
        )
        self.assertEqual(r1.status_code, 200)

        # Add PER_VEHICLE jeep leg (1500 group total) + unavailable auto leg
        r2 = self.client.post(
            url_seg,
            data=json.dumps({
                'mode': TransportMode.JEEP,
                'origin_label': 'Meppadi Base',
                'destination_label': '900 Kandi Top',
                'fare_amount': '1500.00',
                'fare_basis': DataBasisChoices.USER_ENTERED,
                'charge_scope': FareScopeChoices.PER_VEHICLE,
            }),
            content_type='application/json',
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()['summary']['total_group_transport_cost'], '2460.00')

        expenses = calculate_trip_expenses(trip)
        self.assertEqual(expenses['transport_cost'], Decimal('2460.00'))

        pdf_bytes = generate_trip_pdf_bytes(trip, expenses)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))

        res_calc = self.client.get(reverse('transport:expense_calculator') + f'?trip_id={trip.id}')
        self.assertEqual(res_calc.status_code, 200)
        self.assertContains(res_calc, '2460.00')

        # Other user cannot inspect/mutate trip segments
        self.client.force_login(self.other_user)
        r_forbidden = self.client.get(url_seg)
        self.assertEqual(r_forbidden.status_code, 404)

    def test_10_admin_transport_manager_and_audit_history(self):
        """14 & 16. Staff-only Admin Transport Manager logs TransportVerificationHistory & enforces auth."""
        admin_url = reverse('transport:admin_manager')
        self.client.logout()
        self.assertEqual(self.client.get(admin_url).status_code, 302)

        self.client.force_login(self.staff_user)
        self.assertEqual(self.client.get(admin_url).status_code, 200)

        r_post = self.client.post(admin_url, {
            'action': 'update_hub',
            'hub_id': self.hub_pending.id,
            'latitude': '9.951100',
            'longitude': '76.251200',
            'verification_status': VerificationStatus.VERIFIED,
            'source_name': 'SWTD Verified Pier Survey',
            'contact_info': '0484-2351234',
            'change_note': 'Approved jetty coordinates',
        })
        self.assertEqual(r_post.status_code, 302)
        self.hub_pending.refresh_from_db()
        self.assertEqual(self.hub_pending.verification_status, VerificationStatus.VERIFIED)
        self.assertTrue(
            TransportVerificationHistory.objects.filter(entity_type='HUB', entity_id=self.hub_pending.id).exists()
        )
        self.assertEqual(
            self.client.get(reverse('transport:api_nearest_hubs')).status_code, 400
        )

    def test_11_seed_command_covers_all_14_kerala_districts(self):
        """1 & 16. Seed command covers all 4 airports, Water Metro, and all 14 districts cleanly on fresh DB."""
        all_names = [
            'Thiruvananthapuram', 'Kollam', 'Pathanamthitta', 'Alappuzha', 'Kottayam',
            'Idukki', 'Ernakulam', 'Thrissur', 'Palakkad', 'Malappuram',
            'Kozhikode', 'Wayanad', 'Kannur', 'Kasaragod',
        ]
        for idx, dname in enumerate(all_names):
            District.objects.get_or_create(
                slug=dname.lower(),
                defaults={
                    'name': dname,
                    'headquarters': dname,
                    'description': f'{dname} district of Kerala.',
                    'latitude': Decimal(f'{8.5 + idx * 0.25:.6f}'),
                    'longitude': Decimal('76.300000'),
                },
            )
        call_command('seed_kerala_transport')
        airports = TransportHub.objects.filter(hub_type=TransportHub.HubType.AIRPORT).values_list('code', flat=True)
        for code in ('COK', 'TRV', 'CCJ', 'CNN'):
            self.assertIn(code, airports)
        covered_districts = TransportHub.objects.values_list('district__name', flat=True).distinct()
        self.assertEqual(len(set(covered_districts)), 14)
