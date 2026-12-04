import datetime
from django.db import models
from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import VerifiableDataModel, VerificationStatus

# Create a concrete model for testing the abstract base
class SampleTourismRecord(VerifiableDataModel):
    name = models.CharField(max_length=100)

    class Meta:
        app_label = 'core'

class DataVerificationPolicyTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username='verifier_admin',
            password='Password@123',
            email='admin@keralatourism.org'
        )

    def test_01_verification_status_choices(self):
        """1. Verify that all 5 required verification statuses are available."""
        expected_statuses = {'LIVE', 'VERIFIED', 'ESTIMATED', 'PENDING', 'EXPIRED'}
        available_statuses = set(VerificationStatus.values)
        self.assertEqual(expected_statuses, available_statuses)

    def test_02_default_status_is_pending(self):
        """2. Any newly entered record must default to PENDING verification."""
        record = SampleTourismRecord(
            name="Athirappilly Waterfalls",
            source_name="Kerala Tourism Official Portal",
            source_url="https://www.keralatourism.org/destination/athirappilly-water-falls/11"
        )
        self.assertEqual(record.verification_status, VerificationStatus.PENDING)
        self.assertFalse(record.is_currently_valid)

    def test_03_verified_within_validity_period(self):
        """3. A VERIFIED record before its validity expiry is currently valid."""
        today = timezone.now().date()
        record = SampleTourismRecord(
            name="Munnar Tea Museum",
            source_name="DTPC Idukki",
            source_url="https://idukki.nic.in/tourism/",
            verification_status=VerificationStatus.VERIFIED,
            last_verified_date=today,
            valid_until=today + datetime.timedelta(days=90),
            verified_by=self.admin_user
        )
        self.assertTrue(record.is_currently_valid)
        self.assertEqual(record.status_badge_class, 'bg-primary')

    def test_04_expired_record_detection(self):
        """4. A record whose validity date has passed must NOT be considered currently valid."""
        yesterday = timezone.now().date() - datetime.timedelta(days=1)
        record = SampleTourismRecord(
            name="Historical Fare Quote",
            source_name="KSRTC",
            source_url="https://online.keralartc.com",
            verification_status=VerificationStatus.VERIFIED,
            valid_until=yesterday
        )
        self.assertFalse(record.is_currently_valid)

    def test_05_demo_data_flag(self):
        """5. Demo records must be explicitly identifiable to prevent fake data presentation."""
        record = SampleTourismRecord(
            name="Test Hotel",
            source_name="Mock Generator",
            is_demo=True
        )
        self.assertTrue(record.is_demo)


class CoreUIAlignmentAndSymbolsTests(TestCase):
    """Verify home, navbar, and interactive map UI alignment and category symbols."""

    def test_01_home_renders_clean_navbar_metrics_and_proper_symbols(self):
        from django.core.management import call_command

        call_command('import_thiruvananthapuram_destinations')
        call_command('sync_structured_tourism_data')

        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'white-space: nowrap')
        self.assertContains(res, 'India<span class="text-warning">Smart</span>Tour')
        self.assertContains(res, 'bi-umbrella')
        self.assertContains(res, 'bi-tree-fill')
        self.assertContains(res, 'bi-droplet-fill')
        self.assertContains(res, 'bi-binoculars-fill')
        self.assertNotContains(res, 'bi-tsunami')
        self.assertNotContains(res, 'Project Status')
        self.assertNotContains(res, 'Django & PostgreSQL')
        self.assertContains(res, 'Traveler Information')
        self.assertNotContains(res, 'id="keralaChatWidgetRoot"')
        self.assertNotContains(res, 'href="/recommendations/chat/"')

    def test_02_interactive_map_has_unified_layer_controls_and_no_chat_zoom_overlap(self):
        res = self.client.get('/destinations/map/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'map-layer-switcher')
        self.assertContains(res, 'map-legend-pill')
        self.assertContains(res, 'toggleBoundariesCheck')
        self.assertNotContains(res, 'L.control.layers(')
        self.assertNotContains(res, 'id="keralaChatWidgetRoot"')


class AllIndiaPortalUpgradeTests(TestCase):
    """Verify cinematic All-India UI design, DB-driven hero cards, search, auth, and info routes."""

    def test_01_homepage_cinematic_hero_cards_and_discovery_sections(self):
        from django.core.management import call_command

        call_command('seed_india_geography')
        call_command('sync_structured_tourism_data')
        call_command('import_thiruvananthapuram_destinations')
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        # Cinematic Hero & Floating Glass Navigation
        self.assertContains(res, '/static/css/cinematic-india.css')
        self.assertContains(res, '/static/js/cinematic-india.js')
        self.assertContains(res, '/static/js/national-images.js')
        self.assertContains(res, 'id="cinematicNavbar"')
        self.assertContains(res, 'id="cinematicSearchToggle"')
        self.assertContains(res, '>INDIA<')
        self.assertContains(res, 'Discover the Incredible Diversity of India')
        self.assertContains(res, 'Explore India')
        # DB-driven floating hero cards & controls
        self.assertContains(res, 'id="heroCardsTrack"')
        self.assertContains(res, 'id="heroCardPrev"')
        self.assertContains(res, 'id="heroCardNext"')
        self.assertContains(res, 'Taj Mahal')
        # Explore Incredible India & 28 States + 8 UTs directory
        self.assertContains(res, 'Explore Incredible India')
        self.assertContains(res, 'id="statesDirectoryGrid"')
        self.assertContains(res, 'id="homepageIndiaMapPreview"')
        self.assertContains(res, '28 States')
        self.assertContains(res, '8 UTs')

    def test_02_all_navigation_and_info_routes_return_200(self):
        for route in [
            '/',
            '/about/',
            '/experiences/',
            '/plan-your-visit/',
            '/helpline/',
            '/contact/',
            '/privacy-policy/',
            '/terms/',
            '/accessibility/',
            '/disclaimer/',
            '/help/',
            '/destinations/states/',
            '/destinations/search/',
            '/destinations/india-map/',
            '/accounts/login/',
            '/accounts/register/',
            '/safety/weather/',
            '/safety/festivals/',
        ]:
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200, f'Expected 200 for {route}, got {res.status_code}')

    def test_03_authenticated_tourist_header_and_dashboard_access(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        tourist = User.objects.create_user(username='cin_tourist', email='cin@example.com', password='Password@123', first_name='Anney')
        self.client.force_login(tourist)
        home_res = self.client.get('/')
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, 'Hello, Anney!')
        self.assertContains(home_res, 'href="/accounts/dashboard/"')
        dash_res = self.client.get('/accounts/dashboard/')
        self.assertEqual(dash_res.status_code, 200)

    def test_04_contact_form_validation_and_persistence(self):
        from core.models import TouristInquiry

        bad = self.client.post('/contact/', {'name': 'A', 'email': 'not-an-email', 'subject': '', 'message': ''})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(TouristInquiry.objects.count(), 0)

        ok = self.client.post('/contact/', {
            'name': 'Arjun Menon',
            'email': 'arjun@example.com',
            'category': 'Trip Planner Support',
            'subject': 'Question on Ladakh season',
            'message': 'When do mountain routes usually open cleanly?',
        }, follow=True)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(TouristInquiry.objects.count(), 1)
        self.assertContains(ok, 'Your inquiry has been recorded')

    def test_05_portal_announcement_admin_restricted_to_staff(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        tourist = User.objects.create_user(username='tourist_u', email='t@example.com', password='Password@123')
        self.client.force_login(tourist)
        res = self.client.get('/admin/core/portalannouncement/')
        self.assertNotEqual(res.status_code, 200)

        staff = User.objects.create_superuser(username='admin_u', email='adminu@example.com', password='Password@123')
        self.client.force_login(staff)
        res_ok = self.client.get('/admin/core/portalannouncement/')
        self.assertEqual(res_ok.status_code, 200)

