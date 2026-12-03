import json
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import AdminRoleScope
from core.models import VerificationStatus
from destinations.models import Category, City, Country, Destination, District, SavedTrip, StateOrUT, TransportHub
from destinations.services.itinerary import generate_smart_itinerary
from destinations.trip_views import _build_trip_map_payload
from passport.models import PassportBadge, PassportProfileSetting, TouristStamp, UserPassportBadge
from recommendations.services.recommender import RecommendationService

User = get_user_model()


class AllIndiaNationalExpansionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_india_geography')
        cls.kerala = StateOrUT.objects.get(code='KL')
        cls.cat_beach, _ = Category.objects.get_or_create(slug='beaches-and-coastal', defaults={'name': 'Beaches & Coastal'})
        cls.cat_hill, _ = Category.objects.get_or_create(slug='hill-stations-and-nature', defaults={'name': 'Hill Stations'})

        cls.ekm, _ = District.objects.get_or_create(
            state=cls.kerala, name='Ernakulam',
            defaults={'slug': 'ernakulam', 'headquarters': 'Kakkanad', 'description': 'Kochi metro hub.',
                      'latitude': Decimal('9.981600'), 'longitude': Decimal('76.299900'), 'source_name': 'Govt of Kerala'}
        )
        cls.kochi_dest = Destination.objects.create(
            name='Fort Kochi Chinese Fishing Nets Test',
            slug='fort-kochi-national-test',
            country=cls.kerala.country,
            state=cls.kerala,
            district=cls.ekm,
            category=cls.cat_beach,
            latitude=Decimal('9.968500'),
            longitude=Decimal('76.242800'),
            short_description='Historic cantilevered fishing nets.',
            detailed_description='Iconic Kochi waterfront cultural site.',
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kerala Tourism Official',
        )
        cls.tourist = User.objects.create_user(
            username='india_explorer', email='explorer@example.com', password='IndiaTravel!2026'
        )
        cls.tn_state = StateOrUT.objects.get(code='TN')
        cls.tn_admin = User.objects.create_user(
            username='tn_state_admin', email='tnadmin@example.com', password='StateAdmin!2026', is_staff=True
        )
        AdminRoleScope.objects.create(
            user=cls.tn_admin, role_level=AdminRoleScope.RoleLevel.STATE_ADMIN, assigned_state=cls.tn_state
        )

    def setUp(self):
        self.client = Client()

    def test_01_all_28_states_8_uts_and_kerala_preserved(self):
        self.assertTrue(Country.objects.filter(iso_code='IN').exists())
        self.assertEqual(StateOrUT.objects.filter(region_type='STATE').count(), 28)
        self.assertEqual(StateOrUT.objects.filter(region_type='UT').count(), 8)
        self.assertEqual(StateOrUT.objects.count(), 36)

        # Cross-state same district names must be allowed under distinct states
        hp = StateOrUT.objects.get(code='HP')
        cg = StateOrUT.objects.get(code='CG')
        d_hp = District.objects.create(
            state=hp, name='Bilaspur', slug='bilaspur-hp', headquarters='Bilaspur',
            description='HP district.', latitude=Decimal('31.330000'), longitude=Decimal('76.750000'),
            source_name='Govt of HP',
        )
        d_cg = District.objects.create(
            state=cg, name='Bilaspur', slug='bilaspur-cg', headquarters='Bilaspur',
            description='CG district.', latitude=Decimal('22.079700'), longitude=Decimal('82.140900'),
            source_name='Govt of CG',
        )
        self.assertNotEqual(d_hp.id, d_cg.id)

        # India bounds accept Ladakh/Andaman hubs while rejecting outside-India coordinates
        leh_dist = District.objects.filter(state__code='LA').first()
        hub_ok = TransportHub(
            name='Leh Bus Stand Test', district=leh_dist, hub_type=TransportHub.HubType.KSRTC_BUS,
            latitude=Decimal('34.152586'), longitude=Decimal('77.577054'), source_name='UT Ladakh'
        )
        hub_ok.full_clean()

        hub_bad = TransportHub(
            name='Invalid Out of India', district=leh_dist, hub_type=TransportHub.HubType.KSRTC_BUS,
            latitude=Decimal('51.507400'), longitude=Decimal('0.127800'), source_name='Invalid'
        )
        with self.assertRaises(ValidationError):
            hub_bad.full_clean()

    def test_02_national_pages_search_and_maps(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        res_states = self.client.get(reverse('destinations:states_list'))
        self.assertEqual(res_states.status_code, 200)
        self.assertContains(res_states, 'Kerala')
        self.assertContains(res_states, 'Ladakh')

        res_tn = self.client.get(reverse('destinations:state_detail', args=['tamil-nadu']))
        self.assertEqual(res_tn.status_code, 200)
        self.assertContains(res_tn, 'Tamil Nadu')

        res_search = self.client.get(reverse('destinations:india_search') + '?state=karnataka')
        self.assertEqual(res_search.status_code, 200)
        self.assertContains(res_search, 'Mysore Palace')

        res_map_kl = self.client.get(reverse('destinations:kerala_map'))
        self.assertEqual(res_map_kl.status_code, 200)
        res_map_in = self.client.get(reverse('destinations:india_map'))
        self.assertEqual(res_map_in.status_code, 200)
        self.assertContains(res_map_in, "initialMapScope = 'india'")

        res_api = self.client.get(reverse('destinations:api_destinations_list') + '?state=uttar-pradesh')
        self.assertEqual(res_api.status_code, 200)
        names = [d['name'] for d in res_api.json()['destinations']]
        self.assertTrue(any('Taj Mahal' in n for n in names))

    def test_03_multi_state_trip_planner_kochi_to_bengaluru(self):
        coimbatore = Destination.objects.filter(district__state__code='TN', district__name='Coimbatore').first()
        ooty = Destination.objects.filter(district__state__code='TN', district__name='The Nilgiris').first()
        mysuru = Destination.objects.filter(district__state__code='KA', district__name='Mysuru').first()
        bengaluru = Destination.objects.filter(district__state__code='KA', district__name='Bengaluru Urban').first()

        import datetime
        trip = SavedTrip.objects.create(
            user=self.tourist,
            title='Kochi to Bengaluru Cross-State Tour',
            start_date=datetime.date(2026, 12, 10),
            end_date=datetime.date(2026, 12, 14),
            starting_location_name='Kochi',
            starting_latitude=Decimal('9.931200'),
            starting_longitude=Decimal('76.267300'),
        )
        res = generate_smart_itinerary(trip, [self.kochi_dest, coimbatore, ooty, mysuru, bengaluru], optimize=False)
        self.assertEqual(res['scheduled_count'], 5)

        payload = _build_trip_map_payload(trip)
        self.assertTrue(payload['is_multi_state'])
        self.assertEqual(set(payload['states_crossed']), {'Kerala', 'Tamil Nadu', 'Karnataka'})

        self.client.force_login(self.tourist)
        self.assertEqual(self.client.get(reverse('destinations:trip_detail', args=[trip.id])).status_code, 200)
        res_pdf = self.client.get(reverse('destinations:trip_pdf', args=[trip.id]))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertTrue(res_pdf.content.startswith(b'%PDF'))

    def test_04_national_ai_recommendations_and_state_filtering(self):
        reco = RecommendationService.get_recommendations(
            user=self.tourist,
            override_params={'preferred_state': 'karnataka', 'starting_location_name': 'Bengaluru'},
            use_cache=False,
        )
        self.assertGreater(len(reco['top_recommendations']), 0)
        self.assertTrue(all(item['state_slug'] == 'karnataka' for item in reco['top_recommendations']))
        self.assertGreater(len(reco['recommended_states']), 0)

    def test_05_digital_tourism_passport_stamps_badges_and_leaderboard(self):
        self.client.force_login(self.tourist)
        checkin_url = reverse('passport:api_checkin')

        # GPS proximity verified check-in at Kochi (within 15 km -> +50 pts)
        r1 = self.client.post(
            checkin_url,
            data=json.dumps({
                'destination_id': self.kochi_dest.id,
                'latitude': 9.9689,
                'longitude': 76.2430,
                'visit_note': 'Sunset walk!',
            }),
            content_type='application/json',
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()['verification_mode'], 'VERIFIED_GPS')
        self.assertEqual(r1.json()['points_earned'], 50)

        # Distant manual check-in in Karnataka -> SELF_CHECKIN (+25 pts) + unlocks MULTI_STATE_TRAVELLER
        ka_dest = Destination.objects.filter(state__code='KA').first()
        r2 = self.client.post(
            checkin_url,
            data=json.dumps({'destination_id': ka_dest.id, 'latitude': 9.96, 'longitude': 76.24}),
            content_type='application/json',
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()['verification_mode'], 'SELF_CHECKIN')
        self.assertTrue(
            UserPassportBadge.objects.filter(user=self.tourist, badge__code='MULTI_STATE_TRAVELLER').exists()
        )
        self.assertTrue(
            UserPassportBadge.objects.filter(user=self.tourist, badge__code='GPS_VERIFIED_PIONEER').exists()
        )

        # Passport page & Leaderboard (ensure email never leaks)
        self.assertEqual(self.client.get(reverse('passport:dashboard')).status_code, 200)
        res_lb = self.client.get(reverse('passport:leaderboard'))
        self.assertEqual(res_lb.status_code, 200)
        self.assertContains(res_lb, 'india_explorer')
        self.assertNotContains(res_lb, 'explorer@example.com')

    def test_06_state_admin_rbac_scope_enforcement(self):
        # Non-staff blocked
        self.client.force_login(self.tourist)
        self.assertEqual(self.client.get(reverse('analytics:api_summary')).status_code, 403)

        # TN State Admin locked to TN in analytics and blocked from modifying Kerala record
        self.client.force_login(self.tn_admin)
        res_api = self.client.get(reverse('analytics:api_summary') + '?state=kerala')
        self.assertEqual(res_api.status_code, 200)
        payload = res_api.json()['analytics']
        self.assertEqual(payload['role_level'], 'STATE_ADMIN')
        self.assertEqual(payload['filters']['state'], 'tamil-nadu')

        res_cross_fix = self.client.post(
            reverse('analytics:data_quality'),
            data={'action': 'fix_destination', 'destination_id': str(self.kochi_dest.id), 'source_name': 'Hijack'},
        )
        self.assertEqual(res_cross_fix.status_code, 403)
