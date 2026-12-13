from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from core.models import VerificationStatus
from destinations.models import (
    Category,
    Country,
    Destination,
    District,
    DistrictDiscoveryAudit,
    StateOrUT,
)
from destinations.services.discovery_audit import (
    audit_existing_database,
    detect_duplicate_candidate,
    sync_district_discovery_audits,
)


class DiscoveryAuditAndSearchTests(TestCase):
    def setUp(self):
        self.country, _ = Country.objects.get_or_create(
            iso_code='IN',
            defaults={'name': 'India', 'slug': 'india', 'iso3_code': 'IND', 'source_name': 'Official'},
        )
        self.state, _ = StateOrUT.objects.get_or_create(
            code='AR',
            defaults={
                'country': self.country,
                'name': 'Arunachal Pradesh',
                'slug': 'arunachal-pradesh',
                'region_type': StateOrUT.RegionType.STATE,
                'source_name': 'Arunachal Tourism',
            },
        )
        self.district, _ = District.objects.get_or_create(
            state=self.state,
            name='Tawang',
            defaults={'slug': 'tawang-ar-test', 'headquarters': 'Tawang', 'source_name': 'Tawang Admin'},
        )
        self.cat_waterfall, _ = Category.objects.get_or_create(name='Waterfalls', defaults={'slug': 'waterfalls'})
        self.cat_temple, _ = Category.objects.get_or_create(name='Temples', defaults={'slug': 'temples'})

        self.major_spot = Destination.objects.create(
            name='Tawang Monastery',
            alternative_name='Galden Namgey Lhatse',
            local_language_name='རྟ་དབང་དགོན་པ།',
            slug='tawang-monastery-tawang',
            country=self.country,
            state=self.state,
            district=self.district,
            category=self.cat_temple,
            subcategory='Gelugpa Buddhist Monastery',
            attraction_type=Destination.AttractionType.MAJOR,
            short_description='Historic 17th century monastery in Tawang.',
            detailed_description='Largest monastery in India overlooking Tawang valley.',
            tourist_significance='Major Himalayan monastic heritage center.',
            village_locality='Tawang',
            latitude=27.5861,
            longitude=91.8579,
            source_name='Tawang Tourism',
            source_url='https://tawang.nic.in/',
            research_source_urls='https://tawang.nic.in/\nhttps://arunachaltourism.com/',
            verification_status=VerificationStatus.VERIFIED,
        )
        self.hidden_spot = Destination.objects.create(
            name='Chumi Gyatse Falls',
            alternative_name='108 Waterfalls Tsechu',
            slug='chumi-gyatse-falls-tawang',
            country=self.country,
            state=self.state,
            district=self.district,
            category=self.cat_waterfall,
            subcategory='Sacred Mountain Cascade',
            attraction_type=Destination.AttractionType.HIDDEN_GEM,
            short_description='Sacred waterfall cluster near Yangtse border.',
            detailed_description='Sacred cascade revered in Himalayan Buddhism.',
            village_locality='Zemithang / Yangtse',
            latitude=27.7812,
            longitude=91.9301,
            source_name='Wikipedia & Arunachal Tourism',
            source_url='https://en.wikipedia.org/wiki/Chumi_Gyatse_Falls',
            verification_status=VerificationStatus.VERIFIED,
        )

    def test_duplicate_detector_catches_alt_and_local_names_and_allows_distinct_places(self):
        existing = [self.major_spot, self.hidden_spot]
        # Matches alternative_name
        dup1 = detect_duplicate_candidate(existing, 'Galden Namgey Lhatse')
        self.assertEqual(dup1, self.major_spot)
        # Matches proximity < 80m
        dup2 = detect_duplicate_candidate(existing, 'Monastery Courtyard', lat=27.5862, lng=91.8579)
        self.assertEqual(dup2, self.major_spot)
        # Distinct waterfall viewpoint > 80m away is NOT treated as duplicate
        distinct = detect_duplicate_candidate(
            existing, 'Bap Teng Kang Waterfall Viewpoint', lat=27.6100, lng=91.8900
        )
        self.assertIsNone(distinct)

    def test_audit_sync_and_missing_places_honesty(self):
        summary = audit_existing_database('arunachal-pradesh')
        self.assertEqual(summary['total_destinations'], 2)
        self.assertEqual(len(summary['out_of_state_coords']), 0)
        audits = sync_district_discovery_audits(state_slug='arunachal-pradesh')
        self.assertEqual(len(audits), 1)
        audit = DistrictDiscoveryAudit.objects.get(district=self.district)
        self.assertEqual(audit.existing_count, 2)
        self.assertEqual(audit.famous_present, 1)
        self.assertEqual(audit.lesser_known_present, 1)
        self.assertEqual(audit.coverage_status, DistrictDiscoveryAudit.CoverageStatus.NEEDS_MORE_RESEARCH)

    def test_advanced_search_and_detail_related_nearby(self):
        client = Client()
        # Filter by HIDDEN_GEM
        res = client.get(reverse('destinations:india_search'), {'attraction_type': 'HIDDEN_GEM'})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Chumi Gyatse Falls')
        self.assertNotContains(res, 'Tawang Monastery')

        # Search by alternative_name & local_language_name & locality
        res_alt = client.get(reverse('destinations:india_search'), {'q': 'Galden Namgey'})
        self.assertContains(res_alt, 'Tawang Monastery')
        res_loc = client.get(reverse('destinations:india_search'), {'locality': 'Zemithang'})
        self.assertContains(res_loc, 'Chumi Gyatse Falls')

        # Detail view includes nearby_with_dist and research_links
        det = client.get(reverse('destinations:destination_detail', args=[self.district.slug, self.major_spot.slug]))
        self.assertEqual(det.status_code, 200)
        self.assertContains(det, 'Nearby Places')
        self.assertContains(det, 'Chumi Gyatse Falls')
        self.assertContains(det, 'Gelugpa Buddhist Monastery')

    def test_admin_progress_dashboard_renders_audit_table(self):
        User = get_user_model()
        admin = User.objects.create_superuser('admin_audit_test', 'admin@test.local', 'StrongPass!123')
        sync_district_discovery_audits()
        client = Client()
        client.force_login(admin)
        resp = client.get(reverse('analytics:national_progress'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'District-Wise Missing Places Audit')
        self.assertContains(resp, 'Tawang')
