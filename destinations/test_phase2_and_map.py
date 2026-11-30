import datetime
import json
from decimal import Decimal
from unittest.mock import MagicMock, patch
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from core.models import VerificationStatus
from destinations.models import (
    Category,
    CoordinateAuditLog,
    Destination,
    DestinationEntryFee,
    DestinationOperatingSchedule,
    DestinationPermit,
    District,
    FavoriteDestination,
    MapApiCache,
    SavedTrip,
    SavedTripStop,
    TransportHub,
    TripShare,
)
from destinations.services.itinerary import (
    calculate_trip_expenses,
    evaluate_schedule_warnings,
    generate_smart_itinerary,
    recalculate_trip_from_stops,
)
from destinations.services.routing import compute_route


class Phase2TripPlannerAndMapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user1 = User.objects.create_user(username='tourist1', email='tourist1@example.com', password='SafePass123!')
        cls.user2 = User.objects.create_user(username='tourist2', email='tourist2@example.com', password='SafePass123!')
        cls.staff = User.objects.create_user(username='staff_gis', email='staff@example.com', password='SafePass123!', is_staff=True)

        cls.ernakulam = District.objects.create(
            name='Ernakulam', slug='ernakulam', headquarters='Kakkanad',
            description='Kochi metro region', latitude=Decimal('9.981600'), longitude=Decimal('76.299900'),
            source_name='Govt of Kerala', verification_status=VerificationStatus.VERIFIED,
        )
        cls.idukki = District.objects.create(
            name='Idukki', slug='idukki', headquarters='Painavu',
            description='Western Ghats highlands', latitude=Decimal('9.849700'), longitude=Decimal('76.968200'),
            source_name='Govt of Kerala', verification_status=VerificationStatus.VERIFIED,
        )
        cls.wayanad = District.objects.create(
            name='Wayanad', slug='wayanad', headquarters='Kalpetta',
            description='Wayanad hills', latitude=Decimal('11.610300'), longitude=Decimal('76.082500'),
            source_name='Govt of Kerala', verification_status=VerificationStatus.VERIFIED,
        )

        cls.cat_hill = Category.objects.create(name='Hill Stations and Nature', slug='hill-stations-and-nature')
        cls.cat_hist = Category.objects.create(name='Historical Places and Museums', slug='historical-places-and-museums')
        cls.cat_wild = Category.objects.create(name='Wildlife and Ecotourism', slug='wildlife-and-ecotourism')

        cls.d_kochi = Destination.objects.create(
            name='Fort Kochi Heritage Zone', slug='fort-kochi', district=cls.ernakulam, category=cls.cat_hist,
            short_description='Historic seaside town', detailed_description='Heritage walk',
            village_locality='Fort Kochi', latitude=Decimal('9.965800'), longitude=Decimal('76.242100'),
            entry_fee='Free', opening_hours='Open All Hours', source_name='Kerala Tourism',
            verification_status=VerificationStatus.VERIFIED, last_verified_date=datetime.date(2026, 11, 20),
        )
        cls.d_munnar = Destination.objects.create(
            name='Eravikulam National Park', slug='eravikulam-np', district=cls.idukki, category=cls.cat_wild,
            short_description='Nilgiri tahr reserve', detailed_description='Rajamalai reserve',
            village_locality='Munnar', latitude=Decimal('10.197200'), longitude=Decimal('77.054400'),
            entry_fee='₹200 Adults / ₹150 Child', opening_hours='7:30 AM - 4:00 PM',
            permit_requirements='Online slot & Kerala Forest Dept entry pass required',
            source_name='Kerala Forest Dept', verification_status=VerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 11, 20),
        )
        cls.d_mattupetty = Destination.objects.create(
            name='Mattupetty Dam & Lake', slug='mattupetty-dam', district=cls.idukki, category=cls.cat_hill,
            short_description='Scenic reservoir', detailed_description='DTPC boating reservoir',
            village_locality='Munnar', latitude=Decimal('10.106600'), longitude=Decimal('77.123700'),
            entry_fee='Approx. ₹50 entry', opening_hours='9:30 AM - 5:00 PM',
            source_name='DTPC Idukki', verification_status=VerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 11, 20),
        )
        cls.d_edakkal = Destination.objects.create(
            name='Edakkal Caves (Ambukuthi Mala)', slug='edakkal-caves', district=cls.wayanad, category=cls.cat_hist,
            short_description='Prehistoric rock carvings', detailed_description='Ambukuthi hills cave',
            village_locality='Sulthan Bathery', latitude=Decimal('11.626700'), longitude=cls.wayanad.longitude,
            entry_fee='₹50 Adults', opening_hours='8:30 AM - 4:00 PM', weekly_closing_day='Closed on Mondays',
            permit_requirements='Daily visitor cap permit at gate counter',
            source_name='Kerala Tourism', verification_status=VerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 11, 20),
        )
        cls.d_pending = Destination.objects.create(
            name='Pending Forest Trail', slug='pending-forest-trail', district=cls.wayanad, category=cls.cat_wild,
            short_description='Awaiting review', detailed_description='Pending site',
            village_locality='Meppadi', latitude=Decimal('11.550000'), longitude=Decimal('76.130000'),
            source_name='Forest Portal', verification_status=VerificationStatus.PENDING,
        )

        # Attach structured schedules, permits, and fees
        DestinationOperatingSchedule.objects.create(
            destination=cls.d_munnar, opening_time=datetime.time(7, 30), closing_time=datetime.time(16, 0),
            last_entry_time=datetime.time(15, 0), recommended_duration_min=150, is_verified=True,
        )
        DestinationOperatingSchedule.objects.create(
            destination=cls.d_edakkal, opening_time=datetime.time(8, 30), closing_time=datetime.time(16, 0),
            last_entry_time=datetime.time(15, 30), weekly_closed_days='MON', recommended_duration_min=120, is_verified=True,
        )
        DestinationPermit.objects.create(
            destination=cls.d_munnar, permit_required=DestinationPermit.RequirementStatus.YES,
            permit_name='Eravikulam Online Slot', issuing_authority='Kerala Forest Department',
            requires_advance_booking=True, permit_fee=Decimal('25.00'), fee_status=DestinationPermit.FeeStatus.CONFIRMED,
        )
        DestinationEntryFee.objects.create(
            destination=cls.d_munnar, adult_fee=Decimal('200.00'), fee_status=DestinationEntryFee.FeeStatus.CONFIRMED,
        )
        DestinationEntryFee.objects.create(
            destination=cls.d_mattupetty, adult_fee=Decimal('50.00'), fee_status=DestinationEntryFee.FeeStatus.ESTIMATED,
        )
        DestinationEntryFee.objects.create(
            destination=cls.d_kochi, adult_fee=Decimal('0.00'), fee_status=DestinationEntryFee.FeeStatus.CONFIRMED,
        )
        cls.hub_ekm = TransportHub.objects.create(
            name='Ernakulam Junction Railway Station', district=cls.ernakulam, hub_type=TransportHub.HubType.RAILWAY,
            code='ERS', latitude=Decimal('9.969800'), longitude=Decimal('76.291200'),
            verification_status=VerificationStatus.VERIFIED, source_name='Indian Railways',
        )

    def test_01_saved_trip_constraints_and_validation(self):
        # End date earlier than start date fails validation
        bad_trip = SavedTrip(
            user=self.user1, title='Bad Dates', start_date=datetime.date(2026, 12, 10),
            end_date=datetime.date(2026, 12, 8), number_of_travellers=2, total_budget=Decimal('5000.00'),
        )
        with self.assertRaises(ValidationError):
            bad_trip.full_clean()

        # Negative budget or zero travellers fails validation
        bad_trav = SavedTrip(user=self.user1, title='Zero Pax', number_of_travellers=0)
        with self.assertRaises(ValidationError):
            bad_trav.full_clean()

        bad_budget = SavedTrip(user=self.user1, title='Negative Budget', total_budget=Decimal('-100'))
        with self.assertRaises(ValidationError):
            bad_budget.full_clean()

        # Duplicate destination in same trip violates DB constraint
        t = SavedTrip.objects.create(user=self.user1, title='Unique Stop Test', number_of_travellers=2)
        SavedTripStop.objects.create(trip=t, destination=self.d_kochi, stop_order=1, day_number=1, day_stop_order=1)
        with self.assertRaises(IntegrityError):
            SavedTripStop.objects.create(trip=t, destination=self.d_kochi, stop_order=2, day_number=1, day_stop_order=2)

    @patch('destinations.services.routing.urllib.request.urlopen')
    def test_02_itinerary_generation_closure_alerts_and_manual_editing(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError('Offline test environment')

        # 2026-12-07 is a Monday -> Edakkal Caves is closed on Mondays!
        trip = SavedTrip.objects.create(
            user=self.user1, title='Munnar & Wayanad Check', starting_location_name='Kochi (Ernakulam)',
            start_date=datetime.date(2026, 12, 7), end_date=datetime.date(2026, 12, 9),
            number_of_travellers=2, total_budget=Decimal('15000.00'),
        )
        # Ensure pending site is excluded by default unless include_unverified=True
        res = generate_smart_itinerary(trip, [self.d_kochi, self.d_munnar, self.d_edakkal, self.d_pending], optimize=True)
        self.assertEqual(res['scheduled_count'], 3)
        self.assertIn('Pending Forest Trail', res['skipped_unverified'])

        # Direct schedule alert checks
        monday_warns = evaluate_schedule_warnings(self.d_edakkal, visit_date=datetime.date(2026, 12, 7))
        self.assertTrue(any('Monday' in w for w in monday_warns))

        late_warns = evaluate_schedule_warnings(self.d_munnar, visit_date=datetime.date(2026, 12, 8), arrival_time=datetime.time(15, 30))
        self.assertTrue(any('last entry' in w.lower() for w in late_warns))

        unverified_sched_warns = evaluate_schedule_warnings(self.d_mattupetty, visit_date=datetime.date(2026, 12, 8))
        self.assertTrue(any('Operating schedule not verified' in w for w in unverified_sched_warns))

        # Test manual edit endpoint (move stop + remove stop) via HTTP POST as owner vs non-owner
        client = Client()
        client.force_login(self.user2)
        stop = trip.stops.first()
        r_forbid = client.post(reverse('destinations:trip_mutate', args=[trip.id]), {'action': 'remove_stop', 'stop_id': stop.id})
        self.assertEqual(r_forbid.status_code, 404)

        client.force_login(self.user1)
        moved_dest_id = stop.destination_id
        r_move = client.post(reverse('destinations:trip_mutate', args=[trip.id]), {'action': 'move_day', 'stop_id': stop.id, 'target_day': 2})
        self.assertEqual(r_move.status_code, 302)
        self.assertEqual(SavedTripStop.objects.get(trip=trip, destination_id=moved_dest_id).day_number, 2)

    @patch('destinations.services.routing.urllib.request.urlopen')
    def test_03_osrm_caching_and_fallback_and_invalid_coords(self, mock_urlopen):
        # Invalid coordinates outside Kerala return error cleanly
        bad = compute_route([(9.96, 76.24), (48.85, 2.35)], profile='driving')
        self.assertEqual(bad['status'], 'error')

        # Valid mocked OSRM response gets cached in MapApiCache
        fake_resp = MagicMock()
        fake_resp.status = 200
        fake_resp.read.return_value = json.dumps({
            'code': 'Ok',
            'routes': [{
                'distance': 125400,
                'duration': 10800,
                'geometry': {'type': 'LineString', 'coordinates': [[76.24, 9.96], [77.05, 10.19]]},
                'legs': [{'distance': 125400, 'duration': 10800, 'steps': []}],
            }],
        }).encode('utf-8')
        mock_urlopen.return_value.__enter__.return_value = fake_resp

        MapApiCache.objects.all().delete()
        r1 = compute_route([(9.9658, 76.2421), (10.1972, 77.0544)], profile='driving')
        self.assertEqual(r1['status'], 'success')
        self.assertFalse(r1['is_fallback'])
        self.assertFalse(r1['cached'])
        self.assertEqual(r1['distance_km'], 125.4)

        r2 = compute_route([(9.9658, 76.2421), (10.1972, 77.0544)], profile='driving')
        self.assertTrue(r2['cached'])
        self.assertEqual(mock_urlopen.call_count, 1)

        # Service unavailable triggers graceful Haversine fallback
        mock_urlopen.side_effect = RuntimeError('OSRM 503')
        r_fb = compute_route([(9.9658, 76.2421), (10.1066, 77.1237)], profile='driving', use_cache=False)
        self.assertEqual(r_fb['status'], 'success')
        self.assertTrue(r_fb['is_fallback'])

    @patch('destinations.services.routing.urllib.request.urlopen')
    def test_04_permits_expenses_pdf_and_share_links(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError('Offline test')
        trip = SavedTrip.objects.create(
            user=self.user1, title='Eravikulam Cost Check', starting_location_name='Kochi (Ernakulam)',
            start_date=datetime.date(2026, 12, 10), end_date=datetime.date(2026, 12, 11),
            number_of_travellers=2, total_budget=Decimal('300.00'),  # Intentionally low to verify exceeded flag
        )
        generate_smart_itinerary(trip, [self.d_munnar, self.d_mattupetty, self.d_kochi], optimize=True)
        expenses = calculate_trip_expenses(trip)
        # Confirmed = 200*2 + 0*2 = 400; Estimated = 50*2 = 100; Permit = 25*2 = 50
        self.assertEqual(expenses['confirmed_entry_total'], Decimal('400.00'))
        self.assertEqual(expenses['estimated_entry_total'], Decimal('100.00'))
        self.assertEqual(expenses['permit_charges_known'], Decimal('50.00'))
        self.assertTrue(expenses['budget_exceeded'])

        client = Client()
        client.force_login(self.user1)

        # Print view & PDF generation
        res_print = client.get(reverse('destinations:trip_print', args=[trip.id]))
        self.assertEqual(res_print.status_code, 200)
        res_pdf = client.get(reverse('destinations:trip_pdf', args=[trip.id]))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF-'))

        # Ownership check: user2 cannot view user1's trip PDF or detail
        client.force_login(self.user2)
        self.assertEqual(client.get(reverse('destinations:trip_detail', args=[trip.id])).status_code, 404)
        self.assertEqual(client.get(reverse('destinations:trip_pdf', args=[trip.id])).status_code, 404)

        # Create share link & verify public access hides email
        client.force_login(self.user1)
        client.post(reverse('destinations:trip_share_manage', args=[trip.id]), {'action': 'create', 'expiry_days': '7'})
        share_obj = TripShare.objects.get(trip=trip)

        anon = Client()
        pub = anon.get(reverse('destinations:trip_share_public', args=[share_obj.token]))
        self.assertEqual(pub.status_code, 200)
        self.assertContains(pub, trip.title)
        self.assertNotContains(pub, 'tourist1@example.com')

        # Expired token blocked (404)
        share_obj.expires_at = timezone.now() - datetime.timedelta(minutes=5)
        share_obj.save()
        self.assertEqual(anon.get(reverse('destinations:trip_share_public', args=[share_obj.token])).status_code, 404)

        # Revoked token blocked (404)
        share_obj.expires_at = None
        share_obj.revoked_at = timezone.now()
        share_obj.is_active = False
        share_obj.save()
        self.assertEqual(anon.get(reverse('destinations:trip_share_public', args=[share_obj.token])).status_code, 404)

    @override_settings(GOOGLE_MAPS_BROWSER_KEY='TEST_PUBLIC_BROWSER_KEY', GOOGLE_MAPS_SERVER_KEY='SECRET_SERVER_KEY_NEVER_EXPOSE')
    def test_05_map_security_verification_filter_hubs_and_admin_audit(self):
        client = Client()
        res_map = client.get(reverse('destinations:kerala_map'))
        self.assertEqual(res_map.status_code, 200)
        self.assertContains(res_map, 'TEST_PUBLIC_BROWSER_KEY')
        self.assertNotContains(res_map, 'SECRET_SERVER_KEY_NEVER_EXPOSE')

        # Verification status filters + smart search strictly verified
        res_ver = client.get(reverse('destinations:api_destinations_list'), {'status': 'verified'}).json()
        names_ver = [d['name'] for d in res_ver['destinations']]
        self.assertIn('Fort Kochi Heritage Zone', names_ver)
        self.assertNotIn('Pending Forest Trail', names_ver)

        res_smart = client.get(reverse('destinations:api_smart_search'), {'q': 'Forest'}).json()
        self.assertFalse(any(r['name'] == 'Pending Forest Trail' for r in res_smart['results']))

        res_pend = client.get(reverse('destinations:api_destinations_list'), {'status': 'pending'}).json()
        self.assertEqual([d['name'] for d in res_pend['destinations']], ['Pending Forest Trail'])

        # Transport hubs API
        res_hub = client.get(reverse('destinations:api_nearest_transport_hubs'), {'lat': '9.9658', 'lng': '76.2421'}).json()
        self.assertEqual(res_hub['status'], 'success')
        self.assertEqual(res_hub['hubs'][0]['name'], 'Ernakulam Junction Railway Station')

        # Toggle favourite requires login, then succeeds
        self.assertEqual(
            client.post(reverse('destinations:api_toggle_favorite'), json.dumps({'destination_id': self.d_kochi.id}), content_type='application/json').status_code,
            401,
        )
        client.force_login(self.user1)
        r_fav = client.post(reverse('destinations:api_toggle_favorite'), json.dumps({'destination_id': self.d_kochi.id}), content_type='application/json').json()
        self.assertTrue(r_fav['is_favorite'])
        self.assertTrue(FavoriteDestination.objects.filter(user=self.user1, destination=self.d_kochi).exists())

        # Admin map manager blocks non-staff user and audits staff GPS changes without auto-verifying PENDING records
        self.assertNotEqual(client.get(reverse('destinations:admin_map_manager')).status_code, 200)
        client.force_login(self.staff)
        self.assertEqual(client.get(reverse('destinations:admin_map_manager')).status_code, 200)

        upd = client.post(
            reverse('destinations:admin_update_coords'),
            json.dumps({
                'destination_id': self.d_pending.id,
                'latitude': 11.552200,
                'longitude': 76.133300,
                'reason': 'Verified gate entrance GPS offset via survey',
                'coordinate_source': 'GIS Staff Check',
            }),
            content_type='application/json',
        )
        self.assertEqual(upd.status_code, 200)
        self.d_pending.refresh_from_db()
        self.assertEqual(self.d_pending.verification_status, VerificationStatus.PENDING)  # Never auto-verified!
        self.assertEqual(CoordinateAuditLog.objects.filter(destination=self.d_pending).count(), 1)

    @override_settings(GOOGLE_MAPS_SERVER_KEY='SECRET_GOOGLE_SERVER_KEY')
    @patch('urllib.request.urlopen')
    def test_06_google_routes_nearby_discovery_and_trip_clone(self, mock_urlopen):
        def fake_urlopen(req, timeout=5.0):
            url = req.full_url if hasattr(req, 'full_url') else str(req)
            resp = MagicMock()
            resp.status = 200
            if 'routes.googleapis.com' in url:
                payload = {
                    'routes': [{
                        'distanceMeters': 132000,
                        'duration': '11400s',
                        'polyline': {'encodedPolyline': ''},
                        'legs': [{'distanceMeters': 132000, 'duration': '11400s', 'steps': []}],
                    }]
                }
            elif 'places.googleapis.com' in url:
                payload = {
                    'places': [{
                        'displayName': {'text': 'Ernakulam General Hospital'},
                        'formattedAddress': 'Marine Drive, Kochi',
                        'location': {'latitude': 9.9720, 'longitude': 76.2780},
                    }]
                }
            else:
                payload = {}
            resp.read.return_value = json.dumps(payload).encode('utf-8')
            cm = MagicMock()
            cm.__enter__.return_value = resp
            return cm

        mock_urlopen.side_effect = fake_urlopen

        MapApiCache.objects.all().delete()
        gr = compute_route([(9.9658, 76.2421), (10.1972, 77.0544)], profile='driving')
        self.assertEqual(gr['provider'], 'google_routes')
        self.assertTrue(gr['traffic_aware'])
        self.assertEqual(gr['distance_km'], 132.0)

        before_count = Destination.objects.count()
        client = Client()
        poi = client.get(reverse('destinations:api_nearby_places'), {'lat': '9.9658', 'lng': '76.2421', 'type': 'hospitals'}).json()
        self.assertEqual(poi['source'], 'google_places')
        self.assertFalse(poi['results'][0]['is_db_verified'])
        self.assertEqual(Destination.objects.count(), before_count)

        # Verify trip clone & Bekal Wednesday-closure schedule warning evaluation
        d_bekal = Destination.objects.create(
            name='Bekal Hole Aqua Park', slug='bekal-aqua-park', district=self.ernakulam, category=self.cat_hist,
            short_description='Water park', latitude=Decimal('12.390000'), longitude=Decimal('75.030000'),
            source_name='DTPC Kasaragod', verification_status=VerificationStatus.VERIFIED,
        )
        DestinationOperatingSchedule.objects.create(
            destination=d_bekal, opening_time=datetime.time(10, 0), closing_time=datetime.time(18, 0),
            weekly_closed_days='WED', is_verified=True,
        )
        # 2026-12-09 is a Wednesday
        wed_warns = evaluate_schedule_warnings(d_bekal, visit_date=datetime.date(2026, 12, 9))
        self.assertTrue(any('Wednesday' in w for w in wed_warns))

        t_orig = SavedTrip.objects.create(user=self.user1, title='Original Plan', number_of_travellers=2)
        SavedTripStop.objects.create(trip=t_orig, destination=self.d_kochi, stop_order=1, day_number=1, day_stop_order=1)
        client.force_login(self.user1)
        res_clone = client.post(reverse('destinations:trip_clone', args=[t_orig.id]))
        self.assertEqual(res_clone.status_code, 302)
        self.assertTrue(SavedTrip.objects.filter(user=self.user1, title='Original Plan (Copy)').exists())
