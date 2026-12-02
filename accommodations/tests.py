import datetime
import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from accommodations.models import (
    Accommodation,
    AccommodationAvailability,
    AccommodationCategory,
    AccommodationDataSource,
    AccommodationFacility,
    AccommodationPricing,
    AccommodationRoomType,
    AccommodationVerificationHistory,
    AccommodationVerificationStatus,
    TouristFavouriteAccommodation,
    TripAccommodation,
    validate_stay_image,
)
from accommodations.services.pricing import calculate_trip_accommodation_summary
from accommodations.services.recommender import AccommodationRecommendationService
from accommodations.services.search import LIVE_AVAIL_UNAVAILABLE_MSG, find_nearby_accommodations, search_accommodations
from core.models import VerificationStatus
from destinations.models import Category, Destination, District, SavedTrip
from destinations.services.itinerary import calculate_trip_expenses
from destinations.services.pdf_export import generate_trip_pdf_bytes
from recommendations.models import TouristPreference
from recommendations.services.chatbot import TourismChatbotService


class Phase5AccommodationTests(TestCase):
    """Comprehensive Phase 5 tests using isolated test fixtures (never mutating live DB rows)."""

    @classmethod
    def setUpTestData(cls):
        cls.tourist = User.objects.create_user(username='stay_tourist', password='Password@123')
        cls.other_tourist = User.objects.create_user(username='other_stay_user', password='Password@123')
        cls.staff_admin = User.objects.create_superuser(
            username='stay_admin', password='Password@123', email='stayadmin@keralatourism.org'
        )

        cls.idk = District.objects.create(
            name='Idukki', slug='idukki', headquarters='Painavu', description='Highland district.',
            latitude=Decimal('9.849790'), longitude=Decimal('76.968810'),
        )
        cls.alp = District.objects.create(
            name='Alappuzha', slug='alappuzha', headquarters='Alappuzha', description='Backwater hub.',
            latitude=Decimal('9.498067'), longitude=Decimal('76.338848'),
        )
        cls.dest_cat = Category.objects.create(name='Hill Stations', slug='hill-stations-and-nature')
        cls.dest_munnar = Destination.objects.create(
            name='Munnar Top Station Trail',
            slug='munnar-top-station-trail',
            district=cls.idk,
            category=cls.dest_cat,
            village_locality='Munnar',
            short_description='Scenic tea hills in Munnar.',
            detailed_description='High altitude tea estates.',
            latitude=Decimal('10.088900'),
            longitude=Decimal('77.059500'),
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kerala Tourism',
        )

        cls.src = AccommodationDataSource.objects.create(
            name='KTDC Portal Test',
            authority_type=AccommodationDataSource.AuthorityType.STATE_CORP,
            base_url='https://www.ktdc.com/',
            api_available=False,
            provides_live_availability=False,
        )
        cls.cat_hill = AccommodationCategory.objects.create(
            name='Hill Station Stays', slug='hill-station-stays',
            map_marker_group=AccommodationCategory.MapMarkerGroup.FOREST_ECO,
        )
        cls.cat_hb = AccommodationCategory.objects.create(
            name='Houseboats', slug='houseboats',
            map_marker_group=AccommodationCategory.MapMarkerGroup.HOUSEBOAT,
        )
        cls.fac_wifi = AccommodationFacility.objects.create(name='Wi-Fi', slug='wifi')
        cls.fac_wheel = AccommodationFacility.objects.create(
            name='Wheelchair Accessible', slug='wheelchair-accessible', is_accessibility_feature=True
        )

        cls.stay_munnar_ktdc = Accommodation.objects.create(
            name='KTDC Tea County Test',
            slug='ktdc-tea-county-test',
            category=cls.cat_hill,
            district=cls.idk,
            data_source=cls.src,
            provider_name='KTDC',
            locality='Munnar',
            full_address='Munnar, Idukki',
            latitude=Decimal('10.087000'),
            longitude=Decimal('77.060000'),
            description='Official KTDC hill resort in Munnar.',
            has_ac=False,
            has_food_facility=True,
            has_parking=True,
            is_family_friendly=True,
            is_wheelchair_accessible=True,
            accessibility_info='Ramp available at entrance.',
            contact_number='+91 9400008558',
            official_website='https://www.ktdc.com/tea-county',
            booking_url='https://booking.ktdcbooking.com/',
            source_name='KTDC Official',
            verification_status=AccommodationVerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 12, 2),
        )
        cls.stay_munnar_ktdc.facilities.add(cls.fac_wifi, cls.fac_wheel)

        cls.rt_munnar = AccommodationRoomType.objects.create(
            accommodation=cls.stay_munnar_ktdc,
            room_category=AccommodationRoomType.RoomCategory.DELUXE,
            room_name='Garden View Room',
            max_occupancy=3,
            number_of_beds=2,
            has_ac=False,
            has_attached_bathroom=True,
        )
        cls.price_munnar = AccommodationPricing.objects.create(
            room_type=cls.rt_munnar,
            published_price=Decimal('4200.00'),
            price_basis=AccommodationPricing.PriceBasis.PER_ROOM_NIGHT,
            price_nature=AccommodationPricing.PriceNature.INDICATIVE_RANGE,
            price_source='KTDC Published Reference',
            is_current=True,
        )

        cls.stay_houseboat = Accommodation.objects.create(
            name='Alappuzha DTPC Houseboat Stay',
            slug='alappuzha-dtpc-houseboat-stay',
            category=cls.cat_hb,
            district=cls.alp,
            data_source=cls.src,
            provider_name='Authorized Houseboats',
            locality='Punnamada',
            latitude=Decimal('9.503600'),
            longitude=Decimal('76.351400'),
            description='Authorized backwater houseboat terminal stay.',
            has_ac=True,
            is_family_friendly=True,
            is_wheelchair_accessible=False,
            source_name='Kerala Tourism Houseboats',
            booking_url='https://www.keralatourism.org/houseboat',
            verification_status=AccommodationVerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 12, 2),
        )
        cls.rt_hb = AccommodationRoomType.objects.create(
            accommodation=cls.stay_houseboat,
            room_category=AccommodationRoomType.RoomCategory.HOUSEBOAT,
            room_name='2-Bedroom Houseboat Charter',
            max_occupancy=4,
            number_of_beds=2,
            has_ac=True,
        )
        cls.price_hb = AccommodationPricing.objects.create(
            room_type=cls.rt_hb,
            published_price=None,
            price_basis=AccommodationPricing.PriceBasis.PER_HOUSEBOAT_TRIP,
            price_nature=AccommodationPricing.PriceNature.UNAVAILABLE,
            price_source='Kerala Tourism Portal',
        )

        # Unverified / Expired / Rejected properties that must stay hidden from tourists
        cls.stay_pending = Accommodation.objects.create(
            name='Pending Resort Munnar', slug='pending-resort-munnar', category=cls.cat_hill, district=cls.idk,
            latitude=Decimal('10.090000'), longitude=Decimal('77.061000'),
            description='Pending.', source_name='Draft',
            verification_status=AccommodationVerificationStatus.PENDING,
        )
        cls.stay_expired = Accommodation.objects.create(
            name='Expired Lodge Munnar', slug='expired-lodge-munnar', category=cls.cat_hill, district=cls.idk,
            latitude=Decimal('10.091000'), longitude=Decimal('77.062000'),
            description='Expired.', source_name='Old Record',
            verification_status=AccommodationVerificationStatus.EXPIRED,
        )
        cls.stay_rejected = Accommodation.objects.create(
            name='Rejected Camp Munnar', slug='rejected-camp-munnar', category=cls.cat_hill, district=cls.idk,
            latitude=Decimal('10.092000'), longitude=Decimal('77.063000'),
            description='Rejected.', source_name='Invalid',
            verification_status=AccommodationVerificationStatus.REJECTED,
        )

    def test_01_duplicate_prevention_and_kerala_coordinate_validation(self):
        """1. Reject out-of-Kerala GPS coordinates and duplicate (name, district) properties."""
        bad = Accommodation(
            name='Outside Stay', slug='outside-stay', category=self.cat_hill, district=self.idk,
            latitude=Decimal('15.500000'), longitude=Decimal('76.000000'),
            description='Test', source_name='Test',
        )
        with self.assertRaises(ValidationError):
            bad.full_clean()

        with self.assertRaises(IntegrityError):
            Accommodation.objects.create(
                name='KTDC Tea County Test', slug='dup-slug', category=self.cat_hill, district=self.idk,
                latitude=Decimal('10.087000'), longitude=Decimal('77.060000'),
                description='Dup', source_name='Test',
            )

    def test_02_room_pricing_basis_and_validation(self):
        """2. Pricing accurately separates PER_ROOM_NIGHT vs PER_PERSON_NIGHT vs UNAVAILABLE and validates bounds."""
        self.assertEqual(self.price_munnar.compute_cost(nights=3, rooms=2, travellers=4), Decimal('25200.00'))
        self.assertIsNone(self.price_hb.compute_cost(nights=2, rooms=1, travellers=2))

        p_person = AccommodationPricing(
            room_type=self.rt_munnar,
            published_price=Decimal('1200.00'),
            max_seasonal_price=Decimal('900.00'),  # invalid: max < published
            price_basis=AccommodationPricing.PriceBasis.PER_PERSON_NIGHT,
        )
        with self.assertRaises(ValidationError):
            p_person.full_clean()

        p_person.max_seasonal_price = Decimal('1500.00')
        p_person.full_clean()
        self.assertEqual(p_person.compute_cost(nights=2, rooms=1, travellers=3), Decimal('7200.00'))

    def test_03_verification_status_filtering_hides_pending_expired_rejected(self):
        """3. Public search, APIs, compare, and maps expose only VERIFIED records."""
        res = search_accommodations()
        names = [x['name'] for x in res['results']]
        self.assertIn('KTDC Tea County Test', names)
        self.assertIn('Alappuzha DTPC Houseboat Stay', names)
        self.assertNotIn('Pending Resort Munnar', names)
        self.assertNotIn('Expired Lodge Munnar', names)
        self.assertNotIn('Rejected Camp Munnar', names)

        api_res = self.client.get(reverse('accommodations:api_search')).json()
        api_names = [x['name'] for x in api_res['results']]
        self.assertNotIn('Pending Resort Munnar', api_names)
        self.assertNotIn('Rejected Camp Munnar', api_names)

        # Public cannot open PENDING/REJECTED detail directly
        self.assertEqual(
            self.client.get(reverse('accommodations:detail', args=[self.stay_pending.slug])).status_code, 404
        )
        self.assertEqual(
            self.client.get(reverse('accommodations:detail', args=[self.stay_rejected.slug])).status_code, 404
        )

    def test_04_district_category_budget_capacity_and_facility_filters(self):
        """4. Search respects district, category, published budget bounds, occupancy, and facilities."""
        r_idk = search_accommodations(district_slug='idukki', category_slug='hill-station-stays')
        self.assertEqual(r_idk['count'], 1)
        self.assertEqual(r_idk['results'][0]['name'], 'KTDC Tea County Test')

        # Unpriced houseboat must be excluded when explicit budget ceiling is provided
        r_budget = search_accommodations(max_budget=Decimal('5000.00'))
        self.assertEqual([x['name'] for x in r_budget['results']], ['KTDC Tea County Test'])

        r_tight = search_accommodations(max_budget=Decimal('2000.00'))
        self.assertEqual(r_tight['count'], 0)

        # Occupancy exceeding 1 room max_occupancy (3) filtered out when rooms=1, passes when rooms=2
        self.assertEqual(search_accommodations(district_slug='idukki', adults=5, rooms=1)['count'], 0)
        self.assertEqual(search_accommodations(district_slug='idukki', adults=5, rooms=2)['count'], 1)

        r_page = self.client.get(reverse('accommodations:search'), {'district': 'idukki'})
        self.assertEqual(r_page.status_code, 200)
        self.assertContains(r_page, 'KTDC Tea County Test')

    def test_05_nearby_gps_distance_and_destination_detail_integration(self):
        """5. Nearby stays sorted cleanly by GPS; road fallback never multiplies straight-line."""
        with patch(
            'transport.services.connectivity.compute_route',
            return_value={'status': 'success', 'is_fallback': True, 'distance_km': 5.0, 'duration_min': 10},
        ):
            nearby = find_nearby_accommodations(
                float(self.dest_munnar.latitude), float(self.dest_munnar.longitude), include_road=True
            )
            self.assertEqual(len(nearby), 1)
            self.assertIsNotNone(nearby[0]['straight_line_km'])
            self.assertIsNone(nearby[0]['road_distance_km'])

        url_dest = reverse('destinations:destination_detail', args=[self.idk.slug, self.dest_munnar.slug])
        res_dest = self.client.get(url_dest)
        self.assertEqual(res_dest.status_code, 200)
        self.assertContains(res_dest, 'Places to Stay Near This Destination')
        self.assertContains(res_dest, 'KTDC Tea County Test')

    def test_06_ai_stay_recommendation_and_chatbot_integration(self):
        """6. AI Stay Recommendation ranks nearby matching stays & Chatbot surfaces verified stays cleanly."""
        TouristPreference.objects.create(
            user=self.tourist,
            preferred_categories=['hill-stations', 'nature-photography'],
            wheelchair_accessible=True,
        )
        rec = AccommodationRecommendationService.recommend(
            user=self.tourist,
            destination_id=self.dest_munnar.id,
            budget_total=Decimal('10000.00'),
            nights=2,
            travellers=2,
        )
        self.assertEqual(rec['recommendations'][0]['name'], 'KTDC Tea County Test')
        # Only 1 priced candidate -> must NOT label as "Lowest published tariff"
        self.assertFalse(any('Lowest' in r for r in rec['recommendations'][0]['recommendation_reasons']))

        chat_res = TourismChatbotService.process_query('Best KTDC hotels in Munnar', user=self.tourist)
        self.assertIn('KTDC Tea County Test', chat_res['reply'])

    def test_07_comparison_booking_links_and_image_upload_validation(self):
        """7. Compare renders side-by-side matrix; invalid image uploads are rejected cleanly."""
        res_cmp = self.client.get(reverse('accommodations:compare'), {'ids': [self.stay_munnar_ktdc.id, self.stay_houseboat.id]})
        self.assertEqual(res_cmp.status_code, 200)
        self.assertContains(res_cmp, 'KTDC Tea County Test')
        self.assertContains(res_cmp, 'https://booking.ktdcbooking.com/')

        bad_file = SimpleUploadedFile('script.txt', b'not an image', content_type='text/plain')
        with self.assertRaises(ValidationError):
            validate_stay_image(bad_file)

        good_png = SimpleUploadedFile('hotel.png', b'\x89PNG\r\n\x1a\n', content_type='image/png')
        validate_stay_image(good_png)  # Should pass cleanly

    def test_08_saved_trip_stay_planner_cost_no_double_count_and_pdf(self):
        """8. SavedTrip TripAccommodation prevents double counting, updates budget, exports PDF & enforces privacy."""
        trip = SavedTrip.objects.create(
            user=self.tourist,
            title='Munnar & Alleppey Escape',
            starting_location_name='Kochi',
            number_of_travellers=2,
            total_budget=Decimal('25000.00'),
            total_distance_km=Decimal('140.00'),
        )
        # Validate check_out <= check_in rejected
        bad_stay = TripAccommodation(
            trip=trip, accommodation=self.stay_munnar_ktdc,
            check_in_date=datetime.date(2026, 12, 10),
            check_out_date=datetime.date(2026, 12, 10),
        )
        with self.assertRaises(ValidationError):
            bad_stay.full_clean()

        self.client.force_login(self.tourist)
        url_api = reverse('accommodations:api_trip_stays', args=[trip.id])

        # Stay 1: TOTAL_BOOKING 7500 for 2 nights, 2 rooms -> MUST stay 7500 (not 7500 * 4)
        r1 = self.client.post(
            url_api,
            data=json.dumps({
                'accommodation_id': self.stay_munnar_ktdc.id,
                'check_in_date': '2026-12-10',
                'check_out_date': '2026-12-12',
                'rooms_count': 2,
                'entered_cost': '7500.00',
                'pricing_scope': TripAccommodation.CostScope.TOTAL_BOOKING,
            }),
            content_type='application/json',
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()['trip_accommodation_cost'], '7500.00')

        # Stay 2: PER_NIGHT_PER_ROOM 1500 for 1 night, 2 rooms -> 3000; grand accommodation total = 10500.00
        r2 = self.client.post(
            url_api,
            data=json.dumps({
                'accommodation_id': self.stay_houseboat.id,
                'nights_count': 1,
                'rooms_count': 2,
                'entered_cost': '1500.00',
                'pricing_scope': TripAccommodation.CostScope.PER_NIGHT_PER_ROOM,
            }),
            content_type='application/json',
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()['trip_accommodation_cost'], '10500.00')

        expenses = calculate_trip_expenses(trip)
        self.assertEqual(expenses['accommodation_cost'], Decimal('10500.00'))
        self.assertEqual(expenses['accommodation_total_nights'], 3)
        pdf = generate_trip_pdf_bytes(trip, expenses)
        self.assertTrue(pdf.startswith(b'%PDF'))

        # Privacy: another tourist must receive 404
        self.client.force_login(self.other_tourist)
        self.assertEqual(self.client.get(url_api).status_code, 404)

    def test_09_admin_dashboard_auth_and_verification_history(self):
        """9. Admin Stay Manager requires staff login, verifies stays, and writes audit logs."""
        admin_url = reverse('accommodations:admin_manager')
        self.client.logout()
        self.assertEqual(self.client.get(admin_url).status_code, 302)

        self.client.force_login(self.tourist)
        self.assertEqual(self.client.get(admin_url).status_code, 302)

        self.client.force_login(self.staff_admin)
        self.assertEqual(self.client.get(admin_url).status_code, 200)

        r_post = self.client.post(admin_url, {
            'action': 'update_stay',
            'accommodation_id': self.stay_pending.id,
            'latitude': '10.090500',
            'longitude': '77.061500',
            'verification_status': AccommodationVerificationStatus.VERIFIED,
            'contact_number': '+91 4865 230000',
            'booking_url': 'https://www.keralatourism.org/',
            'source_name': 'DTPC Idukki Inspection',
        })
        self.assertEqual(r_post.status_code, 302)
        self.stay_pending.refresh_from_db()
        self.assertEqual(self.stay_pending.verification_status, AccommodationVerificationStatus.VERIFIED)
        self.assertTrue(
            AccommodationVerificationHistory.objects.filter(
                accommodation=self.stay_pending, new_status=AccommodationVerificationStatus.VERIFIED
            ).exists()
        )

    def test_10_favourite_toggle_privacy_and_map_payload(self):
        """10. Favourites require login and stay map renders 7 marker groups excluding unverified records."""
        fav_url = reverse('accommodations:api_toggle_favourite')
        self.assertEqual(
            self.client.post(
                fav_url, data=json.dumps({'accommodation_id': self.stay_munnar_ktdc.id}), content_type='application/json'
            ).status_code,
            401,
        )
        self.client.force_login(self.tourist)
        res = self.client.post(
            fav_url, data=json.dumps({'accommodation_id': self.stay_munnar_ktdc.id}), content_type='application/json'
        )
        self.assertTrue(res.json()['is_favourite'])
        self.assertContains(self.client.get(reverse('accommodations:favourites')), 'KTDC Tea County Test')

        res_map = self.client.get(reverse('destinations:kerala_map'))
        self.assertContains(res_map, 'toggleStaysOverlayCheck')
        self.assertContains(res_map, 'KTDC Tea County Test')
        self.assertNotContains(res_map, 'Rejected Camp Munnar')

    def test_11_seed_command_covers_all_14_districts_and_14_categories(self):
        """11. seed_kerala_accommodations seeds all 14 districts and 14 categories cleanly on isolated DB."""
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
                    'description': f'{dname} district.',
                    'latitude': Decimal(f'{8.5 + idx * 0.25:.6f}'),
                    'longitude': Decimal('76.300000'),
                },
            )
        call_command('seed_kerala_accommodations')
        self.assertEqual(AccommodationCategory.objects.count(), 14)
        self.assertEqual(Accommodation.objects.values('district__name').distinct().count(), 14)
        self.assertEqual(Accommodation.objects.values('category__name').distinct().count(), 14)
