from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from destinations.models import District, StateOrUT
from destinations.services.geography import (
    check_missing_registry_districts,
    detect_district_duplicates,
    get_geographical_coverage_report,
)


class AllIndiaDistrictHierarchyTests(TestCase):
    """Verify complete 28 States, 8 UTs, 792 districts import, duplicate safety, search, and Admin coverage."""

    @classmethod
    def setUpTestData(cls):
        call_command('seed_india_geography')
        call_command('import_thiruvananthapuram_destinations')
        call_command('sync_structured_tourism_data')
        call_command('import_all_india_districts')

    def test_01_all_28_states_8_uts_and_complete_districts_imported_without_duplicates(self):
        self.assertEqual(StateOrUT.objects.filter(region_type='STATE').count(), 28)
        self.assertEqual(StateOrUT.objects.filter(region_type='UT').count(), 8)
        self.assertGreaterEqual(District.objects.count(), 790)
        self.assertEqual(District.objects.filter(state__code='KL').count(), 14)
        self.assertEqual(District.objects.filter(state__code='DL').count(), 13)
        self.assertEqual(District.objects.filter(state__code='NL').count(), 17)
        self.assertEqual(District.objects.filter(state__code='RJ').count(), 41)
        self.assertEqual(District.objects.filter(state__code='KA').count(), 31)
        self.assertEqual(len(detect_district_duplicates()), 0)
        self.assertEqual(len(check_missing_registry_districts()), 0)

    def test_02_states_directory_district_explorer_and_district_detail_pages(self):
        res_states = self.client.get('/destinations/states/')
        self.assertEqual(res_states.status_code, 200)
        self.assertContains(res_states, 'Nagaland')
        self.assertContains(res_states, 'Ladakh')

        res_nl = self.client.get('/destinations/in/nagaland/')
        self.assertEqual(res_nl.status_code, 200)
        self.assertContains(res_nl, 'Meluri')

        meluri = District.objects.get(state__code='NL', name='Meluri')
        res_mel = self.client.get(f'/destinations/{meluri.slug}/')
        self.assertEqual(res_mel.status_code, 200)
        self.assertContains(res_mel, 'District')
        self.assertContains(res_mel, 'of 17')
        self.assertContains(res_mel, 'No Curated Tourist Destination Entries Added Yet for Meluri')

    def test_03_national_search_supports_districts_and_former_names(self):
        res_alias = self.client.get('/destinations/search/?q=Allahabad')
        self.assertEqual(res_alias.status_code, 200)
        self.assertContains(res_alias, 'Prayagraj')

        res_meluri = self.client.get('/destinations/search/?q=Meluri')
        self.assertEqual(res_meluri.status_code, 200)
        self.assertContains(res_meluri, 'Meluri, NL')

    def test_04_geography_coverage_dashboard_auth_and_honest_metrics(self):
        User = get_user_model()
        tourist = User.objects.create_user(username='geo_t', email='gt@example.com', password='Password@123')
        self.client.force_login(tourist)
        self.assertEqual(self.client.get('/analytics/geography/').status_code, 403)

        staff = User.objects.create_superuser(username='geo_admin', email='ga@example.com', password='Password@123')
        self.client.force_login(staff)
        res = self.client.get('/analytics/geography/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'All-India Geographical Management')

        report = get_geographical_coverage_report()
        self.assertLess(report['overall_tourism_coverage_pct'], 100.0)
        self.assertGreater(report['districts_without_destinations'], 0)
