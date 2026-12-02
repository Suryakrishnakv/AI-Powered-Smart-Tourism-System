import datetime
import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import VerificationStatus
from destinations.models import (
    Category,
    Destination,
    DestinationOperatingSchedule,
    District,
    SavedTrip,
    SavedTripStop,
    TripDay,
)
from recommendations.services.chatbot import TourismChatbotService
from recommendations.services.recommender import RecommendationService
from safety.models import (
    DestinationSafetyNotice,
    EmergencyContact,
    EmergencyService,
    FestivalEvent,
    SafetyVerificationHistory,
    SafetyVerificationStatus,
    SOSAlert,
    TourismNotification,
    TravelAlert,
    WeatherForecastCache,
)
from safety.services.notifications import dispatch_notification
from safety.services.safety_engine import (
    evaluate_trip_weather_and_safety,
    get_active_alerts,
    get_nearby_emergency_services,
    search_festivals,
)
from safety.services.weather import WEATHER_UNAVAILABLE_MSG, get_weather_for_location

User = get_user_model()


def _sample_open_meteo_payload(weather_code=2, temp_c=28.4, precip_prob=20, rain_mm=0.0):
    today = timezone.localdate()
    daily_dates = [(today + datetime.timedelta(days=i)).isoformat() for i in range(7)]
    hourly_times = [f'{today.isoformat()}T{h:02d}:00' for h in range(24)]
    return {
        'current': {
            'time': f'{today.isoformat()}T10:00',
            'temperature_2m': temp_c,
            'apparent_temperature': temp_c + 1.5,
            'relative_humidity_2m': 78,
            'cloud_cover': 40,
            'precipitation': rain_mm,
            'wind_speed_10m': 11.2,
            'wind_direction_10m': 245,
            'weather_code': weather_code,
        },
        'hourly': {
            'time': hourly_times,
            'temperature_2m': [temp_c] * 24,
            'precipitation_probability': [precip_prob] * 24,
            'precipitation': [rain_mm] * 24,
            'weather_code': [weather_code] * 24,
        },
        'daily': {
            'time': daily_dates,
            'weather_code': [weather_code] * 7,
            'temperature_2m_max': [temp_c + 2.0] * 7,
            'temperature_2m_min': [temp_c - 4.0] * 7,
            'precipitation_probability_max': [precip_prob] * 7,
            'precipitation_sum': [rain_mm] * 7,
            'wind_speed_10m_max': [16.0] * 7,
            'sunrise': [f'{d}T06:25' for d in daily_dates],
            'sunset': [f'{d}T18:15' for d in daily_dates],
        },
    }


class Phase6SafetyIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.district = District.objects.create(
            name='Ernakulam',
            slug='ernakulam',
            latitude=Decimal('9.981600'),
            longitude=Decimal('76.299900'),
        )
        cls.cat_beach = Category.objects.create(name='Beaches & Coastal', slug='beaches-and-coastal')
        cls.cat_museum = Category.objects.create(
            name='Historical Places & Museums', slug='historical-places-and-museums'
        )
        cls.dest_outdoor = Destination.objects.create(
            name='Fort Kochi Beach Walk',
            slug='fort-kochi-beach-test',
            district=cls.district,
            category=cls.cat_beach,
            latitude=Decimal('9.965800'),
            longitude=Decimal('76.242100'),
            short_description='Historic waterfront promenade in Fort Kochi.',
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kerala Tourism Official',
        )
        cls.dest_indoor = Destination.objects.create(
            name='Hill Palace Museum Test',
            slug='hill-palace-museum-test',
            district=cls.district,
            category=cls.cat_museum,
            latitude=Decimal('9.952900'),
            longitude=Decimal('76.364200'),
            short_description='Archaeological and heritage museum in Tripunithura.',
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kerala Archaeology Dept',
        )
        cls.user_a = User.objects.create_user(username='tourist_a', email='a@example.com', password='Password123!')
        cls.user_b = User.objects.create_user(username='tourist_b', email='b@example.com', password='Password123!')
        cls.staff_user = User.objects.create_user(
            username='safety_staff', email='staff@example.com', password='Password123!', is_staff=True
        )

        # Verified Emergency Services
        cls.emerg_hospital = EmergencyService.objects.create(
            organization_name='Ernakulam General Hospital',
            category=EmergencyService.ServiceCategory.HOSPITAL,
            district=cls.district,
            locality='Marine Drive',
            address='Hospital Road, Ernakulam',
            phone_number='0484-2361251',
            latitude=Decimal('9.972100'),
            longitude=Decimal('76.278800'),
            source_name='Kerala Health Services',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        EmergencyService.objects.create(
            organization_name='National Emergency Number (India)',
            category=EmergencyService.ServiceCategory.GOVT_EMERGENCY,
            phone_number='112',
            is_statewide_helpline=True,
            source_name='Govt of India',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        EmergencyService.objects.create(
            organization_name='Kerala Tourism Helpline',
            category=EmergencyService.ServiceCategory.TOURIST_ASSISTANCE,
            phone_number='1800-425-4747',
            is_statewide_helpline=True,
            source_name='Kerala Tourism',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        EmergencyService.objects.create(
            organization_name='Kanies / 108 Ambulance',
            category=EmergencyService.ServiceCategory.AMBULANCE,
            phone_number='108',
            is_statewide_helpline=True,
            source_name='NHM Kerala',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        EmergencyService.objects.create(
            organization_name='Unverified Private Clinic',
            category=EmergencyService.ServiceCategory.HOSPITAL,
            district=cls.district,
            phone_number='0000000000',
            latitude=Decimal('9.970000'),
            longitude=Decimal('76.270000'),
            source_name='Pending Check',
            verification_status=SafetyVerificationStatus.PENDING,
        )

        # Verified confirmed festival vs pending lunar/Malayalam calendar festival
        cls.fest_cochin = FestivalEvent.objects.create(
            name='Cochin Carnival',
            slug='cochin-carnival-ernakulam',
            district=cls.district,
            location_name='Fort Kochi Parade Ground',
            latitude=Decimal('9.965800'),
            longitude=Decimal('76.242100'),
            category=FestivalEvent.EventCategory.DISTRICT_TOURISM,
            description='Annual New Year cultural carnival at Fort Kochi.',
            start_date=datetime.date(2026, 12, 25),
            end_date=datetime.date(2026, 12, 31),
            active_months=[12],
            dates_confirmed=True,
            organizing_authority='Cochin Carnival Committee / DTPC Ernakulam',
            source_name='Kerala Tourism Events Portal',
            official_url='https://www.keralatourism.org/event',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        cls.fest_pending = FestivalEvent.objects.create(
            name='Thrissur Pooram (Variable Panchangam)',
            slug='thrissur-pooram-pending-test',
            district=cls.district,
            location_name='Thekkinkadu Maidan',
            latitude=Decimal('10.527600'),
            longitude=Decimal('76.214400'),
            category=FestivalEvent.EventCategory.TEMPLE,
            description='Traditional pooram scheduled per Malayalam calendar Medam Pooram.',
            active_months=[4, 5],
            dates_confirmed=False,
            malayalam_calendar_note='Medam — Pooram star',
            organizing_authority='Paramekkavu & Thiruvambady Devaswoms',
            source_name='Kerala Tourism Pooram Portal',
            verification_status=SafetyVerificationStatus.PENDING,
        )

        cls.active_alert = TravelAlert.objects.create(
            title='High Tide Coastal Advisory — Ernakulam',
            category=TravelAlert.AlertCategory.COASTAL,
            severity=TravelAlert.Severity.ADVISORY,
            affected_district=cls.district,
            description='Stay clear of seawalls during high tide swell hours.',
            valid_until=timezone.now() + datetime.timedelta(days=2),
            source_name='IMD / INCOIS Official Portal',
            verification_status=SafetyVerificationStatus.VERIFIED,
            is_live_source_feed=False,
        )
        TravelAlert.objects.create(
            title='Expired Rain Warning',
            category=TravelAlert.AlertCategory.HEAVY_RAIN,
            severity=TravelAlert.Severity.WARNING,
            affected_district=cls.district,
            description='Old rain alert already past validity window.',
            valid_until=timezone.now() - datetime.timedelta(hours=2),
            source_name='IMD',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )

        DestinationSafetyNotice.objects.create(
            destination=cls.dest_outdoor,
            terrain_type=DestinationSafetyNotice.TerrainType.BEACH,
            title='Fort Kochi Surf Safety',
            safety_instructions='Observe Coastal Police lifeguard flags before approaching surf zone.',
            authority_name='Kerala Coastal Police',
            source_name='Kerala Tourism Safety Rules',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )

    def setUp(self):
        cache.clear()
        self.client = Client()

    @patch('safety.services.weather._fetch_open_meteo_json')
    def test_01_open_meteo_cache_and_apis(self, mock_fetch):
        mock_fetch.return_value = _sample_open_meteo_payload(weather_code=1, temp_c=29.5, precip_prob=15, rain_mm=0.0)
        res = self.client.get(reverse('safety:api_weather_destination', args=[self.dest_outdoor.id]))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'success')
        self.assertTrue(data['weather']['available'])
        self.assertAlmostEqual(data['weather']['current_temp_c'], 29.5, places=1)
        self.assertIn('not a guarantee', data['weather']['disclaimer'].lower())
        self.assertIsNotNone(data['weather']['issued_at'])
        self.assertIsNotNone(data['weather']['last_updated_at'])

        # Second call within TTL must hit DB cache without extra HTTP call
        self.assertEqual(mock_fetch.call_count, 1)
        get_weather_for_location(float(self.dest_outdoor.latitude), float(self.dest_outdoor.longitude))
        self.assertEqual(mock_fetch.call_count, 1)

    @patch('safety.services.weather._fetch_open_meteo_json')
    def test_02_open_meteo_stale_cache_and_unavailable_fallback(self, mock_fetch):
        # Create an expired cache entry first
        loc_key = '9.97,76.24'
        WeatherForecastCache.objects.create(
            location_key=loc_key,
            location_name='Fort Kochi Beach Walk',
            latitude=Decimal('9.965800'),
            longitude=Decimal('76.242100'),
            current_temp_c=Decimal('27.00'),
            weather_code=3,
            weather_label='Overcast',
            forecast_payload={'daily': [], 'hourly': []},
            expires_at=timezone.now() - datetime.timedelta(minutes=5),
        )
        mock_fetch.side_effect = ConnectionError('Simulated Open-Meteo timeout')
        res = get_weather_for_location(9.9658, 76.2421, location_name='Fort Kochi Beach Walk')
        self.assertTrue(res['available'])
        self.assertTrue(res['is_stale'])
        self.assertIn('last recorded forecast', res['stale_notice'].lower())

        # Completely fresh location with API outage must return honest unavailable notice
        res2 = get_weather_for_location(11.6854, 76.1320, location_name='Wayanad')
        self.assertFalse(res2['available'])
        self.assertEqual(res2['message'], WEATHER_UNAVAILABLE_MSG)

    def test_03_travel_alert_expiry_filtering_and_non_live_flag(self):
        alerts = get_active_alerts(district_slug='ernakulam')
        titles = [a.title for a in alerts]
        self.assertIn('High Tide Coastal Advisory — Ernakulam', titles)
        self.assertNotIn('Expired Rain Warning', titles)
        self.assertFalse(alerts[0].is_live_source_feed)

    def test_04_festival_date_filtering_and_pending_honesty(self):
        dec_fests = search_festivals(month=12, include_pending=False)
        self.assertEqual([f['name'] for f in dec_fests], ['Cochin Carnival'])
        date_fests = search_festivals(date_str='2026-12-27', include_pending=False)
        self.assertEqual(len(date_fests), 1)
        self.assertTrue(date_fests[0]['dates_confirmed'])

        # Pending festival must show PENDING & never match exact Gregorian date queries
        all_fests = search_festivals(query='Thrissur Pooram', include_pending=True)
        self.assertEqual(len(all_fests), 1)
        self.assertFalse(all_fests[0]['dates_confirmed'])
        self.assertIn('PENDING', all_fests[0]['date_display'])
        self.assertEqual(search_festivals(date_str='2026-04-26', include_pending=True), [])

    def test_05_chatbot_december_festival_and_emergency_queries(self):
        reply_fest = TourismChatbotService.process_query('Which festivals happen in December in Kerala?', user=self.user_a)
        self.assertIn('Cochin Carnival', reply_fest['reply'])

        reply_emerg = TourismChatbotService.process_query('What are the Kerala emergency helpline numbers?', user=self.user_a)
        self.assertIn('112', reply_emerg['reply'])
        self.assertIn('108', reply_emerg['reply'])
        self.assertIn('1800-425-4747', reply_emerg['reply'])

    @patch('safety.services.weather._fetch_open_meteo_json')
    def test_06_weather_ai_recommendations_boost_indoor_without_fake_closure(self, mock_fetch):
        mock_fetch.return_value = _sample_open_meteo_payload(weather_code=95, temp_c=25.0, precip_prob=90, rain_mm=28.0)
        reco = RecommendationService.get_recommendations(user=self.user_a, use_cache=False)
        self.assertTrue(reco['weather_snapshot']['is_heavy_rain_or_storm'])
        top_names = [x['name'] for x in reco['top_recommendations']]
        self.assertIn('Hill Palace Museum Test', top_names)
        outdoor_item = next(x for x in reco['top_recommendations'] if x['name'] == 'Fort Kochi Beach Walk')
        self.assertIn('High Tide Coastal Advisory', outdoor_item['official_alert_notice'])
        # Ensure advisory never auto-marks destination closed
        self.assertFalse(DestinationOperatingSchedule.objects.filter(destination=self.dest_outdoor, is_temporarily_closed=True).exists())

    @patch('safety.services.safety_engine.get_true_road_metrics')
    def test_07_emergency_verification_and_distance_separation(self, mock_road):
        mock_road.return_value = (5.4, 14, 'OSRM_MOCK')
        res = self.client.get(
            reverse('safety:api_emergency_nearby')
            + f'?lat=9.9658&lng=76.2421&road=1'
        )
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        names = [s['organization_name'] for s in payload['services']]
        self.assertIn('Ernakulam General Hospital', names)
        self.assertNotIn('Unverified Private Clinic', names)
        hosp = next(s for s in payload['services'] if s['organization_name'] == 'Ernakulam General Hospital')
        self.assertIsNotNone(hosp['straight_line_km'])
        self.assertEqual(hosp['road_distance_km'], 5.4)
        self.assertNotEqual(hosp['straight_line_km'], hosp['road_distance_km'])

    def test_08_sos_consent_privacy_owner_isolation_and_rate_limit(self):
        sos_url = reverse('safety:api_sos')
        # 1. Anonymous blocked
        self.assertEqual(self.client.get(sos_url).status_code, 401)
        self.assertEqual(self.client.post(sos_url, data='{}', content_type='application/json').status_code, 401)

        # 2. Unconfirmed blocked
        self.client.force_login(self.user_a)
        res_unconf = self.client.post(
            sos_url,
            data=json.dumps({'user_confirmed': False, 'location_label': 'Fort Kochi'}),
            content_type='application/json',
        )
        self.assertEqual(res_unconf.status_code, 400)

        # 3. GPS consent denied -> must NOT persist lat/lng; uses MANUAL fallback
        res_manual = self.client.post(
            sos_url,
            data=json.dumps({
                'user_confirmed': True,
                'gps_consent_granted': False,
                'latitude': 9.9658,
                'longitude': 76.2421,
                'location_label': 'Near Fort Kochi Jetty',
                'recipient_label': 'Emergency Helpline 112',
                'recipient_phone': '112',
            }),
            content_type='application/json',
        )
        self.assertEqual(res_manual.status_code, 200)
        manual_obj = SOSAlert.objects.get(id=res_manual.json()['sos_id'])
        self.assertEqual(manual_obj.location_source, 'MANUAL')
        self.assertIsNone(manual_obj.latitude)
        self.assertFalse(manual_obj.external_dispatch_claimed)

        # 4. GPS consent granted -> persists coordinates & OSM link
        res_gps = self.client.post(
            sos_url,
            data=json.dumps({
                'user_confirmed': True,
                'gps_consent_granted': True,
                'latitude': 9.9658,
                'longitude': 76.2421,
                'recipient_label': 'Emergency Helpline 112',
                'recipient_phone': '112',
            }),
            content_type='application/json',
        )
        self.assertEqual(res_gps.status_code, 200)
        gps_obj = SOSAlert.objects.get(id=res_gps.json()['sos_id'])
        self.assertEqual(gps_obj.location_source, 'GPS')
        self.assertIn('openstreetmap.org', gps_obj.location_link)
        self.assertFalse(gps_obj.external_dispatch_claimed)

        # 5. Owner isolation: User B sees 0 of User A's SOS logs
        self.client.force_login(self.user_b)
        res_b = self.client.get(sos_url)
        self.assertEqual(res_b.status_code, 200)
        self.assertEqual(len(res_b.json()['sos_logs']), 0)

        # 6. Rate limiting after 10 logs for user_a (3 requests already recorded above + 7 below = 10)
        self.client.force_login(self.user_a)
        for _ in range(7):
            r = self.client.post(
                sos_url,
                data=json.dumps({
                    'user_confirmed': True,
                    'gps_consent_granted': False,
                    'location_label': 'Test spot',
                }),
                content_type='application/json',
            )
            self.assertEqual(r.status_code, 200)
        r_limit = self.client.post(
            sos_url,
            data=json.dumps({
                'user_confirmed': True,
                'gps_consent_granted': False,
                'location_label': 'Exceeded spot',
            }),
            content_type='application/json',
        )
        self.assertEqual(r_limit.status_code, 429)

    def test_09_notifications_dedup_and_preferences(self):
        n1 = dispatch_notification(
            user=self.user_a,
            category=TourismNotification.Category.TRAVEL_ADVISORY,
            title='High Tide Advisory',
            message='Stay safe along coast.',
            dedup_key='alert-high-tide-1',
        )
        n2 = dispatch_notification(
            user=self.user_a,
            category=TourismNotification.Category.TRAVEL_ADVISORY,
            title='High Tide Advisory',
            message='Stay safe along coast.',
            dedup_key='alert-high-tide-1',
        )
        self.assertIsNotNone(n1)
        self.assertIsNone(n2)

        # Preference enforcement: disable festivals
        self.client.force_login(self.user_a)
        self.client.post(
            reverse('safety:notifications'),
            data={
                'action': 'save_prefs',
                'notify_weather_warnings': 'on',
                'notify_travel_advisories': 'on',
                'notify_closures': 'on',
                'notify_trip_safety': 'on',
                'in_app_enabled': 'on',
            },
        )
        n_fest = dispatch_notification(
            user=self.user_a,
            category=TourismNotification.Category.FESTIVAL,
            title='Cochin Carnival',
            message='Festival event.',
            dedup_key='fest-test-1',
        )
        self.assertIsNone(n_fest)

    @patch('safety.services.weather._fetch_open_meteo_json')
    def test_10_saved_trip_weather_closure_and_explicit_accept_alternative(self, mock_fetch):
        mock_fetch.return_value = _sample_open_meteo_payload(weather_code=95, temp_c=26.0, precip_prob=85, rain_mm=22.0)
        DestinationOperatingSchedule.objects.create(
            destination=self.dest_outdoor,
            is_temporarily_closed=True,
            closure_notice='Coastal walkway closed for tide barrier maintenance.',
        )
        trip = SavedTrip.objects.create(
            user=self.user_a,
            title='Kochi Weekend Test',
            start_date=timezone.localdate() + datetime.timedelta(days=20),
            starting_location_name='Ernakulam',
            starting_latitude=Decimal('9.981600'),
            starting_longitude=Decimal('76.299900'),
        )
        day1 = TripDay.objects.create(
            trip=trip,
            day_number=1,
            planned_date=timezone.localdate() + datetime.timedelta(days=20),
        )
        stop = SavedTripStop.objects.create(
            trip=trip, trip_day=day1, destination=self.dest_outdoor, day_number=1, day_stop_order=1, stop_order=1
        )

        # Evaluation reports closure + outside 7-day forecast window + indoor alternative, WITHOUT auto-modifying trip
        report = evaluate_trip_weather_and_safety(trip)
        self.assertEqual(len(report), 1)
        self.assertTrue(report[0]['is_temporarily_closed'])
        self.assertIn('7-day', report[0]['forecast_note'])
        self.assertTrue(any(a['destination_id'] == self.dest_indoor.id for a in report[0]['alternatives']))
        stop.refresh_from_db()
        self.assertEqual(stop.destination_id, self.dest_outdoor.id)

        # Explicit user confirmation renders trip detail and accepts alternative cleanly
        self.client.force_login(self.user_a)
        detail_res = self.client.get(reverse('destinations:trip_detail', args=[trip.id]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, 'Accept Alternative')

        res = self.client.post(
            reverse('destinations:trip_mutate', args=[trip.id]),
            data={
                'action': 'accept_alternative',
                'stop_id': stop.id,
                'destination_id': self.dest_indoor.id,
            },
        )
        self.assertEqual(res.status_code, 302)
        self.assertTrue(trip.stops.filter(destination=self.dest_indoor).exists())
        self.assertFalse(trip.stops.filter(destination=self.dest_outdoor).exists())

    @patch('safety.services.weather._fetch_open_meteo_json')
    def test_11_destination_map_and_navbar_sos_rendering(self, mock_fetch):
        mock_fetch.return_value = _sample_open_meteo_payload()
        res_detail = self.client.get(self.dest_outdoor.get_absolute_url())
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, 'Live Weather &amp; Travel Safety Brief')
        self.assertContains(res_detail, reverse('safety:sos'))

        res_map = self.client.get(reverse('destinations:kerala_map'))
        self.assertEqual(res_map.status_code, 200)
        self.assertContains(res_map, 'Ernakulam General Hospital')
        self.assertContains(res_map, 'Cochin Carnival')
        # Pending festival must not be plotted on verified map layer
        self.assertNotContains(res_map, 'thrissur-pooram-pending-test')

    def test_12_admin_safety_manager_authorization_and_audit_log(self):
        url = reverse('safety:admin_manager')
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.staff_user)
        self.assertEqual(self.client.get(url).status_code, 200)
        res_create = self.client.post(
            url,
            data={
                'action': 'create_alert',
                'title': 'Landslide Watch Munnar Approach',
                'category': TravelAlert.AlertCategory.LANDSLIDE,
                'severity': TravelAlert.Severity.WATCH,
                'district_id': str(self.district.id),
                'description': 'Heavy rain spell along ghat section.',
                'valid_days': '3',
                'source_name': 'KSDMA',
                'verification_status': SafetyVerificationStatus.VERIFIED,
            },
        )
        self.assertEqual(res_create.status_code, 302)
        al = TravelAlert.objects.get(title='Landslide Watch Munnar Approach')
        self.assertTrue(
            SafetyVerificationHistory.objects.filter(entity_type='ALERT', entity_id=al.id).exists()
        )
        res_exp = self.client.post(url, data={'action': 'expire_alert', 'alert_id': str(al.id)})
        self.assertEqual(res_exp.status_code, 302)
        al.refresh_from_db()
        self.assertEqual(al.verification_status, SafetyVerificationStatus.EXPIRED)
        self.assertFalse(al.is_active)
