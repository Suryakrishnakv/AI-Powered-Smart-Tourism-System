from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from analytics.models import AdminAuditLog
from core.models import VerificationStatus
from destinations.models import (
    Destination,
    District,
    FavoriteDestination,
    SavedTrip,
    SavedTripStop,
    StateOrUT,
)
from destinations.services.andhra_pradesh import (
    get_andhra_pradesh_coverage_report,
    import_andhra_pradesh_destinations,
)

EXPECTED_AP_DISTRICTS = [
    'Alluri Sitharama Raju', 'Anakapalli', 'Ananthapuramu', 'Annamayya',
    'Bapatla', 'Chittoor', 'Dr. B.R. Ambedkar Konaseema', 'East Godavari',
    'Eluru', 'Guntur', 'Kakinada', 'Krishna', 'Kurnool', 'Markapuram',
    'Nandyal', 'NTR', 'Palnadu', 'Parvathipuram Manyam', 'Polavaram',
    'Prakasam', 'Sri Potti Sriramulu Nellore', 'Sri Sathya Sai', 'Srikakulam',
    'Tirupati', 'Visakhapatnam', 'Vizianagaram', 'West Godavari', 'YSR Kadapa',
]


class AndhraPradeshTourismTests(TestCase):
    """Verify Andhra Pradesh 28-district geography, documented places import, null-GPS safety, UI, and Admin dashboard."""

    @classmethod
    def setUpTestData(cls):
        call_command('seed_india_geography')
        call_command('import_thiruvananthapuram_destinations')
        call_command('sync_structured_tourism_data')
        call_command('import_all_india_districts')
        call_command('import_andhra_pradesh_destinations')

    def test_01_all_28_ap_districts_and_zero_duplicates(self):
        ap = StateOrUT.objects.get(code='AP')
        self.assertEqual(ap.name, 'Andhra Pradesh')
        ap_districts = District.objects.filter(state=ap)
        self.assertEqual(ap_districts.count(), 28)
        for dname in EXPECTED_AP_DISTRICTS:
            self.assertTrue(
                ap_districts.filter(name=dname).exists(),
                f'Missing official AP district: {dname}',
            )

        nellore = ap_districts.get(name='Sri Potti Sriramulu Nellore')
        self.assertEqual(nellore.slug, 'nellore-ap')
        self.assertTrue(ap_districts.filter(name='Markapuram').exists())
        self.assertTrue(ap_districts.filter(name='Polavaram').exists())

        # Re-running importer must remain strictly idempotent
        second_run = import_andhra_pradesh_destinations(source_format='json')
        self.assertEqual(second_run['created'], 0)
        self.assertEqual(second_run['skipped_bad_coords'], 0)
        self.assertEqual(second_run['unknown_districts'], [])

        # Existing Kerala baseline must remain untouched
        self.assertEqual(District.objects.filter(state__code='KL').count(), 14)

    def test_02_honest_gps_verification_and_research_flags(self):
        report = get_andhra_pradesh_coverage_report()
        self.assertEqual(report['total_districts'], 28)
        self.assertGreaterEqual(report['total_destinations'], 150)
        self.assertEqual(len(report['duplicate_candidates']), 0)
        self.assertGreater(report['verified_records'], 0)
        self.assertGreater(report['pending_records'], 0)
        self.assertEqual(report['districts_50_plus'], 0)
        self.assertEqual(report['districts_below_target'], 28)

        # Verify no PENDING missing-GPS record was marked VERIFIED
        bad_verified = Destination.objects.filter(
            state__code='AP',
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
            latitude__isnull=True,
        ).count()
        self.assertEqual(bad_verified, 0)

        # Verify all VERIFIED AP coordinates sit cleanly within AP geographic bounds
        for dest in Destination.objects.filter(state__code='AP', latitude__isnull=False):
            self.assertGreaterEqual(float(dest.latitude), 12.50)
            self.assertLessEqual(float(dest.latitude), 19.30)
            self.assertGreaterEqual(float(dest.longitude), 76.50)
            self.assertLessEqual(float(dest.longitude), 85.00)

        for dist in District.objects.filter(state__code='AP'):
            self.assertTrue(dist.requires_additional_research)

    def test_03_state_district_destination_search_and_map_views_with_null_gps_safety(self):
        # State page + category filter + keyword search
        res_state = self.client.get('/destinations/in/andhra-pradesh/')
        self.assertEqual(res_state.status_code, 200)
        self.assertContains(res_state, 'Andhra Pradesh Tourism')
        self.assertContains(res_state, 'Markapuram')
        self.assertContains(res_state, 'Tourism Category Explorer')

        res_cat = self.client.get('/destinations/in/andhra-pradesh/?cat=temples')
        self.assertEqual(res_cat.status_code, 200)

        # District page with GPS-verified + pending entries (Visakhapatnam)
        visakha = District.objects.get(state__code='AP', name='Visakhapatnam')
        res_visakha = self.client.get(f'/destinations/{visakha.slug}/')
        self.assertEqual(res_visakha.status_code, 200)
        self.assertContains(res_visakha, 'RK Beach')

        # District page where records have missing GPS (Prakasam / Srikakulam)
        prakasam = District.objects.get(state__code='AP', name='Prakasam')
        res_prakasam = self.client.get(f'/destinations/{prakasam.slug}/')
        self.assertEqual(res_prakasam.status_code, 200)

        # Verified destination detail page
        verified_dest = Destination.objects.filter(
            state__code='AP', latitude__isnull=False
        ).first()
        res_vdetail = self.client.get(verified_dest.get_absolute_url())
        self.assertEqual(res_vdetail.status_code, 200)

        # Pending destination detail page (missing GPS) must render cleanly without 500
        pending_dest = Destination.objects.filter(
            state__code='AP', latitude__isnull=True
        ).first()
        self.assertIsNotNone(pending_dest)
        res_pdetail = self.client.get(pending_dest.get_absolute_url())
        self.assertEqual(res_pdetail.status_code, 200)
        self.assertContains(res_pdetail, 'GPS Coordinates Pending Verification')

        # Search + GPS filter + Map + Nearby JSON APIs must handle null-GPS AP rows safely
        self.assertEqual(self.client.get('/destinations/search/?state=andhra-pradesh').status_code, 200)
        self.assertEqual(
            self.client.get('/destinations/search/?state=andhra-pradesh&lat=17.6868&lng=83.2185&radius=200').status_code,
            200,
        )
        self.assertEqual(self.client.get('/destinations/india-map/?state=andhra-pradesh').status_code, 200)
        self.assertEqual(self.client.get('/destinations/api/destinations/?state=andhra-pradesh&status=all').status_code, 200)
        self.assertEqual(
            self.client.get('/destinations/api/nearby/?lat=17.6868&lng=83.2185&radius=50&status=all').status_code,
            200,
        )

    def test_04_tourist_wishlist_and_saved_trip_with_pending_gps_destination(self):
        User = get_user_model()
        tourist = User.objects.create_user(username='ap_tourist', email='aptour@example.com', password='Password@123')
        self.client.force_login(tourist)

        dest_verified = Destination.objects.filter(state__code='AP', latitude__isnull=False).first()
        dest_pending = Destination.objects.filter(state__code='AP', latitude__isnull=True).first()

        fav_res = self.client.post(
            '/destinations/api/favorite/toggle/',
            data={'destination_id': dest_verified.id},
            content_type='application/json',
        )
        self.assertEqual(fav_res.status_code, 200)
        self.assertTrue(FavoriteDestination.objects.filter(user=tourist, destination=dest_verified).exists())

        trip = SavedTrip.objects.create(user=tourist, title='Coastal AP Test Trip')
        SavedTripStop.objects.create(trip=trip, destination=dest_verified, stop_order=1, day_number=1, day_stop_order=1)
        SavedTripStop.objects.create(trip=trip, destination=dest_pending, stop_order=2, day_number=1, day_stop_order=2)

        self.assertEqual(self.client.get('/destinations/api/trip/list/').status_code, 200)
        self.assertEqual(self.client.get(f'/destinations/trips/{trip.id}/').status_code, 200)
        self.assertEqual(self.client.get('/destinations/api/offline-bundle/').status_code, 200)

    def test_05_admin_andhra_pradesh_dashboard_auth_and_csv_export(self):
        User = get_user_model()
        tourist = User.objects.create_user(username='ap_nonstaff', email='apns@example.com', password='Password@123')
        self.client.force_login(tourist)
        self.assertEqual(self.client.get('/analytics/andhra-pradesh/').status_code, 403)
        self.assertEqual(self.client.get('/analytics/andhra-pradesh/export/').status_code, 403)

        staff = User.objects.create_superuser(username='ap_admin', email='apadm@example.com', password='Password@123')
        self.client.force_login(staff)

        res_dash = self.client.get('/analytics/andhra-pradesh/')
        self.assertEqual(res_dash.status_code, 200)
        self.assertContains(res_dash, 'Andhra Pradesh Tourism Coverage')
        self.assertContains(res_dash, 'Alluri Sitharama Raju')
        self.assertContains(res_dash, 'Needs Research')

        res_csv = self.client.get('/analytics/andhra-pradesh/export/')
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn('andhra_pradesh_district_inventory.csv', res_csv['Content-Disposition'])
        self.assertIn('District,Code,Headquarters,Total Destinations', res_csv.content.decode('utf-8'))
        self.assertTrue(
            AdminAuditLog.objects.filter(actor=staff, target_model='AndhraPradeshInventory').exists()
        )
