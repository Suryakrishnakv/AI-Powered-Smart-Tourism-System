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
    """Verify official-style National Portal UI components, legal pages, contact form, and admin controls."""

    def test_01_homepage_portal_design_accessibility_and_sections(self):
        from django.core.management import call_command

        call_command('seed_portal_ui')
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        # Design & Typography
        self.assertContains(res, 'tricolour-strip')
        self.assertContains(res, 'Merriweather')
        self.assertContains(res, 'Source Sans 3')
        self.assertContains(res, '/static/css/india-portal.css')
        self.assertContains(res, '/static/js/india-portal.js')
        self.assertContains(res, '/static/js/national-images.js')
        # Accessibility utility controls
        self.assertContains(res, 'Skip to main content')
        self.assertContains(res, 'data-font-btn="sm"')
        self.assertContains(res, 'id="contrastToggleBtn"')
        self.assertContains(res, 'id="themeToggleBtn"')
        self.assertContains(res, 'id="portalLanguageSelect"')
        # Slideshow (non-autoplay) & Ticker
        self.assertContains(res, 'id="portalHeroSlider"')
        self.assertContains(res, 'id="heroPrevBtn"')
        self.assertContains(res, 'id="heroNextBtn"')
        self.assertContains(res, 'id="tickerToggleBtn"')
        # Core National Sections & Helplines
        self.assertContains(res, 'id="statesDirectoryGrid"')
        self.assertContains(res, 'id="homepage-trip-planner"')
        self.assertContains(res, 'id="homepageIndiaMapPreview"')
        self.assertContains(res, '1800-11-1363')
        self.assertContains(res, '1800-425-4747')
        self.assertContains(res, 'https://indianvisaonline.gov.in/')

    def test_02_all_portal_info_and_policy_routes_return_200(self):
        for route in [
            '/experiences/',
            '/plan-your-visit/',
            '/helpline/',
            '/contact/',
            '/privacy-policy/',
            '/terms/',
            '/accessibility/',
            '/disclaimer/',
            '/help/',
        ]:
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200, f'Expected 200 for {route}, got {res.status_code}')

    def test_03_contact_form_validation_and_persistence(self):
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

    def test_04_portal_announcement_admin_restricted_to_staff(self):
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

