from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import (
    HomepageHeroSlide,
    PopularHighlightConfig,
    PortalAnnouncement,
    PortalSettings,
)
from destinations.models import Destination


def get_default_slides():
    """Return authoritative default 5-slide national portal hero showcase configuration."""
    return [
        {
            'title': 'Taj Mahal & Agra Heritage Corridor',
            'subtitle': 'Explore India’s iconic marble mausoleum along the Yamuna River with verified visitor guidance, timings, and nearby circuit routes.',
            'location_label': 'Agra, Uttar Pradesh',
            'badge_text': 'UNESCO World Heritage',
            'image_key': 'taj-mahal',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Taj_Mahal_(Edited).jpeg?width=1600',
            'fallback_svg': '/static/images/fallbacks/historical-places-and-museums.svg',
            'cta_label': 'Explore Heritage',
            'cta_url': '/destinations/in/uttar-pradesh/',
            'display_order': 1,
        },
        {
            'title': 'Himalayan Landscapes of Ladakh',
            'subtitle': 'High-altitude passes, Pangong Tso, and centuries-old monasteries paired with live mountain weather and travel preparedness alerts.',
            'location_label': 'Leh & Pangong, Ladakh (UT)',
            'badge_text': 'Himalayan Circuit',
            'image_key': 'ladakh',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Pangong_lake.jpg?width=1600',
            'fallback_svg': '/static/images/fallbacks/hill-stations-and-nature.svg',
            'cta_label': 'Plan Himalayan Trip',
            'cta_url': '/destinations/in/ladakh/',
            'display_order': 2,
        },
        {
            'title': 'Kerala Backwaters & Houseboat Waterways',
            'subtitle': 'Full 14-district verified coverage featuring Alappuzha, Kumarakom, Munnar hills, beaches, and sustainable ecotourism trails.',
            'location_label': 'Alappuzha, Kerala',
            'badge_text': '14 Districts Verified',
            'image_key': 'kerala-backwaters',
            'image_url': 'https://upload.wikimedia.org/wikipedia/commons/8/88/House_Boat_in_morning%2C_Alappuzha%2C_Kerala.jpg',
            'fallback_svg': '/static/images/fallbacks/dams-lakes-and-backwaters.svg',
            'cta_label': 'Discover Kerala',
            'cta_url': '/destinations/in/kerala/',
            'display_order': 3,
        },
        {
            'title': 'Royal Forts & Desert Heritage of Rajasthan',
            'subtitle': 'Discover Jaipur’s Amber Fort, Jaisalmer’s golden sandstone citadel, Udaipur’s lakes, and vibrant living craft traditions.',
            'location_label': 'Jaipur & Jaisalmer, Rajasthan',
            'badge_text': 'Royal & Desert Architecture',
            'image_key': 'rajasthan',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fb/20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg/960px-20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg',
            'fallback_svg': '/static/images/fallbacks/historical-places-and-museums.svg',
            'cta_label': 'Explore Rajasthan',
            'cta_url': '/destinations/in/rajasthan/',
            'display_order': 4,
        },
        {
            'title': 'Golden Beaches & Coastal Heritage of Goa',
            'subtitle': 'Explore historic Fort Aguada, serene southern coves, Portuguese-era quarters, and coastal monsoon safety bulletins.',
            'location_label': 'North & South Goa',
            'badge_text': 'Coastal Paradise',
            'image_key': 'goa',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9c/Palolem_Beach%2C_South_Goa.jpg/1280px-Palolem_Beach%2C_South_Goa.jpg',
            'fallback_svg': '/static/images/fallbacks/beaches-and-coastal.svg',
            'cta_label': 'View Goa Coast',
            'cta_url': '/destinations/in/goa/',
            'display_order': 5,
        },
    ]


def get_default_popular_highlights():
    """Return 8 national highlight card definitions linking cleanly to verified DB records when available."""
    return [
        {
            'title': 'Taj Mahal',
            'state_label': 'Uttar Pradesh',
            'category_label': 'Heritage',
            'summary': '17th-century white marble UNESCO monument on the Yamuna riverbank in Agra.',
            'dest_slug': 'taj-mahal-unesco-up',
            'image_key': 'taj-mahal',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Taj_Mahal_(Edited).jpeg?width=960',
            'fallback_svg': '/static/images/fallbacks/historical-places-and-museums.svg',
            'target_url': '/destinations/search/?q=Taj+Mahal',
            'display_order': 1,
        },
        {
            'title': 'Ladakh Himalayas & Pangong Tso',
            'state_label': 'Ladakh (UT)',
            'category_label': 'Adventure & Mountains',
            'summary': 'High-altitude Himalayan passes, alpine lake vistas, and Leh heritage palaces.',
            'dest_slug': 'pangong-tso-leh-palace-heritage-sector-la',
            'image_key': 'ladakh',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Pangong_lake.jpg?width=960',
            'fallback_svg': '/static/images/fallbacks/hill-stations-and-nature.svg',
            'target_url': '/destinations/in/ladakh/',
            'display_order': 2,
        },
        {
            'title': 'Kerala Backwaters',
            'state_label': 'Kerala',
            'category_label': 'Backwaters & Waterways',
            'summary': 'Tranquil Vembanad canals, traditional houseboat routes, and lakeside villages.',
            'dest_slug': 'alappuzha-backwater-tourist-centre-terminal',
            'image_key': 'kerala-backwaters',
            'image_url': 'https://upload.wikimedia.org/wikipedia/commons/8/88/House_Boat_in_morning%2C_Alappuzha%2C_Kerala.jpg',
            'fallback_svg': '/static/images/fallbacks/dams-lakes-and-backwaters.svg',
            'target_url': '/destinations/alappuzha/',
            'display_order': 3,
        },
        {
            'title': 'Rajasthan Heritage & Amber Fort',
            'state_label': 'Rajasthan',
            'category_label': 'Forts & Desert Culture',
            'summary': 'Historic Rajput hill forts, stepwells, desert citadels, and royal courtyards.',
            'dest_slug': 'amber-fort-maota-lake-rj',
            'image_key': 'rajasthan',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fb/20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg/960px-20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg',
            'fallback_svg': '/static/images/fallbacks/historical-places-and-museums.svg',
            'target_url': '/destinations/in/rajasthan/',
            'display_order': 4,
        },
        {
            'title': 'Goa Beaches & Fort Aguada',
            'state_label': 'Goa',
            'category_label': 'Coastal & Beaches',
            'summary': 'Sunlit Konkan shores, heritage coastal forts, and seasonal coastal guidance.',
            'dest_slug': 'fort-aguada-sinquerim-coast-ga',
            'image_key': 'goa',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Palolem_beach_goa.jpg?width=960',
            'fallback_svg': '/static/images/fallbacks/beaches-and-coastal.svg',
            'target_url': '/destinations/in/goa/',
            'display_order': 5,
        },
        {
            'title': 'Tamil Nadu Dravidian Temples',
            'state_label': 'Tamil Nadu',
            'category_label': 'Spiritual & Architecture',
            'summary': 'Monumental Chola and Pandya stone gopurams across Madurai and Thanjavur.',
            'dest_slug': 'brihadisvara-temple-unesco-tn',
            'image_key': 'meenakshi-temple',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Madurai_Meenakshi_temple.jpg?width=960',
            'fallback_svg': '/static/images/fallbacks/temples-and-religious.svg',
            'target_url': '/destinations/in/tamil-nadu/',
            'display_order': 6,
        },
        {
            'title': 'Munnar Tea Hills',
            'state_label': 'Kerala',
            'category_label': 'Hill Stations & Tea Estates',
            'summary': 'Western Ghats mist-clad ridges, rolling tea estates, and Eravikulam habitats.',
            'dest_slug': 'munnar-hill-station',
            'image_key': 'munnar',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Munnar_Tea_Plantations-WUS07343-Pano.jpg/1280px-Munnar_Tea_Plantations-WUS07343-Pano.jpg',
            'fallback_svg': '/static/images/fallbacks/hill-stations-and-nature.svg',
            'target_url': '/destinations/idukki/',
            'display_order': 7,
        },
        {
            'title': 'Varanasi Ghats',
            'state_label': 'Uttar Pradesh',
            'category_label': 'Riverfront & Cultural Heritage',
            'summary': 'Ancient Ganga riverfront ghats, evening aarti traditions, and heritage lanes.',
            'dest_slug': 'dashashwamedh-ghat-kashi-heritage-riverfront-up',
            'image_key': 'varanasi',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ad/Dasaswamedh_ghat-varanasi_india-andres_larin.jpg/960px-Dasaswamedh_ghat-varanasi_india-andres_larin.jpg',
            'fallback_svg': '/static/images/fallbacks/temples-and-religious.svg',
            'target_url': '/destinations/search/?q=Varanasi',
            'display_order': 8,
        },
    ]


class Command(BaseCommand):
    help = 'Seed idempotent official-style portal settings, announcements, hero slides, and national highlights.'

    def handle(self, *args, **options):
        PortalSettings.objects.get_or_create(
            site_name='India Smart Tourism',
            defaults={
                'site_tagline': 'Discover India, Plan Your Journey',
                'official_tourism_helpline': '1800-11-1363',
                'helpline_short_code': '1363',
                'kerala_helpline': '1800-425-4747',
                'emergency_number': '112',
                'last_updated_display': timezone.localdate(),
            },
        )

        if not HomepageHeroSlide.objects.exists():
            for row in get_default_slides():
                HomepageHeroSlide.objects.create(**row)

        if not PopularHighlightConfig.objects.exists():
            for row in get_default_popular_highlights():
                dest = Destination.objects.filter(slug=row['dest_slug']).first()
                PopularHighlightConfig.objects.create(
                    title=row['title'],
                    state_label=row['state_label'],
                    category_label=row['category_label'],
                    summary=row['summary'],
                    destination=dest,
                    image_key=row['image_key'],
                    image_url=row['image_url'],
                    fallback_svg=row['fallback_svg'],
                    target_url=row['target_url'],
                    display_order=row['display_order'],
                )

        if not PortalAnnouncement.objects.exists():
            notices = [
                {
                    'title': 'All 28 Indian States & 8 Union Territories covered alongside full 14-district Kerala database.',
                    'summary': 'Browse national destinations, transport hubs, weather conditions, and AI trip routes across India.',
                    'category': PortalAnnouncement.NoticeCategory.PORTAL,
                    'link_url': '/destinations/states/',
                    'is_sample_notice': False,
                    'priority_order': 1,
                },
                {
                    'title': 'Official Tourist Helpline 1800-11-1363 (or 1363) & National Emergency 112 available 24x7.',
                    'summary': 'Check state police, ambulance, coastal guard, and Kerala Tourism helpline 1800-425-4747 anytime.',
                    'category': PortalAnnouncement.NoticeCategory.ADVISORY,
                    'link_url': '/helpline/',
                    'is_sample_notice': False,
                    'priority_order': 2,
                },
                {
                    'title': 'Live Open-Meteo weather forecasts & disaster alerts integrated on destination pages.',
                    'summary': 'Monitor rainfall, coastal/boating advisories, and mountain conditions before starting travel.',
                    'category': PortalAnnouncement.NoticeCategory.WEATHER,
                    'link_url': '/safety/weather/',
                    'is_sample_notice': False,
                    'priority_order': 3,
                },
                {
                    'title': 'Sample Seasonal Notice: Check mountain pass clearances for Ladakh & Himachal before departures.',
                    'summary': 'Demonstration travel reminder configured via Portal Announcements admin panel.',
                    'category': PortalAnnouncement.NoticeCategory.SAMPLE,
                    'link_url': '/plan-your-visit/',
                    'is_sample_notice': True,
                    'priority_order': 4,
                },
            ]
            for item in notices:
                PortalAnnouncement.objects.create(**item)

        self.stdout.write(self.style.SUCCESS('Portal UI settings, slides, highlights, and notices verified cleanly.'))
