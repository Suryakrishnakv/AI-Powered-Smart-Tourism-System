from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from core.models import VerificationStatus
from destinations.models import Destination, District, ImportBatch, StateOrUT, StateProgress
from destinations.services.state_importer import (
    get_national_progress_report,
    import_state_destinations,
)


class NationalProgressAndImporterTests(TestCase):
    """Verify Master Progress Tracker, ImportBatch, cross-state validation, idempotency, and RBAC."""

    @classmethod
    def setUpTestData(cls):
        call_command('seed_india_geography')
        call_command('import_all_india_districts')

    def test_01_national_importer_idempotency_validation_and_batches(self):
        sample_rows = [
            {
                'name': 'Test Genuine Fort Heritage',
                'district': 'Patna',
                'category': 'Forts',
                'latitude': 25.612,
                'longitude': 85.144,
                'source_url': 'https://en.wikipedia.org/wiki/Patna',
                'image_url': 'https://upload.wikimedia.org/wikipedia/commons/example.jpg',
                'short_description': 'Historic monument in Patna, Bihar.',
            },
            {
                # Cross-state invalid coordinate (located in Kerala instead of Bihar) must be skipped
                'name': 'Wrong State Coord Place',
                'district': 'Patna',
                'category': 'Nature',
                'latitude': 8.524,
                'longitude': 76.936,
                'source_url': 'https://en.wikipedia.org/wiki/Example',
            },
            {
                # Missing GPS must remain strictly PENDING
                'name': 'Missing GPS Site Bihar',
                'district': 'Patna',
                'category': 'Temples',
                'latitude': None,
                'longitude': None,
                'source_url': 'https://en.wikipedia.org/wiki/Patna',
            },
        ]
        summary = import_state_destinations('BR', rows=sample_rows, file_path='test_bihar.json')
        self.assertEqual(summary['created'], 2)
        self.assertEqual(summary['skipped_bad_coords'], 1)

        # Idempotent re-run creates 0 duplicates
        rerun = import_state_destinations('BR', rows=sample_rows, file_path='test_bihar.json')
        self.assertEqual(rerun['created'], 0)
        self.assertEqual(rerun['reused'], 2)

        pending_dest = Destination.objects.get(state__code='BR', name='Missing GPS Site Bihar')
        self.assertEqual(pending_dest.verification_status, VerificationStatus.PENDING)
        self.assertIsNone(pending_dest.latitude)

        self.assertGreaterEqual(ImportBatch.objects.filter(state__code='BR').count(), 2)
        tracker = StateProgress.objects.get(state__code='BR')
        self.assertEqual(tracker.status, StateProgress.ProgressStatus.COMPLETED_WITH_PENDING)

    def test_02_national_progress_dashboard_rbac_and_honest_reporting(self):
        User = get_user_model()
        tourist = User.objects.create_user(username='np_tourist', email='npt@example.com', password='Password@123')
        self.client.force_login(tourist)
        self.assertEqual(self.client.get('/analytics/national-progress/').status_code, 403)

        staff = User.objects.create_superuser(username='np_admin', email='npa@example.com', password='Password@123')
        self.client.force_login(staff)
        res = self.client.get('/analytics/national-progress/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'All-India Master Tourism Expansion Progress')
        self.assertContains(res, 'Arunachal Pradesh')

        report = get_national_progress_report()
        self.assertEqual(report['total_states_uts'], 36)
        self.assertEqual(report['completed'], 0)
