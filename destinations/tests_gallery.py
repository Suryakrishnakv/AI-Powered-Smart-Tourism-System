from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from core.models import VerificationStatus
from destinations.models import Category, Country, Destination, DestinationImage, District, StateOrUT
from destinations.services.gallery_importer import get_gallery_coverage_report, import_gallery_records


class DestinationGalleryTests(TestCase):
    def setUp(self):
        self.country, _ = Country.objects.get_or_create(
            iso_code='IN',
            defaults={'name': 'India', 'slug': 'india', 'iso3_code': 'IND', 'source_name': 'Official'},
        )
        self.state, _ = StateOrUT.objects.get_or_create(
            code='UP',
            defaults={
                'country': self.country,
                'name': 'Uttar Pradesh',
                'slug': 'uttar-pradesh',
                'region_type': StateOrUT.RegionType.STATE,
                'source_name': 'UP Tourism',
            },
        )
        self.district, _ = District.objects.get_or_create(
            state=self.state,
            name='Agra',
            defaults={'slug': 'agra-test', 'headquarters': 'Agra', 'source_name': 'Agra Admin'},
        )
        self.category, _ = Category.objects.get_or_create(name='Historical Monuments', defaults={'slug': 'historical-monuments'})

        self.taj = Destination.objects.create(
            name='Taj Mahal Gallery Test',
            slug='taj-mahal-gallery-test',
            country=self.country,
            state=self.state,
            district=self.district,
            category=self.category,
            short_description='Ivory-white marble mausoleum on the Yamuna.',
            detailed_description='UNESCO World Heritage Monument in Agra.',
            main_image_url='https://upload.wikimedia.org/taj-front.jpg',
            source_name='ASI',
            source_url='https://asi.nic.in/',
            verification_status=VerificationStatus.VERIFIED,
            is_featured=True,
        )
        self.empty_dest = Destination.objects.create(
            name='Unphotographed Mound Test',
            slug='unphotographed-mound-test',
            country=self.country,
            state=self.state,
            district=self.district,
            category=self.category,
            short_description='Historical site awaiting photography.',
            detailed_description='Historical site awaiting verified images.',
            source_name='ASI',
            source_url='https://asi.nic.in/',
            verification_status=VerificationStatus.PENDING,
        )

        self.img1 = DestinationImage.objects.create(
            destination=self.taj,
            image_url='https://upload.wikimedia.org/taj-front.jpg',
            title='Taj Mahal Front Facade',
            caption='South reflecting pool view',
            source_name='Wikimedia Commons',
            photographer_attribution='Photographer One',
            display_order=1,
            is_primary=True,
            is_verified=True,
        )
        self.img2 = DestinationImage.objects.create(
            destination=self.taj,
            image_url='https://upload.wikimedia.org/taj-garden.jpg',
            title='Charbagh Gardens Perspective',
            caption='Symmetric Mughal gardens at sunrise',
            source_name='Wikimedia Commons',
            photographer_attribution='Photographer Two',
            display_order=2,
            is_primary=False,
            is_verified=True,
        )
        self.img3 = DestinationImage.objects.create(
            destination=self.taj,
            image_url='https://upload.wikimedia.org/taj-yamuna.jpg',
            title='Yamuna Riverside View',
            caption='Rear marble terrace along Yamuna River',
            source_name='Wikimedia Commons',
            photographer_attribution='Photographer Three',
            display_order=3,
            is_primary=False,
            is_verified=True,
        )

    def test_listing_pages_show_primary_only_and_hide_gallery(self):
        c = Client()
        for url in [
            reverse('destinations:state_detail', args=[self.state.slug]),
            reverse('destinations:district_list', args=[self.district.slug]),
            reverse('destinations:india_search') + f'?state={self.state.slug}',
        ]:
            resp = c.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'https://upload.wikimedia.org/taj-front.jpg')
            self.assertNotContains(resp, 'https://upload.wikimedia.org/taj-garden.jpg')
            self.assertNotContains(resp, 'destGalleryLightbox')

    def test_detail_page_renders_full_gallery_lightbox_and_placeholder_when_empty(self):
        c = Client()
        resp = c.get(reverse('destinations:destination_detail', args=[self.district.slug, self.taj.slug]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Destination Photo Gallery (3)')
        self.assertContains(resp, 'Verified Multi-Image Gallery')
        self.assertContains(resp, 'https://upload.wikimedia.org/taj-front.jpg')
        self.assertContains(resp, 'https://upload.wikimedia.org/taj-garden.jpg')
        self.assertContains(resp, 'https://upload.wikimedia.org/taj-yamuna.jpg')
        self.assertContains(resp, 'id="destGalleryLightbox"')
        self.assertContains(resp, 'Photographer Two')
        self.assertNotContains(resp, 'unrelated-other-place.jpg')

        empty_resp = c.get(reverse('destinations:destination_detail', args=[self.district.slug, self.empty_dest.slug]))
        self.assertEqual(empty_resp.status_code, 200)
        self.assertContains(empty_resp, 'No verified gallery photographs are currently linked')

    def test_primary_uniqueness_duplicate_rejection_and_upload_validation(self):
        # Promoting img2 clears is_primary on img1
        self.img2.is_primary = True
        self.img2.save()
        self.img1.refresh_from_db()
        self.assertFalse(self.img1.is_primary)
        self.taj.refresh_from_db()
        self.assertEqual(self.taj.main_image_url, 'https://upload.wikimedia.org/taj-garden.jpg')

        # Duplicate URL on same destination raises ValidationError
        dup = DestinationImage(destination=self.taj, image_url='https://upload.wikimedia.org/taj-front.jpg')
        with self.assertRaises(ValidationError):
            dup.full_clean()

        # Disallowed file extension fails clean()
        bad_file = SimpleUploadedFile('script.exe', b'badbytes', content_type='application/octet-stream')
        bad_img = DestinationImage(destination=self.taj, image=bad_file)
        with self.assertRaises(ValidationError):
            bad_img.full_clean()

        # Idempotent import skips already attached URL
        res = import_gallery_records([{
            'destination_slug': self.taj.slug,
            'image_url': 'https://upload.wikimedia.org/taj-front.jpg',
            'caption': 'Duplicate test',
        }])
        self.assertEqual(res['created'], 0)
        self.assertEqual(res['reused'], 1)

    def test_gallery_coverage_permissions_and_admin_management(self):
        User = get_user_model()
        tourist = User.objects.create_user('tourist_gallery', 't@test.local', 'Pass12345!')
        admin = User.objects.create_superuser('admin_gallery', 'a@test.local', 'AdminPass123!')

        c = Client()
        c.force_login(tourist)
        blocked = c.get(reverse('analytics:gallery_coverage'))
        self.assertIn(blocked.status_code, (302, 403))

        c.force_login(admin)
        ok = c.get(reverse('analytics:gallery_coverage'))
        self.assertEqual(ok.status_code, 200)
        self.assertContains(ok, 'Gallery Coverage')

        post_resp = c.post(reverse('analytics:gallery_coverage'), {
            'action': 'add_image',
            'destination_id': self.empty_dest.id,
            'image_url': 'https://upload.wikimedia.org/mound-added.jpg',
            'title': 'Archaeological View',
            'caption': 'East entrance excavation view',
            'source_name': 'ASI Archive',
            'is_primary': 'on',
            'is_verified': 'on',
        })
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(self.empty_dest.gallery_images.count(), 1)
        rep = get_gallery_coverage_report()
        self.assertGreaterEqual(rep['total_gallery_images'], 4)
