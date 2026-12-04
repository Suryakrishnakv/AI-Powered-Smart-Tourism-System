from django.contrib import messages
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from core.management.commands.seed_portal_ui import (
    get_default_popular_highlights,
    get_default_slides,
)
from core.models import (
    HomepageHeroSlide,
    PopularHighlightConfig,
    TouristInquiry,
    VerificationStatus,
)
from destinations.models import Category, Destination, District, StateOrUT


PORTAL_EXPERIENCES = [
    {
        'title': 'Heritage & UNESCO Sites',
        'subtitle': 'Taj Mahal, Hampi, Ellora, Khajuraho & living forts',
        'icon': 'bi-bank',
        'badge': 'Architecture',
        'url': '/destinations/search/?category=historical-places-and-museums',
    },
    {
        'title': 'Hill Stations & Mountain Retreats',
        'subtitle': 'Munnar, Shimla, Darjeeling, Ooty & Himalayan valleys',
        'icon': 'bi-tree-fill',
        'badge': 'Cool Climates',
        'url': '/destinations/search/?category=hill-stations-and-nature',
    },
    {
        'title': 'Beaches & Island Escapes',
        'subtitle': 'Goa coast, Kovalam, Varkala, Andaman & Lakshadweep',
        'icon': 'bi-umbrella',
        'badge': 'Coastal India',
        'url': '/destinations/search/?category=beaches-and-coastal',
    },
    {
        'title': 'Spiritual & Pilgrimage Trails',
        'subtitle': 'Varanasi, Madurai, Golden Temple, Tirupati & shrines',
        'icon': 'bi-stars',
        'badge': 'Sacred Heritage',
        'url': '/destinations/search/?category=temples-and-religious',
    },
    {
        'title': 'Wildlife & Ecotourism Reserves',
        'subtitle': 'Kaziranga, Jim Corbett, Periyar, Gir & Sundarbans',
        'icon': 'bi-binoculars-fill',
        'badge': 'Conservation',
        'url': '/destinations/search/?category=wildlife-and-ecotourism',
    },
    {
        'title': 'Adventure & High-Altitude Trekking',
        'subtitle': 'Ladakh passes, Rishikesh, Spiti, Wayanad & cascades',
        'icon': 'bi-compass-fill',
        'badge': 'Outdoor Trails',
        'url': '/destinations/search/?category=waterfalls',
    },
    {
        'title': 'Culture, Arts & Living Festivals',
        'subtitle': 'Onam, Thrissur Pooram, Hornbill, Pushkar & classical arts',
        'icon': 'bi-calendar-event-fill',
        'badge': 'Seasonal Calendar',
        'url': '/safety/festivals/',
    },
    {
        'title': 'Culinary & Regional Gastronomy',
        'subtitle': 'Regional spice routes, Kerala Sadya, Lucknowi & street cuisine',
        'icon': 'bi-cup-hot-fill',
        'badge': 'Local Flavours',
        'url': '/destinations/search/?category=parks-culture-and-entertainment',
    },
    {
        'title': 'Wellness, Yoga & Ayurveda',
        'subtitle': 'Traditional Kerala Ayurveda sanctuaries, Rishikesh & spas',
        'icon': 'bi-heart-pulse-fill',
        'badge': 'Mindful Travel',
        'url': '/destinations/search/?q=Ayurveda',
    },
    {
        'title': 'Backwaters, Lakes & Houseboats',
        'subtitle': 'Alappuzha, Kumarakom, Dal Lake, Loktak & riverfront journeys',
        'icon': 'bi-water',
        'badge': 'Waterways',
        'url': '/destinations/search/?category=dams-lakes-and-backwaters',
    },
]


def home(request):
    """Landing homepage for India Smart Tourism System (preserving Kerala's 14 districts)."""
    district_names = [
        'Thiruvananthapuram', 'Kollam', 'Pathanamthitta', 'Alappuzha',
        'Kottayam', 'Idukki', 'Ernakulam', 'Thrissur', 'Palakkad',
        'Malappuram', 'Kozhikode', 'Wayanad', 'Kannur', 'Kasaragod',
    ]
    kerala_qs = District.objects.filter(
        Q(state__code='KL') | Q(state__isnull=True)
    ).annotate(dest_count=Count('destinations'))
    active_districts = {
        d.name: {'slug': d.slug, 'count': d.dest_count}
        for d in kerala_qs
        if d.dest_count > 0
    }
    districts = [
        {
            'name': name,
            'slug': active_districts[name]['slug'] if name in active_districts else None,
            'count': active_districts[name]['count'] if name in active_districts else 0,
        }
        for name in district_names
    ]

    db_categories = list(
        Category.objects.annotate(dest_count=Count('destinations')).order_by('id')
    )
    if db_categories:
        categories = [
            {
                'name': c.name,
                'slug': c.slug,
                'icon': c.icon or 'bi-geo-alt',
                'desc': c.description,
                'count': c.dest_count,
            }
            for c in db_categories
        ]
    else:
        categories = [
            {'name': 'Hill Stations and Nature', 'slug': 'hill-stations-and-nature', 'icon': 'bi-tree-fill', 'desc': 'Misty peaks & tea gardens across India & Kerala', 'count': 0},
            {'name': 'Beaches and Coastal Attractions', 'slug': 'beaches-and-coastal', 'icon': 'bi-umbrella', 'desc': 'Golden shores from Kovalam & Varkala to Goa & Andaman', 'count': 0},
            {'name': 'Dams, Lakes and Backwaters', 'slug': 'dams-lakes-and-backwaters', 'icon': 'bi-water', 'desc': 'Serene backwaters & glacial Himalayan lakes', 'count': 0},
            {'name': 'Waterfalls', 'slug': 'waterfalls', 'icon': 'bi-droplet-fill', 'desc': 'Cascades of Athirappilly, Nohkalikai & Chitrakote', 'count': 0},
            {'name': 'Wildlife and Ecotourism', 'slug': 'wildlife-and-ecotourism', 'icon': 'bi-binoculars-fill', 'desc': 'Periyar, Kaziranga, Jim Corbett & Wayanad reserves', 'count': 0},
            {'name': 'Historical Places and Museums', 'slug': 'historical-places-and-museums', 'icon': 'bi-bank', 'desc': 'Fort Kochi, Taj Mahal, Hampi & Royal Palaces', 'count': 0},
        ]

    all_states_with_counts = list(
        StateOrUT.objects.annotate(dest_count=Count('destinations')).order_by('name')
    )
    states_uts = sorted(all_states_with_counts, key=lambda s: (-s.dest_count, s.name))[:12]

    all_districts_with_counts = list(
        District.objects.select_related('state')
        .annotate(dest_count=Count('destinations'))
        .order_by('name')
    )
    states_districts_map = {}
    for s in all_states_with_counts:
        states_districts_map[s.slug] = {
            'name': s.name,
            'slug': s.slug,
            'region_type': s.get_region_type_display(),
            'state_url': f"/destinations/in/{s.slug}/",
            'districts': [],
        }
    for d in all_districts_with_counts:
        if d.state_id and d.state.slug in states_districts_map:
            states_districts_map[d.state.slug]['districts'].append({
                'name': d.name,
                'slug': d.slug,
                'count': d.dest_count,
                'url': f"/destinations/{d.slug}/",
            })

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

    hero_slides = list(HomepageHeroSlide.objects.filter(is_active=True).order_by('display_order', 'id'))
    if not hero_slides:
        hero_slides = get_default_slides()

    db_highlights = list(
        PopularHighlightConfig.objects.filter(is_active=True)
        .select_related('destination', 'destination__district', 'destination__state')
        .order_by('display_order', 'id')[:8]
    )
    if db_highlights:
        popular_highlights = [
            {
                'title': item.title,
                'state_label': item.state_label,
                'category_label': item.category_label,
                'summary': item.summary,
                'image_url': item.resolved_image,
                'fallback_svg': item.fallback_svg,
                'target_url': item.resolved_url,
                'is_verified_db': bool(item.destination_id),
            }
            for item in db_highlights
        ]
    else:
        popular_highlights = [
            {
                'title': row['title'],
                'state_label': row['state_label'],
                'category_label': row['category_label'],
                'summary': row['summary'],
                'image_url': row['image_url'],
                'fallback_svg': row['fallback_svg'],
                'target_url': row['target_url'],
                'is_verified_db': False,
            }
            for row in get_default_popular_highlights()
        ]

    verified_map_points_count = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        latitude__isnull=False,
        longitude__isnull=False,
    ).count()

    # Hero Floating Cards driven dynamically by PostgreSQL records
    hero_specs = [
        ('taj-mahal-unesco-up', 'Taj Mahal', 'Agra, Uttar Pradesh', 'https://commons.wikimedia.org/wiki/Special:FilePath/Taj_Mahal_(Edited).jpeg?width=1200', '/static/images/fallbacks/historical-places-and-museums.svg'),
        ('munnar-hill-station', 'Munnar', 'Idukki, Kerala', 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Munnar_Tea_Plantations-WUS07343-Pano.jpg/1280px-Munnar_Tea_Plantations-WUS07343-Pano.jpg', '/static/images/fallbacks/hill-stations-and-nature.svg'),
        ('pangong-tso-leh-palace-heritage-sector-la', 'Ladakh', 'Leh & Pangong, Ladakh', 'https://commons.wikimedia.org/wiki/Special:FilePath/Pangong_lake.jpg?width=1200', '/static/images/fallbacks/hill-stations-and-nature.svg'),
        ('group-of-monuments-at-hampi-unesco-ka', 'Hampi', 'Vijayanagara, Karnataka', 'https://commons.wikimedia.org/wiki/Special:FilePath/Virupaksha_Temple_in_Hampi.jpg?width=1200', '/static/images/fallbacks/historical-places-and-museums.svg'),
        ('fort-aguada-sinquerim-coast-ga', 'Goa Beaches', 'North & South Goa', 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9c/Palolem_Beach%2C_South_Goa.jpg/1280px-Palolem_Beach%2C_South_Goa.jpg', '/static/images/fallbacks/beaches-and-coastal.svg'),
        ('amber-fort-maota-lake-rj', 'Jaipur', 'Amber Fort, Rajasthan', 'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fb/20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg/960px-20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg', '/static/images/fallbacks/historical-places-and-museums.svg'),
        ('dashashwamedh-ghat-kashi-heritage-riverfront-up', 'Varanasi', 'Kashi Ghats, Uttar Pradesh', 'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ad/Dasaswamedh_ghat-varanasi_india-andres_larin.jpg/960px-Dasaswamedh_ghat-varanasi_india-andres_larin.jpg', '/static/images/fallbacks/temples-and-religious.svg'),
        ('nohkalikai-falls-sohra-plateau-ml', 'Meghalaya Waterfalls', 'East Khasi Hills, Meghalaya', 'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/78/NohKaLikai_Falls_V2_Wiki.jpg/960px-NohKaLikai_Falls_V2_Wiki.jpg', '/static/images/fallbacks/waterfalls.svg'),
    ]
    hero_slugs = [s[0] for s in hero_specs]
    db_hero_map = {
        d.slug: d
        for d in Destination.objects.filter(slug__in=hero_slugs).select_related('state', 'district', 'category')
    }
    hero_showcase_cards = []
    for slug, short_name, loc_hint, media_url, fallback_svg in hero_specs:
        d = db_hero_map.get(slug)
        if d:
            st_name = d.state.name if d.state_id else (d.district.state.name if d.district_id and d.district.state_id else 'India')
            hero_showcase_cards.append({
                'slug': d.slug,
                'name': d.name,
                'short_name': short_name,
                'state_name': st_name,
                'location_label': f"{d.district.name}, {st_name}" if d.district_id else loc_hint,
                'category_name': d.category.name if d.category_id else 'Featured Destination',
                'category_icon': (d.category.icon if d.category_id and d.category.icon else 'bi-geo-alt-fill'),
                'image_url': d.main_image_url or media_url,
                'fallback_svg': d.fallback_image_url or fallback_svg,
                'detail_url': d.get_absolute_url(),
                'short_description': d.short_description,
            })

    if len(hero_showcase_cards) < 4:
        existing_slugs = {c['slug'] for c in hero_showcase_cards}
        fallback_db = Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).exclude(slug__in=existing_slugs).select_related('state', 'district', 'category')[: (6 - len(hero_showcase_cards))]
        for d in fallback_db:
            st_name = d.state.name if d.state_id else 'Kerala'
            hero_showcase_cards.append({
                'slug': d.slug,
                'name': d.name,
                'short_name': d.name,
                'state_name': st_name,
                'location_label': f"{d.district.name}, {st_name}" if d.district_id else st_name,
                'category_name': d.category.name if d.category_id else 'Tourism Spot',
                'category_icon': (d.category.icon if d.category_id and d.category.icon else 'bi-geo-alt-fill'),
                'image_url': d.display_image_url,
                'fallback_svg': d.fallback_image_url,
                'detail_url': d.get_absolute_url(),
                'short_description': d.short_description,
            })

    hidden_gems = list(
        Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
            is_featured=False,
        )
        .exclude(slug__in=hero_slugs)
        .select_related('state', 'district', 'category')
        .order_by('-last_verified_date', 'id')[:8]
    )

    cat_counts = {c['slug']: c['count'] for c in categories}
    discovery_themes = [
        {
            'title': 'Nature Destinations',
            'subtitle': 'Lush valleys, canyons & eco-trails across India',
            'icon': 'bi-water',
            'url': '/destinations/search/?category=dams-lakes-and-backwaters',
            'image_url': 'https://upload.wikimedia.org/wikipedia/commons/8/88/House_Boat_in_morning%2C_Alappuzha%2C_Kerala.jpg',
            'fallback_svg': '/static/images/fallbacks/dams-lakes-and-backwaters.svg',
            'count': cat_counts.get('dams-lakes-and-backwaters', 0),
        },
        {
            'title': 'Hill Stations',
            'subtitle': 'Munnar, Ladakh, Darjeeling & Himalayan retreats',
            'icon': 'bi-tree-fill',
            'url': '/destinations/search/?category=hill-stations-and-nature',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Munnar_Tea_Plantations-WUS07343-Pano.jpg/1280px-Munnar_Tea_Plantations-WUS07343-Pano.jpg',
            'fallback_svg': '/static/images/fallbacks/hill-stations-and-nature.svg',
            'count': cat_counts.get('hill-stations-and-nature', 0),
        },
        {
            'title': 'Historical Places',
            'subtitle': 'Taj Mahal, Hampi, Amber Fort & UNESCO heritage',
            'icon': 'bi-bank',
            'url': '/destinations/search/?category=historical-places-and-museums',
            'image_url': 'https://commons.wikimedia.org/wiki/Special:FilePath/Taj_Mahal_(Edited).jpeg?width=960',
            'fallback_svg': '/static/images/fallbacks/historical-places-and-museums.svg',
            'count': cat_counts.get('historical-places-and-museums', 0),
        },
        {
            'title': 'Religious Destinations',
            'subtitle': 'Brihadisvara, Golden Temple & ancient sacred circuits',
            'icon': 'bi-flower1',
            'url': '/destinations/search/?category=temples-and-religious',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/d/dd/Brihadisvara_Temple_during_Maha_Shivaratri-WUS03611_%28edit%29.jpg/960px-Brihadisvara_Temple_during_Maha_Shivaratri-WUS03611_%28edit%29.jpg',
            'fallback_svg': '/static/images/fallbacks/temples-and-religious.svg',
            'count': cat_counts.get('temples-and-religious', 0),
        },
        {
            'title': 'Beaches',
            'subtitle': 'Goa shores, Kovalam, Varkala & coastal islands',
            'icon': 'bi-umbrella',
            'url': '/destinations/search/?category=beaches-and-coastal',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9c/Palolem_Beach%2C_South_Goa.jpg/1280px-Palolem_Beach%2C_South_Goa.jpg',
            'fallback_svg': '/static/images/fallbacks/beaches-and-coastal.svg',
            'count': cat_counts.get('beaches-and-coastal', 0),
        },
        {
            'title': 'Wildlife Destinations',
            'subtitle': 'Kaziranga, Periyar, Corbett & Wayanad sanctuaries',
            'icon': 'bi-binoculars-fill',
            'url': '/destinations/search/?category=wildlife-and-ecotourism',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fe/Beauty_of_Kaziranga_National_Park.jpg/960px-Beauty_of_Kaziranga_National_Park.jpg',
            'fallback_svg': '/static/images/fallbacks/wildlife-and-ecotourism.svg',
            'count': cat_counts.get('wildlife-and-ecotourism', 0),
        },
        {
            'title': 'Waterfalls & Cascades',
            'subtitle': 'Athirappilly, Nohkalikai & Chitrakote cascades',
            'icon': 'bi-droplet-fill',
            'url': '/destinations/search/?category=waterfalls',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/8/81/The_View_of_the_Athirapally_Falls_during_the_onset_of_Monsoon.jpg/960px-The_View_of_the_Athirapally_Falls_during_the_onset_of_Monsoon.jpg',
            'fallback_svg': '/static/images/fallbacks/waterfalls.svg',
            'count': cat_counts.get('waterfalls', 0),
        },
        {
            'title': 'Cultural Experiences',
            'subtitle': 'Regional arts, harvest festivals & seasonal traditions',
            'icon': 'bi-palette-fill',
            'url': '/safety/festivals/',
            'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/4/41/East_facade_Hawa_Mahal_Jaipur_from_ground_level_%28July_2022%29_-_img_01.jpg/960px-East_facade_Hawa_Mahal_Jaipur_from_ground_level_%28July_2022%29_-_img_01.jpg',
            'fallback_svg': '/static/images/fallbacks/parks-culture-and-entertainment.svg',
            'count': cat_counts.get('parks-culture-and-entertainment', 0) + cat_counts.get('cultural-destinations', 0),
        },
    ]

    return render(request, 'home.html', {
        'districts': districts,
        'categories': categories,
        'discovery_themes': discovery_themes,
        'states_uts': states_uts,
        'all_states': all_states_with_counts,
        'all_states_with_counts': all_states_with_counts,
        'states_districts_map': states_districts_map,
        'total_states_count': sum(1 for s in all_states_with_counts if s.region_type == 'STATE'),
        'total_uts_count': sum(1 for s in all_states_with_counts if s.region_type == 'UT'),
        'featured_kerala': featured_kerala,
        'popular_national': popular_national,
        'recent_verified': recent_verified,
        'hero_slides': hero_slides,
        'hero_showcase_cards': hero_showcase_cards,
        'hidden_gems': hidden_gems,
        'popular_highlights': popular_highlights,
        'experience_themes': PORTAL_EXPERIENCES,
        'verified_map_points_count': verified_map_points_count,
        'total_destinations': Destination.objects.count(),
        'active_districts_count': len(active_districts),
    })


def about(request):
    """About India Smart Tourism & Kerala Legacy."""
    return render(request, 'about.html')


def experiences_view(request):
    """Dedicated Tourism Experiences explorer across heritage, nature, wellness, and culture."""
    return render(request, 'core/experiences.html', {'experience_themes': PORTAL_EXPERIENCES})


def plan_your_visit_view(request):
    """Travel planning guide separating general travel guidance from official e-Visa and weather advisories."""
    return render(request, 'core/plan_visit.html')


def helpline_view(request):
    """Verified National & State Tourist Helpline directory."""
    return render(request, 'core/helpline.html')


def contact_view(request):
    """Portal Contact & Support Form backed by PostgreSQL TouristInquiry."""
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        category = request.POST.get('category', 'General Query').strip() or 'General Query'
        subject = request.POST.get('subject', '').strip()
        message_text = request.POST.get('message', '').strip()

        if not name or not email or '@' not in email or not subject or not message_text:
            messages.error(request, 'Please complete all required fields with a valid email address.')
            return render(request, 'core/contact.html', {
                'form_data': request.POST,
            }, status=400)

        TouristInquiry.objects.create(
            name=name[:120],
            email=email[:254],
            category=category[:60],
            subject=subject[:180],
            message=message_text[:3000],
        )
        messages.success(request, 'Thank you. Your inquiry has been recorded by the Portal Support Desk.')
        return redirect('core:contact')

    return render(request, 'core/contact.html', {'form_data': {}})


def _render_policy_page(request, page_key):
    """Shared view for clean working legal, accessibility, disclaimer, and help pages."""
    pages = {
        'privacy': {
            'title': 'Privacy Policy',
            'badge': 'Portal Governance',
            'summary': 'How tourist preferences, saved trips, and emergency contacts are handled safely in this system.',
            'sections': [
                ('Data Collected', 'Account registration stores username, email, and authentication credentials hashed via Django PBKDF2/Argon2 password hashers. Saved trips, favourites, and optional passport stamps belong strictly to the signed-in account.'),
                ('Theme & Accessibility Storage', 'Contrast, font size (A-/A/A+), light/dark preference, and UI language selection are stored locally in your browser (localStorage) without external tracking cookies.'),
                ('Weather & Map Requests', 'Weather forecasts use public Open-Meteo coordinates without transmitting personal tourist identities.'),
            ],
        },
        'terms': {
            'title': 'Terms of Use',
            'badge': 'Platform Guidelines',
            'summary': 'Conditions for using the AI-Powered All India Smart Tourism & Intelligent Travel Management System.',
            'sections': [
                ('Informational Purpose', 'Destination timings, entry fees, transport schedules, and AI itinerary suggestions are curated for journey planning and may change seasonally or locally.'),
                ('Responsible Use', 'Users must not misuse automated SOS alerts, submit false destination reports, or bypass admin role verification.'),
                ('Intellectual Property', 'Maps use OpenStreetMap / Leaflet contributors and photographs carry Wikimedia Commons or verified open attributions where noted.'),
            ],
        },
        'accessibility': {
            'title': 'Accessibility Statement',
            'badge': 'WCAG-Aligned Controls',
            'summary': 'Built with keyboard navigation, visible focus states, font resizing, high-contrast mode, and non-autoplaying media.',
            'sections': [
                ('Available Assistive Controls', 'Use the top utility bar anytime for Skip to Main Content, A- / A / A+ text scaling, High Contrast mode, Light/Dark modes, and Ticker Pause/Play controls.'),
                ('Reduced Motion & Media Safety', 'Hero banners never autoplay without user control and animations respect the operating system prefers-reduced-motion preference.'),
                ('Keyboard Support', 'All navigation dropdowns, hero slides (Left/Right keys), modal dialogs, and form controls support keyboard-only operation.'),
            ],
        },
        'disclaimer': {
            'title': 'Portal Disclaimer',
            'badge': 'Important Clarification',
            'summary': 'Clear distinction between sample/AI guidance and official government travel authorities.',
            'sections': [
                ('Non-Ministry Platform Notice', 'India Smart Tourism is an educational AI-powered travel management project. It is NOT an official Ministry of Tourism, Government of India portal.'),
                ('External Official Verification', 'Visa rules must always be verified directly on the official Government of India e-Visa portal (indianvisaonline.gov.in). Weather forecasts are not guarantees of local safety.'),
                ('Verification Badges', 'Destinations marked Verified or Live carry database verification timestamps, whereas Estimated or Sample notices indicate planning estimates.'),
            ],
        },
        'help': {
            'title': 'Help & Support',
            'badge': 'User Guide',
            'summary': 'Quick guidance on trip planning, offline PWA mode, weather alerts, and tourist helplines.',
            'sections': [
                ('Using Smart Trip Planner', 'Select starting city, state or Kerala district, travel dates, and budget to auto-generate optimized stops or AI recommendations.'),
                ('Offline Travel Library (PWA)', 'Install the portal from your browser menu or visit /offline/ to access cached saved trips and emergency helplines without internet.'),
                ('Reporting Issues', 'Visit the Contact page to send feedback or destination corrections directly to the Portal Administrators.'),
            ],
        },
    }
    ctx = pages[page_key]
    return render(request, 'core/portal_page.html', ctx)


def privacy_policy_view(request):
    return _render_policy_page(request, 'privacy')


def terms_view(request):
    return _render_policy_page(request, 'terms')


def accessibility_view(request):
    return _render_policy_page(request, 'accessibility')


def disclaimer_view(request):
    return _render_policy_page(request, 'disclaimer')


def help_support_view(request):
    return _render_policy_page(request, 'help')


def pwa_manifest_view(request):
    """Serve Web App Manifest with valid application/manifest+json content type."""
    manifest = {
        'name': 'India Smart Tourism & Travel Manager',
        'short_name': 'IndiaTour',
        'description': 'All-India 28 States & 8 UTs plus full 14-district Kerala verified destinations, interactive maps, smart trips & offline safety access.',
        'start_url': '/',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait-primary',
        'background_color': '#f4f7fb',
        'theme_color': '#0b2a5b',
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
            {'name': 'All-India Interactive Map', 'url': '/destinations/india-map/', 'icons': [{'src': '/static/images/pwa/icon-192.png', 'sizes': '192x192'}]},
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
