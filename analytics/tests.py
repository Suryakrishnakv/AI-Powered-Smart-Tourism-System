import datetime
import io
import json
import zipfile
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accommodations.models import Accommodation, AccommodationCategory, AccommodationVerificationStatus
from analytics.models import AdminAuditLog, DestinationViewStat
from core.models import VerificationStatus
from destinations.models import (
    Category,
    Destination,
    District,
    FavoriteDestination,
    SavedTrip,
    SavedTripStop,
    TransportHub,
)
from safety.models import EmergencyService, FestivalEvent, SafetyVerificationStatus

User = get_user_model()


class Phase7AnalyticsAndPWATests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.district = District.objects.create(
            name='Ernakulam',
            slug='ernakulam',
            latitude=Decimal('9.981600'),
            longitude=Decimal('76.299900'),
        )
        cls.cat_beach = Category.objects.create(name='Beaches & Coastal', slug='beaches-and-coastal')
        cls.dest_verified = Destination.objects.create(
            name='Cherai Beach Phase7',
            slug='cherai-beach-phase7',
            district=cls.district,
            category=cls.cat_beach,
            latitude=Decimal('10.141600'),
            longitude=Decimal('76.178300'),
            short_description='Golden shoreline in Vypin island.',
            verification_status=VerificationStatus.VERIFIED,
            source_name='Kerala Tourism Official',
        )
        cls.dest_pending = Destination.objects.create(
            name='Munambam Point Draft',
            slug='munambam-point-draft',
            district=cls.district,
            category=cls.cat_beach,
            latitude=Decimal('10.180000'),
            longitude=Decimal('76.171000'),
            short_description='Pending review site.',
            verification_status=VerificationStatus.PENDING,
            source_name='',
        )
        cls.hub_incomplete = TransportHub.objects.create(
            name='Vypin Ferry Stand',
            district=cls.district,
            hub_type=TransportHub.HubType.FERRY_JETTY,
            latitude=Decimal('9.969000'),
            longitude=Decimal('76.244000'),
            source_name='SWTD Kerala',
            verification_status=VerificationStatus.VERIFIED,
        )
        cls.stay_cat = AccommodationCategory.objects.create(name='Hotel', slug='hotel')
        cls.stay_incomplete = Accommodation.objects.create(
            name='Marine Drive Heritage Stay',
            slug='marine-drive-heritage-stay',
            category=cls.stay_cat,
            district=cls.district,
            latitude=Decimal('9.980000'),
            longitude=Decimal('76.275000'),
            description='Heritage property.',
            source_name='DTPC Ernakulam',
            verification_status=AccommodationVerificationStatus.VERIFIED,
        )
        cls.emerg = EmergencyService.objects.create(
            organization_name='Fort Kochi Coastal Police',
            category=EmergencyService.ServiceCategory.COASTAL_MARINE,
            district=cls.district,
            phone_number='0484-2215055',
            latitude=Decimal('9.966000'),
            longitude=Decimal('76.242000'),
            source_name='Kerala Police',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        cls.festival = FestivalEvent.objects.create(
            name='Cochin Carnival Test',
            slug='cochin-carnival-test-p7',
            district=cls.district,
            location_name='Fort Kochi',
            latitude=Decimal('9.965800'),
            longitude=Decimal('76.242100'),
            category=FestivalEvent.EventCategory.DISTRICT_TOURISM,
            description='Year-end festival.',
            start_date=datetime.date(2026, 12, 25),
            end_date=datetime.date(2026, 12, 31),
            active_months=[12],
            dates_confirmed=True,
            organizing_authority='DTPC',
            source_name='Kerala Tourism',
            verification_status=SafetyVerificationStatus.VERIFIED,
        )
        cls.tourist = User.objects.create_user(
            username='phase7_tourist',
            email='tourist7@example.com',
            password='TouristPassword!99',
        )
        cls.admin_user = User.objects.create_user(
            username='phase7_admin@example.com',
            email='phase7_admin@example.com',
            password='AdminTestPassword!99',
            is_staff=True,
            is_superuser=True,
        )
        FavoriteDestination.objects.create(user=cls.tourist, destination=cls.dest_verified)
        cls.trip = SavedTrip.objects.create(
            user=cls.tourist,
            title='Ernakulam Coast Tour',
            trip_status=SavedTrip.TripStatus.COMPLETED,
            total_distance_km=Decimal('24.50'),
        )
        SavedTripStop.objects.create(
            trip=cls.trip, destination=cls.dest_verified, day_number=1, day_stop_order=1, stop_order=1
        )

    def setUp(self):
        self.client = Client()

    def test_01_configure_admin_command_idempotent_and_safe(self):
        test_pass = 'TempAdminSetup!2026'
        out = io.StringIO()
        call_command(
            'configure_admin',
            email='configured_admin@example.com',
            username='configured_admin@example.com',
            password=test_pass,
            stdout=out,
        )
        admin_obj = User.objects.get(email='configured_admin@example.com')
        self.assertTrue(admin_obj.is_staff)
        self.assertTrue(admin_obj.is_superuser)
        self.assertTrue(admin_obj.check_password(test_pass))
        # Existing tourist must remain untouched & non-staff
        self.tourist.refresh_from_db()
        self.assertFalse(self.tourist.is_staff)

        # Re-run with updated password; ensure no duplicates created
        new_pass = 'UpdatedAdminSetup!2026'
        call_command(
            'configure_admin',
            email='configured_admin@example.com',
            username='configured_admin@example.com',
            password=new_pass,
            stdout=out,
        )
        self.assertEqual(User.objects.filter(email='configured_admin@example.com').count(), 1)
        admin_obj.refresh_from_db()
        self.assertTrue(admin_obj.check_password(new_pass))

        # Verify Django admin login works via email
        self.assertTrue(self.client.login(username='configured_admin@example.com', password=new_pass))
        res_admin = self.client.get('/admin/')
        self.assertEqual(res_admin.status_code, 200)

    def test_02_admin_security_and_tourist_access_denied(self):
        admin_pages = [
            reverse('analytics:dashboard'),
            reverse('analytics:kerala_analytics'),
            reverse('analytics:admin_map'),
            reverse('analytics:data_quality'),
            reverse('analytics:reports'),
            reverse('analytics:export_report'),
            reverse('analytics:system_health'),
        ]
        # Anonymous redirects to login; API returns 401
        for url in admin_pages:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.get(reverse('analytics:api_summary')).status_code, 401)

        # Authenticated non-staff tourist receives explicit 403 Forbidden
        self.client.force_login(self.tourist)
        for url in admin_pages:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(reverse('analytics:api_summary')).status_code, 403)

    def test_03_dashboard_kerala_analytics_filters_and_view_tracking(self):
        # Simulate one real tourist visit to destination detail
        res_dest = self.client.get(self.dest_verified.get_absolute_url())
        self.assertEqual(res_dest.status_code, 200)
        stat = DestinationViewStat.objects.get(destination=self.dest_verified)
        self.assertEqual(stat.view_count, 1)

        self.client.force_login(self.admin_user)
        res_dash = self.client.get(reverse('analytics:dashboard'))
        self.assertEqual(res_dash.status_code, 200)
        self.assertContains(res_dash, 'Executive Tourism')

        res_an = self.client.get(reverse('analytics:kerala_analytics'))
        self.assertEqual(res_an.status_code, 200)
        self.assertContains(res_an, 'Ernakulam')
        self.assertContains(res_an, 'Cherai Beach Phase7')

        res_api = self.client.get(
            reverse('analytics:api_summary') + '?district=ernakulam&category=beaches-and-coastal'
        )
        self.assertEqual(res_api.status_code, 200)
        payload = res_api.json()['analytics']
        self.assertEqual(payload['destinations']['total'], 2)
        self.assertEqual(payload['trips']['completed'], 1)
        self.assertEqual(payload['tourists']['total'], 1)

    def test_04_admin_unified_map_and_data_quality_fixes(self):
        self.client.force_login(self.admin_user)
        res_map = self.client.get(reverse('analytics:admin_map'))
        self.assertEqual(res_map.status_code, 200)
        self.assertContains(res_map, 'Cherai Beach Phase7')
        self.assertContains(res_map, '/admin/destinations/destination/')

        res_dq = self.client.get(reverse('analytics:data_quality'))
        self.assertEqual(res_dq.status_code, 200)
        self.assertContains(res_dq, 'Munambam Point Draft')
        self.assertContains(res_dq, 'Vypin Ferry Stand')
        self.assertContains(res_dq, 'Marine Drive Heritage Stay')

        # Safe inline fix preserves record and logs AdminAuditLog
        res_fix = self.client.post(
            reverse('analytics:data_quality'),
            data={
                'action': 'fix_destination',
                'destination_id': str(self.dest_pending.id),
                'source_name': 'DTPC Ernakulam Official',
                'mark_status': VerificationStatus.PENDING,
            },
        )
        self.assertEqual(res_fix.status_code, 302)
        self.dest_pending.refresh_from_db()
        self.assertEqual(self.dest_pending.source_name, 'DTPC Ernakulam Official')
        self.assertTrue(
            AdminAuditLog.objects.filter(
                action_type=AdminAuditLog.ActionType.DATA_QUALITY_FIX,
                target_id=str(self.dest_pending.id),
            ).exists()
        )

    def test_05_reports_pdf_xlsx_csv_exports_and_pii_protection(self):
        self.client.force_login(self.admin_user)
        res_hub = self.client.get(reverse('analytics:reports'))
        self.assertEqual(res_hub.status_code, 200)

        # CSV export (tourist registrations must NOT expose emails or passwords)
        res_csv = self.client.get(reverse('analytics:export_report') + '?type=tourist_registrations&format=csv')
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn('text/csv', res_csv['Content-Type'])
        csv_text = res_csv.content.decode('utf-8-sig')
        self.assertNotIn('tourist7@example.com', csv_text)
        self.assertNotIn('TouristPassword', csv_text)

        # PDF export
        res_pdf = self.client.get(reverse('analytics:export_report') + '?type=district_wise&format=pdf')
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF'))

        # Excel .xlsx export (valid OOXML zip archive)
        res_xlsx = self.client.get(reverse('analytics:export_report') + '?type=tourism_summary&format=xlsx')
        self.assertEqual(res_xlsx.status_code, 200)
        self.assertIn('spreadsheetml.sheet', res_xlsx['Content-Type'])
        with zipfile.ZipFile(io.BytesIO(res_xlsx.content), 'r') as zf:
            names = zf.namelist()
            self.assertIn('xl/workbook.xml', names)
            self.assertIn('xl/worksheets/sheet1.xml', names)

        self.assertTrue(
            AdminAuditLog.objects.filter(action_type=AdminAuditLog.ActionType.REPORT_EXPORT).count() >= 3
        )

    def test_06_system_health_no_secrets_exposed(self):
        self.client.force_login(self.admin_user)
        res = self.client.get(reverse('analytics:system_health'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Connected')
        self.assertNotContains(res, settings.SECRET_KEY)

    def test_07_pwa_manifest_service_worker_and_offline_page(self):
        res_man = self.client.get(reverse('core:manifest'))
        self.assertEqual(res_man.status_code, 200)
        self.assertIn('application/manifest+json', res_man['Content-Type'])
        man = res_man.json()
        self.assertEqual(man['display'], 'standalone')
        self.assertTrue(len(man['icons']) >= 2)

        res_sw = self.client.get(reverse('core:sw'))
        self.assertEqual(res_sw.status_code, 200)
        self.assertIn('javascript', res_sw['Content-Type'])
        self.assertEqual(res_sw.headers.get('Service-Worker-Allowed'), '/')
        sw_src = res_sw.content.decode('utf-8')
        self.assertIn('/accounts/', sw_src)
        self.assertIn('openstreetmap.org', sw_src)

        res_off = self.client.get(reverse('core:offline'))
        self.assertEqual(res_off.status_code, 200)
        self.assertContains(res_off, '112')
        self.assertContains(res_off, 'never')

    def test_08_offline_bundle_dedup_and_conflict_sync(self):
        bundle_url = reverse('destinations:api_offline_bundle')
        sync_url = reverse('destinations:api_trip_sync')

        # Anonymous blocked
        self.assertEqual(self.client.get(bundle_url).status_code, 401)
        self.assertEqual(self.client.post(sync_url, data='{}', content_type='application/json').status_code, 401)

        self.client.force_login(self.tourist)
        res_bundle = self.client.get(bundle_url)
        self.assertEqual(res_bundle.status_code, 200)
        bdata = res_bundle.json()
        self.assertEqual(len(bdata['trips']), 1)
        self.assertEqual(bdata['trips'][0]['sync_version'], 1)

        # Idempotent new offline trip sync (retry must NOT create duplicate)
        create_payload = {
            'client_sync_id': 'device-trip-abc-1',
            'title': 'Offline Planned Trip Munnar',
            'notes': 'Draft created on mobile offline',
            'destination_ids': [self.dest_verified.id],
        }
        r1 = self.client.post(sync_url, data=json.dumps(create_payload), content_type='application/json')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()['results'][0]['status'], 'synced')

        r2 = self.client.post(sync_url, data=json.dumps(create_payload), content_type='application/json')
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()['results'][0]['status'], 'duplicate_skipped')
        self.assertEqual(SavedTrip.objects.filter(user=self.tourist, client_sync_id='device-trip-abc-1').count(), 1)

        # Conflict handling: advance server sync_version to 2, then send stale base_sync_version=1
        self.trip.sync_version = 2
        self.trip.notes = 'Fresh Server Note'
        self.trip.save(update_fields=['sync_version', 'notes'])

        stale_update = {
            'client_sync_id': 'stale-note-edit-1',
            'trip_id': self.trip.id,
            'base_sync_version': 1,
            'notes': 'Stale Offline Overwrite Attempt',
        }
        r_conflict = self.client.post(sync_url, data=json.dumps(stale_update), content_type='application/json')
        self.assertEqual(r_conflict.status_code, 409)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.notes, 'Fresh Server Note')

        # Valid up-to-date sync_version=2 succeeds and increments to 3
        fresh_update = {
            'client_sync_id': 'fresh-note-edit-2',
            'trip_id': self.trip.id,
            'base_sync_version': 2,
            'notes': 'Cleanly Merged Note',
        }
        r_ok = self.client.post(sync_url, data=json.dumps(fresh_update), content_type='application/json')
        self.assertEqual(r_ok.status_code, 200)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.notes, 'Cleanly Merged Note')
        self.assertEqual(self.trip.sync_version, 3)
