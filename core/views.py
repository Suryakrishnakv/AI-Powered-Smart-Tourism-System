from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.db.models import Count, Q
from core.models import VerificationStatus
from destinations.models import Category, Destination, District, StateOrUT


def home(request):
    """Landing homepage for India Smart Tourism System (preserving Kerala's 14 districts)."""
    district_names = [
        "Thiruvananthapuram", "Kollam", "Pathanamthitta", "Alappuzha",
        "Kottayam", "Idukki", "Ernakulam", "Thrissur", "Palakkad",
        "Malappuram", "Kozhikode", "Wayanad", "Kannur", "Kasaragod"
    ]
    kerala_qs = District.objects.filter(
        Q(state__code='KL') | Q(state__isnull=True)
    ).annotate(dest_count=Count("destinations"))
    active_districts = {
        d.name: {"slug": d.slug, "count": d.dest_count}
        for d in kerala_qs
        if d.dest_count > 0
    }
    districts = [
        {
            "name": name,
            "slug": active_districts[name]["slug"] if name in active_districts else None,
            "count": active_districts[name]["count"] if name in active_districts else 0,
        }
        for name in district_names
    ]

    db_categories = list(
        Category.objects.annotate(dest_count=Count("destinations")).order_by("id")
    )
    if db_categories:
        categories = [
            {
                "name": c.name,
                "slug": c.slug,
                "icon": c.icon or "bi-geo-alt",
                "desc": c.description,
                "count": c.dest_count,
            }
            for c in db_categories
        ]
    else:
        categories = [
            {"name": "Hill Stations and Nature", "slug": "hill-stations-and-nature", "icon": "bi-tree-fill", "desc": "Misty peaks & tea gardens across India & Kerala", "count": 0},
            {"name": "Beaches and Coastal Attractions", "slug": "beaches-and-coastal", "icon": "bi-umbrella", "desc": "Golden shores from Kovalam & Varkala to Goa & Andaman", "count": 0},
            {"name": "Dams, Lakes and Backwaters", "slug": "dams-lakes-and-backwaters", "icon": "bi-water", "desc": "Serene backwaters & glacial Himalayan lakes", "count": 0},
            {"name": "Waterfalls", "slug": "waterfalls", "icon": "bi-droplet-fill", "desc": "Cascades of Athirappilly, Nohkalikai & Chitrakote", "count": 0},
            {"name": "Wildlife and Ecotourism", "slug": "wildlife-and-ecotourism", "icon": "bi-binoculars-fill", "desc": "Periyar, Kaziranga, Jim Corbett & Wayanad reserves", "count": 0},
            {"name": "Historical Places and Museums", "slug": "historical-places-and-museums", "icon": "bi-bank", "desc": "Fort Kochi, Taj Mahal, Hampi & Royal Palaces", "count": 0},
        ]

    states_uts = list(
        StateOrUT.objects.annotate(dest_count=Count("destinations")).order_by("-dest_count", "name")[:12]
    )
    featured_kerala = list(
        Destination.objects.filter(
            Q(state__code='KL') | Q(district__state__code='KL') | Q(state__isnull=True),
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
            is_featured=True,
        ).select_related('district', 'category', 'state')[:4]
    )
    popular_national = list(
        Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        ).exclude(state__code='KL').select_related('district', 'category', 'state').order_by('-last_verified_date', 'name')[:4]
    )
    recent_verified = list(
        Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        ).select_related('district', 'category', 'state').order_by('-updated_at')[:4]
    )

    return render(request, 'home.html', {
        'districts': districts,
        'categories': categories,
        'states_uts': states_uts,
        'all_states': StateOrUT.objects.all().order_by('name'),
        'total_states_count': StateOrUT.objects.filter(region_type='STATE').count(),
        'total_uts_count': StateOrUT.objects.filter(region_type='UT').count(),
        'featured_kerala': featured_kerala,
        'popular_national': popular_national,
        'recent_verified': recent_verified,
        'total_destinations': Destination.objects.count(),
        'active_districts_count': len(active_districts),
    })


def about(request):
    """About Kerala Smart Tourism."""
    return render(request, 'about.html')


def pwa_manifest_view(request):
    """Serve Web App Manifest with valid application/manifest+json content type."""
    manifest = {
        'name': 'Kerala Smart Tourism & Travel Manager',
        'short_name': 'KeralaTour',
        'description': 'Verified Kerala 14-district destinations, interactive maps, smart multi-day trips, safety alerts & offline itinerary access.',
        'start_url': '/',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait-primary',
        'background_color': '#f7faf8',
        'theme_color': '#0b6e4f',
        'icons': [
            {
                'src': '/static/images/pwa/icon-192.png',
                'sizes': '192x192',
                'type': 'image/png',
                'purpose': 'any maskable',
            },
            {
                'src': '/static/images/pwa/icon-512.png',
                'sizes': '512x512',
                'type': 'image/png',
                'purpose': 'any maskable',
            },
        ],
        'shortcuts': [
            {'name': 'Interactive Kerala Map', 'url': '/destinations/map/', 'icons': [{'src': '/static/images/pwa/icon-192.png', 'sizes': '192x192'}]},
            {'name': 'My Saved Trips', 'url': '/destinations/trips/', 'icons': [{'src': '/static/images/pwa/icon-192.png', 'sizes': '192x192'}]},
            {'name': 'Emergency SOS', 'url': '/safety/sos/', 'icons': [{'src': '/static/images/pwa/icon-192.png', 'sizes': '192x192'}]},
            {'name': 'Offline Travel Library', 'url': '/offline/', 'icons': [{'src': '/static/images/pwa/icon-192.png', 'sizes': '192x192'}]},
        ],
    }
    return JsonResponse(manifest, content_type='application/manifest+json')


def pwa_service_worker_view(request):
    """Serve root-scoped PWA service worker without caching auth, admin, or map tile domains."""
    resp = render(request, 'pwa/sw.js', content_type='application/javascript; charset=utf-8')
    resp['Service-Worker-Allowed'] = '/'
    resp['Cache-Control'] = 'no-cache'
    return resp


def offline_library_view(request):
    """Offline fallback & IndexedDB travel library with non-live warnings and sync status."""
    return render(request, 'pwa/offline.html')
