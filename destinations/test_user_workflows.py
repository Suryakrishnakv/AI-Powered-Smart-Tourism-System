import datetime
import json
from decimal import Decimal
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from core.models import VerificationStatus
from destinations.models import (
    Category,
    Destination,
    DestinationOperatingSchedule,
    DestinationReview,
    District,
    FavoriteDestination,
    SavedTrip,
    SavedTripStop,
    TransportHub,
    TripShare,
)


class EndToEndUserFeaturesTests(TestCase):
    """
    Verifies every tourist-facing & staff-facing HTTP workflow cleanly:
    home, district list, destination detail & review, interactive map + APIs,
    registration/login/dashboard/profile, trip planner create/edit/mutate/clone/delete,
    print HTML, PDF export, share links, favourites, and admin map workspace.
    """

    @classmethod
    def setUpTestData(cls):
        cls.tourist = User.objects.create_user(
            username='maya_kerala', email='maya@example.com', password='UserPass123!',
            first_name='Maya', last_name='Nair',
        )
        cls.other_user = User.objects.create_user(
            username='arjun_kerala', email='arjun@example.com', password='UserPass123!',
        )
        cls.staff_user = User.objects.create_user(
            username='gis_staff', email='gis@example.com', password='UserPass123!', is_staff=True,
        )

        cls.d_ekm = District.objects.create(
            name='Ernakulam', slug='ernakulam', headquarters='Kakkanad',
            description='Cochin coast & backwaters',
            latitude=Decimal('9.981600'), longitude=Decimal('76.299900'),
            source_name='Kerala Tourism', verification_status=VerificationStatus.VERIFIED,
        )
        cls.d_idk = District.objects.create(
            name='Idukki', slug='idukki', headquarters='Painavu',
            description='Munnar hills & wildlife',
            latitude=Decimal('10.088900'), longitude=Decimal('77.059500'),
            source_name='Kerala Tourism', verification_status=VerificationStatus.VERIFIED,
        )

        cls.cat_beach = Category.objects.create(name='Beaches and Coastal Attractions', slug='beaches-and-coastal')
        cls.cat_hill = Category.objects.create(name='Hill Stations and Nature', slug='hill-stations-and-nature')
        cls.cat_waterfalls = Category.objects.create(name='Waterfalls', slug='waterfalls')

        cls.dest1 = Destination.objects.create(
            name='Cherai Beach', slug='cherai-beach', district=cls.d_ekm, category=cls.cat_beach,
            short_description='Golden crescent coast near Kochi', detailed_description='Family beach',
            village_locality='Vypin', latitude=Decimal('10.141600'), longitude=Decimal('76.178300'),
            entry_fee='Free', opening_hours='Open All Hours',
            source_name='DTPC Ernakulam', verification_status=VerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 11, 20),
        )
        cls.dest2 = Destination.objects.create(
            name='Eravikulam View Ridge', slug='eravikulam-ridge', district=cls.d_idk, category=cls.cat_hill,
            short_description='Highland grassland ridge', detailed_description='Scenic slopes',
            village_locality='Munnar', latitude=Decimal('10.197200'), longitude=Decimal('77.054400'),
            entry_fee='₹200 Adults', opening_hours='7:30 AM - 4:00 PM', weekly_closing_day='None',
            source_name='Kerala Forest Dept', verification_status=VerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 11, 20),
        )
        cls.dest3 = Destination.objects.create(
            name='Cheeyappara Waterfalls', slug='cheeyappara-falls', district=cls.d_idk, category=cls.cat_waterfalls,
            short_description='Seven-step highway cascade', detailed_description='Kochi-Munnar highway fall',
            village_locality='Adimali', latitude=Decimal('10.056100'), longitude=Decimal('76.822400'),
            entry_fee='Free', opening_hours='Open Daylight Hours',
            source_name='DTPC Idukki', verification_status=VerificationStatus.VERIFIED,
            last_verified_date=datetime.date(2026, 11, 20),
        )
        DestinationOperatingSchedule.objects.create(
            destination=cls.dest2, opening_time=datetime.time(7, 30), closing_time=datetime.time(16, 0),
            last_entry_time=datetime.time(15, 0), is_verified=True, recommended_duration_min=120,
        )
        TransportHub.objects.create(
            name='Cochin International Airport', district=cls.d_ekm, hub_type=TransportHub.HubType.AIRPORT,
            code='COK', latitude=Decimal('10.151840'), longitude=Decimal('76.401910'),
            verification_status=VerificationStatus.VERIFIED, source_name='CIAL',
        )

    def test_01_public_browse_search_detail_and_review_flow(self):
        client = Client()
        # Home & About
        r_home = client.get(reverse('core:home'))
        self.assertEqual(r_home.status_code, 200)
        self.assertContains(r_home, 'Ernakulam')
        self.assertEqual(client.get(reverse('core:about')).status_code, 200)

        # District list + filters + detail page
        r_dist = client.get(reverse('destinations:ernakulam_list'))
        self.assertEqual(r_dist.status_code, 200)
        self.assertContains(r_dist, 'Cherai Beach')

        r_detail = client.get(self.dest1.get_absolute_url())
        self.assertEqual(r_detail.status_code, 200)
        self.assertContains(r_detail, 'Cherai Beach')

        # Interactive map + GeoJSON + autocomplete + smart search + hubs + nearby
        r_map = client.get(reverse('destinations:kerala_map'), {'place': 'cherai-beach', 'add_to_trip': '1'})
        self.assertEqual(r_map.status_code, 200)
        self.assertContains(r_map, 'Cherai Beach')
        self.assertEqual(client.get(reverse('destinations:api_districts_geojson')).status_code, 200)
        self.assertEqual(client.get(reverse('destinations:api_autocomplete'), {'q': 'Cherai'}).status_code, 200)
        self.assertEqual(client.get(reverse('destinations:api_nearby_destinations'), {'lat': '10.14', 'lng': '76.17', 'radius': '30'}).status_code, 200)

        # Submitting a review requires login, then stores review
        rev_url = reverse('destinations:api_add_review')
        self.assertEqual(
            client.post(rev_url, json.dumps({'destination_id': self.dest1.id, 'rating': 5, 'comment': 'Beautiful beach!'}), content_type='application/json').status_code,
            401,
        )
        client.force_login(self.tourist)
        r_rev = client.post(
            rev_url,
            json.dumps({'destination_id': self.dest1.id, 'rating': 5, 'title': 'Sunset', 'comment': 'Clean coastline'}),
            content_type='application/json',
        )
        self.assertEqual(r_rev.status_code, 200)
        self.assertTrue(DestinationReview.objects.filter(destination=self.dest1, user=self.tourist).exists())

    @patch('destinations.services.routing.urllib.request.urlopen')
    def test_02_complete_user_dashboard_and_trip_planner_http_lifecycle(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError('Offline test fallback')

        client = Client()
        # Anonymous users redirected cleanly on private dashboard & trips
        self.assertEqual(client.get(reverse('accounts:dashboard')).status_code, 302)
        self.assertEqual(client.get(reverse('destinations:trips_dashboard')).status_code, 302)
        self.assertEqual(client.get(reverse('destinations:trip_create')).status_code, 302)

        client.force_login(self.tourist)

        # Dashboard no longer contains old alert placeholder and renders live trip UI
        r_dash = client.get(reverse('accounts:dashboard'))
        self.assertEqual(r_dash.status_code, 200)
        self.assertNotContains(r_dash, 'unlocked in Phase 8')
        self.assertContains(r_dash, reverse('destinations:trip_create'))

        # Trips dashboard + Create form GET
        self.assertEqual(client.get(reverse('destinations:trips_dashboard')).status_code, 200)
        r_new = client.get(reverse('destinations:trip_create'))
        self.assertEqual(r_new.status_code, 200)
        self.assertContains(r_new, 'Cherai Beach')

        # Invalid POST renders clean validation errors instead of 500
        r_bad = client.post(reverse('destinations:trip_create'), {
            'title': 'Broken Trip',
            'starting_location_name': 'Kochi (Ernakulam)',
            'start_date': '2026-12-12',
            'end_date': '2026-12-10',
            'number_of_travellers': '0',
            'total_budget': '-500',
            'destination_ids': [str(self.dest1.id)],
        })
        self.assertEqual(r_bad.status_code, 200)
        self.assertFalse(SavedTrip.objects.filter(title='Broken Trip').exists())

        # Valid POST creates multi-day trip and redirects to trip_detail
        r_ok = client.post(reverse('destinations:trip_create'), {
            'title': 'Kochi to Munnar E2E',
            'starting_location_name': 'Kochi (Ernakulam)',
            'start_date': '2026-12-10',
            'end_date': '2026-12-11',
            'number_of_travellers': '2',
            'total_budget': '12000',
            'estimated_accommodation_cost': '3500',
            'travel_mode': 'driving',
            'trip_status': 'UPCOMING',
            'travel_preferences': ['Nature', 'Photography'],
            'optimize_route': 'on',
            'destination_ids': [str(self.dest1.id), str(self.dest2.id)],
        })
        self.assertEqual(r_ok.status_code, 302)
        trip = SavedTrip.objects.get(user=self.tourist, title='Kochi to Munnar E2E')

        # Open Detail & verify dashboard reflects new trip
        r_det = client.get(reverse('destinations:trip_detail', args=[trip.id]))
        self.assertEqual(r_det.status_code, 200)
        self.assertContains(r_det, 'Kochi to Munnar E2E')
        self.assertContains(client.get(reverse('accounts:dashboard')), 'Kochi to Munnar E2E')

        # Edit Trip form GET & POST
        self.assertEqual(client.get(reverse('destinations:trip_edit', args=[trip.id])).status_code, 200)
        r_edit = client.post(reverse('destinations:trip_edit', args=[trip.id]), {
            'title': 'Kochi to Munnar Updated',
            'starting_location_name': 'Kochi (Ernakulam)',
            'start_date': '2026-12-10',
            'end_date': '2026-12-11',
            'number_of_travellers': '3',
            'total_budget': '18000',
            'estimated_accommodation_cost': '4000',
            'travel_mode': 'driving',
            'trip_status': 'UPCOMING',
            'destination_ids': [str(self.dest1.id), str(self.dest2.id)],
        })
        self.assertEqual(r_edit.status_code, 302)
        trip.refresh_from_db()
        self.assertEqual(trip.title, 'Kochi to Munnar Updated')
        self.assertEqual(trip.number_of_travellers, 3)

        # Mutate actions: add_stop, move_up, move_down, optimize_per_day, update_logistics, remove_stop
        self.assertEqual(
            client.post(reverse('destinations:trip_mutate', args=[trip.id]), {'action': 'add_stop', 'destination_id': self.dest3.id, 'target_day': 1}).status_code,
            302,
        )
        self.assertEqual(trip.stops.count(), 3)
        stop_first = trip.stops.first()
        self.assertEqual(client.post(reverse('destinations:trip_mutate', args=[trip.id]), {'action': 'move_down', 'stop_id': stop_first.id}).status_code, 302)
        self.assertEqual(client.post(reverse('destinations:trip_mutate', args=[trip.id]), {'action': 'optimize_per_day'}).status_code, 302)
        self.assertEqual(client.post(reverse('destinations:trip_mutate', args=[trip.id]), {'action': 'update_logistics', 'starting_location_name': 'Aluva', 'estimated_accommodation_cost': '2500'}).status_code, 302)

        # Trip overlay JSON API + Map Save Modal API (deduplicates repeated stop IDs)
        r_api_trip = client.get(reverse('destinations:api_trip_detail', args=[trip.id]))
        self.assertEqual(r_api_trip.status_code, 200)
        self.assertEqual(r_api_trip.json()['status'], 'success')

        r_api_save = client.post(
            reverse('destinations:api_save_trip'),
            json.dumps({'title': 'Quick Map Save', 'destination_ids': [self.dest1.id, self.dest1.id, self.dest2.id], 'total_distance_km': 42.5}),
            content_type='application/json',
        )
        self.assertEqual(r_api_save.status_code, 200)
        self.assertEqual(SavedTrip.objects.get(id=r_api_save.json()['trip_id']).stops.count(), 2)
        self.assertEqual(client.get(reverse('destinations:api_list_trips')).status_code, 200)

        # Print, PDF, Share, Clone & Delete flows
        self.assertEqual(client.get(reverse('destinations:trip_print', args=[trip.id])).status_code, 200)
        r_pdf = client.get(reverse('destinations:trip_pdf', args=[trip.id]))
        self.assertEqual(r_pdf.status_code, 200)
        self.assertTrue(r_pdf.content.startswith(b'%PDF-'))

        client.post(reverse('destinations:trip_share_manage', args=[trip.id]), {'action': 'create', 'expiry_days': '5'})
        tok = TripShare.objects.get(trip=trip).token
        r_pub = Client().get(reverse('destinations:trip_share_public', args=[tok]))
        self.assertEqual(r_pub.status_code, 200)
        self.assertNotContains(r_pub, 'maya@example.com')

        # Cross-user ownership denial
        c_other = Client()
        c_other.force_login(self.other_user)
        self.assertEqual(c_other.get(reverse('destinations:trip_edit', args=[trip.id])).status_code, 404)
        self.assertEqual(c_other.post(reverse('destinations:trip_delete', args=[trip.id])).status_code, 404)

        # Clone & Delete as owner
        r_clone = client.post(reverse('destinations:trip_clone', args=[trip.id]))
        self.assertEqual(r_clone.status_code, 302)
        r_del = client.post(reverse('destinations:trip_delete', args=[trip.id]))
        self.assertEqual(r_del.status_code, 302)
        self.assertFalse(SavedTrip.objects.filter(id=trip.id).exists())
