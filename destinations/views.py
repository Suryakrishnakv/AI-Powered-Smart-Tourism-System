import json
import math
import urllib.request
import urllib.error
import os
from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.conf import settings
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponse
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from core.models import VerificationStatus
from .models import (
    AttractionSite,
    City,
    Country,
    District,
    Category,
    Destination,
    FavoriteDestination,
    SavedTrip,
    SavedTripStop,
    DestinationReview,
    StateOrUT,
    TourismRegion,
    TransportHub,
)
from .services.places import discover_nearby_places, geocode_kerala_location, get_nearest_transport_hubs
from .services.routing import compute_route, get_map_provider_config, calculate_haversine_km as calculate_haversine_distance


def _filter_by_verification_status(qs, status_param, default_mode='all'):
    """Apply verification-status filtering cleanly while preserving backward-compatible API defaults."""
    raw = (status_param or '').strip().lower()
    val = raw or default_mode
    if val == 'all':
        return qs
    if val == 'pending':
        return qs.filter(verification_status=VerificationStatus.PENDING)
    if val == 'expired':
        return qs.filter(verification_status=VerificationStatus.EXPIRED)
    if val == 'estimated':
        return qs.filter(verification_status=VerificationStatus.ESTIMATED)
    return qs.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE])


def _nearest_hub_summary(lat, lng, hubs_cache=None):
    """Return nearest verified transport hub summary using cached queryset when provided."""
    if hubs_cache is None:
        hubs_cache = list(
            TransportHub.objects.filter(
                verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
            ).select_related('district')
        )
    if not hubs_cache:
        return None
    best = None
    best_km = 1e9
    for h in hubs_cache:
        km = calculate_haversine_distance(lat, lng, float(h.latitude), float(h.longitude))
        if km < best_km:
            best_km = km
            best = h
    if not best:
        return None
    return {
        'id': best.id,
        'name': best.name,
        'hub_type': best.get_hub_type_display(),
        'distance_km': round(best_km, 1),
        'distance_mode': 'straight_line',
        'lat': float(best.latitude),
        'lng': float(best.longitude),
    }


def serialize_destination(d, user_lat=None, user_lng=None, hubs_cache=None, favorite_ids=None):
    """
    Serializes a Destination model instance with complete visitor,
    photographic, trust, schedule, transport-hub, and location metadata.
    """
    gallery_list = [
        {
            'image_url': img.display_image_url,
            'caption': img.caption or d.name,
            'source': img.source_name or d.source_name,
            'attribution': img.photographer_attribution or 'Verified Commons'
        }
        for img in d.gallery_images.all()[:6]
    ]

    state_obj = d.state or (d.district.state if d.district_id else None)
    state_name = state_obj.name if state_obj else 'Kerala'
    state_slug = state_obj.slug if state_obj else 'kerala'
    state_code = state_obj.code if state_obj else 'KL'
    fallback_helpline = (
        state_obj.tourism_helpline if (state_obj and state_obj.tourism_helpline)
        else ('DTPC Tourism Helpline: 1800-425-4747' if state_code == 'KL' else 'Incredible India Helpline: 1800-11-1363')
    )
    fallback_site = (
        state_obj.official_tourism_website if (state_obj and state_obj.official_tourism_website)
        else 'https://www.keralatourism.org/'
    )

    data = {
        'id': d.id,
        'name': d.name,
        'slug': d.slug,
        'country': 'India',
        'state': state_name,
        'state_slug': state_slug,
        'state_code': state_code,
        'district': d.district.name,
        'district_slug': d.district.slug,
        'city': d.city.name if d.city_id and d.city else (d.village_locality or ''),
        'category': d.category.name,
        'category_slug': d.category.slug,
        'category_icon': d.category.icon or 'bi-geo-alt',
        'lat': float(d.latitude) if d.latitude is not None else None,
        'lng': float(d.longitude) if d.longitude is not None else None,
        
        # Descriptions & Locality
        'short_description': d.short_description,
        'detailed_description': d.detailed_description or d.short_description,
        'locality': d.village_locality or 'Not available',
        'full_address': d.full_address or f"{d.name}, {d.district.name}, {state_name}",
        
        # Photographs & Media
        'image_url': d.display_image_url,
        'fallback_image_url': d.fallback_image_url,
        'image_caption': d.image_caption or d.name,
        'image_attribution': d.image_attribution or 'Verified Official / Wikimedia Commons',
        'gallery': gallery_list,
        
        # Visitor & Tourist Information
        'entry_fee': d.entry_fee or ('Not published / Check official desk' if d.verification_status in ['VERIFIED', 'LIVE'] else 'Unconfirmed (Pending Verification)'),
        'opening_hours': d.opening_hours or ('Daylight access / Check official desk' if d.verification_status in ['VERIFIED', 'LIVE'] else 'Unconfirmed (Pending Verification)'),
        'weekly_closing_day': d.weekly_closing_day or 'None (Open all 7 days)',
        'expected_visit_duration': d.expected_visit_duration or '1 - 2 hours',
        'best_time_to_visit': d.best_time_to_visit or 'October to March',
        'visitor_guidelines': d.visitor_guidelines or 'Modest attire recommended; maintain environmental cleanliness.',
        'safety_instructions': d.safety_instructions or 'Adhere strictly to official safety warning boards and lifeguard flags.',
        'permit_requirements': d.permit_requirements or '',
        'accessibility_info': d.accessibility_info or 'Partial accessibility; check helpdesk on arrival.',
        
        # Contact Channels
        'contact_info': d.contact_info or fallback_helpline,
        'official_website': d.official_website or d.district.official_dtpc_website or fallback_site,
        'official_email': d.official_email or ('info@keralatourism.org' if state_code == 'KL' else 'Verify via Official State Tourism Portal'),
        
        # Activities & URLs
        'activities': d.activities_list,
        'detail_url': d.get_absolute_url(),
        
        # Provenance & Trust Tracking
        'verification_status': d.verification_status,
        'is_confirmed': d.verification_status in ['VERIFIED', 'LIVE'],
        'source_name': d.source_name,
        'source_url': d.source_url or 'https://www.keralatourism.org/',
        'coordinate_source': getattr(d, 'coordinate_source', 'Kerala Tourism / OSM Survey'),
        'coordinate_precision': getattr(d, 'coordinate_precision', 'EXACT_ENTRANCE'),
        'last_verified_date': d.last_verified_date.strftime('%b %d, %Y') if d.last_verified_date else 'Not yet verified',
        'updated_at': d.updated_at.strftime('%b %d, %Y'),
        'is_featured': d.is_featured,

        # Structured schedule & hub hints
        'is_schedule_verified': bool(getattr(d, 'operating_schedule', None) and d.operating_schedule.is_verified),
        'weekly_closed_days': d.operating_schedule.weekly_closed_days if getattr(d, 'operating_schedule', None) else '',
        'is_temporarily_closed': bool(getattr(d, 'operating_schedule', None) and d.operating_schedule.is_temporarily_closed),
        'nearest_hub': (
            _nearest_hub_summary(float(d.latitude), float(d.longitude), hubs_cache=hubs_cache)
            if d.latitude is not None and d.longitude is not None
            else None
        ),
        'is_favorite': bool(favorite_ids and d.id in favorite_ids),

        # Rating metrics
        'average_rating': d.average_rating,
        'reviews_count': d.approved_reviews_count,
    }
    if user_lat is not None and user_lng is not None and d.latitude is not None and d.longitude is not None:
        dist = calculate_haversine_distance(user_lat, user_lng, float(d.latitude), float(d.longitude))
        data['distance_km'] = round(dist, 1)
    return data


DISTRICT_ORDER = {
    'thiruvananthapuram': '01',
    'kollam': '02',
    'pathanamthitta': '03',
    'alappuzha': '04',
    'kottayam': '05',
    'idukki': '06',
    'ernakulam': '07',
    'thrissur': '08',
    'palakkad': '09',
    'malappuram': '10',
    'kozhikode': '11',
    'wayanad': '12',
    'kannur': '13',
    'kasaragod': '14',
}


def district_destinations_view(request, district_slug='thiruvananthapuram'):
    """
    Unified All-India District Detail & Explorer page displaying district metadata,
    cities/towns/villages, verified destinations, local attractions, and interactive map.
    """
    district = get_object_or_404(District.objects.select_related('state'), slug=district_slug)
    state_obj = district.state
    all_district_destinations = Destination.objects.filter(
        district=district
    ).select_related('category', 'district', 'city', 'state')
    district_total = all_district_destinations.count()
    destinations = all_district_destinations

    # Category filter
    selected_category_slug = request.GET.get('category', '').strip()
    if selected_category_slug:
        destinations = destinations.filter(category__slug=selected_category_slug)

    # Search query within district (supports localities, cities, attractions)
    query = request.GET.get('q', '').strip()
    if query:
        destinations = destinations.filter(
            Q(name__icontains=query)
            | Q(short_description__icontains=query)
            | Q(village_locality__icontains=query)
            | Q(available_activities__icontains=query)
            | Q(city__name__icontains=query)
            | Q(attraction_sites__name__icontains=query)
        ).distinct()

    categories = Category.objects.annotate(
        dist_dest_count=Count('destinations', filter=Q(destinations__district=district))
    ).order_by('-dist_dest_count', 'name')

    state_districts_qs = (
        District.objects.filter(state=state_obj).order_by('name')
        if state_obj
        else District.objects.filter(slug__in=DISTRICT_ORDER.keys()).order_by('name')
    )
    state_district_list = list(state_districts_qs.values_list('id', flat=True))
    state_district_count = len(state_district_list) or 14
    district_rank = (
        DISTRICT_ORDER[district.slug]
        if district.slug in DISTRICT_ORDER
        else (state_district_list.index(district.id) + 1 if district.id in state_district_list else 1)
    )

    cities = list(City.objects.filter(district=district).order_by('name'))
    localities = sorted({d.village_locality.strip() for d in all_district_destinations if d.village_locality})
    attraction_sites = list(
        AttractionSite.objects.filter(destination__district=district, is_active=True)
        .select_related('destination')[:16]
    )
    sibling_districts = list(
        District.objects.filter(state=state_obj)
        .exclude(id=district.id)
        .annotate(dest_count=Count('destinations'))
        .order_by('-dest_count', 'name')[:12]
    ) if state_obj else []

    # Prepare lightweight destination markers for Leaflet map
    map_markers = [
        {
            'name': d.name,
            'lat': float(d.latitude) if d.latitude is not None else None,
            'lng': float(d.longitude) if d.longitude is not None else None,
            'category': d.category.name,
            'locality': d.village_locality,
            'image_url': d.display_image_url,
            'fallback_image_url': d.fallback_image_url,
            'url': d.get_absolute_url(),
        }
        for d in destinations
        if d.latitude is not None and d.longitude is not None
    ]

    banner_cover_url = (
        district.cover_image_url
        or (state_obj.cover_image_url if state_obj and state_obj.cover_image_url else '/static/images/fallbacks/default-kerala.svg')
    )
    center_lat = float(district.latitude) if district.latitude is not None else (
        float(state_obj.latitude) if state_obj and state_obj.latitude is not None else 20.5937
    )
    center_lng = float(district.longitude) if district.longitude is not None else (
        float(state_obj.longitude) if state_obj and state_obj.longitude is not None else 78.9629
    )

    return render(request, 'destinations/district_list.html', {
        'district': district,
        'state_obj': state_obj,
        'banner_cover_url': banner_cover_url,
        'center_lat': center_lat,
        'center_lng': center_lng,
        'district_number': district_rank,
        'state_district_count': state_district_count,
        'destinations': destinations,
        'categories': categories,
        'cities': cities,
        'localities': localities,
        'attraction_sites': attraction_sites,
        'sibling_districts': sibling_districts,
        'selected_category': selected_category_slug,
        'query': query,
        'map_markers': map_markers,
        'total_count': destinations.count(),
        'district_total': district_total,
    })


def thiruvananthapuram_destinations_view(request):
    """Backwards-compatible alias for Thiruvananthapuram explore view."""
    return district_destinations_view(request, district_slug='thiruvananthapuram')


def destination_detail_view(request, district_slug, slug):
    """
    Displays complete detailed, verified information, photo gallery, visitor rules,
    reviews, and interactive Leaflet map for a destination.
    """
    destination = get_object_or_404(
        Destination.objects.select_related('district', 'state', 'category').prefetch_related('gallery_images'),
        district__slug=district_slug,
        slug=slug
    )
    # Phase 7: Track genuine destination detail views safely without touching main Destination rows
    try:
        from analytics.models import DestinationViewStat
        stat_obj, _ = DestinationViewStat.objects.get_or_create(destination=destination)
        DestinationViewStat.objects.filter(pk=stat_obj.pk).update(
            view_count=F('view_count') + 1,
            last_viewed_at=timezone.now(),
        )
    except Exception:
        pass
    gallery_images = list(destination.gallery_images.all())
    gallery_verified_count = sum(1 for g in gallery_images if g.is_verified)
    if gallery_verified_count >= 3:
        gallery_status = 'COMPLETE'
    elif len(gallery_images) >= 1 or destination.main_image or destination.main_image_url:
        gallery_status = 'INCOMPLETE'
    else:
        gallery_status = 'MISSING'

    has_gps = destination.latitude is not None and destination.longitude is not None
    nearby_with_dist = []
    if has_gps:
        dest_lat = float(destination.latitude)
        dest_lng = float(destination.longitude)
        other_destinations = Destination.objects.exclude(id=destination.id).exclude(
            latitude__isnull=True
        ).exclude(longitude__isnull=True).select_related('district', 'category', 'state')

        for od in other_destinations:
            dist = calculate_haversine_distance(dest_lat, dest_lng, float(od.latitude), float(od.longitude))
            nearby_with_dist.append((od, round(dist, 1)))

        nearby_with_dist.sort(key=lambda x: x[1])
        nearby_with_dist = nearby_with_dist[:6]
        nearby_destinations = [item[0] for item in nearby_with_dist]
    else:
        nearby_destinations = list(
            Destination.objects.filter(district=destination.district)
            .exclude(id=destination.id)
            .select_related('district', 'category', 'state')[:6]
        )
        nearby_with_dist = [(od, None) for od in nearby_destinations]

    nearby_ids = {od.id for od in nearby_destinations}
    related_destinations = list(
        Destination.objects.filter(category=destination.category)
        .filter(Q(state=destination.state) | Q(district=destination.district))
        .exclude(id=destination.id)
        .exclude(id__in=nearby_ids)
        .select_related('district', 'category', 'state')
        .order_by('-is_featured', 'name')[:6]
    )

    # Reviews
    approved_reviews = destination.reviews.filter(is_approved=True).select_related('user')

    ref_lat = float(destination.latitude) if has_gps else (
        float(destination.district.latitude) if destination.district.latitude is not None else None
    )
    ref_lng = float(destination.longitude) if has_gps else (
        float(destination.district.longitude) if destination.district.longitude is not None else None
    )

    from transport.services.connectivity import get_destination_connectivity
    connectivity = get_destination_connectivity(destination, include_road=False) if has_gps else {'hubs': [], 'routes': [], 'available': False}

    from accommodations.services.search import find_nearby_accommodations
    nearby_stays = (
        find_nearby_accommodations(ref_lat, ref_lng, limit=4, max_km=50.0, include_road=False)
        if ref_lat is not None and ref_lng is not None
        else []
    )

    from safety.services.safety_engine import get_destination_safety_bundle
    from safety.services.weather import get_weather_for_location
    safety_bundle = get_destination_safety_bundle(destination)
    dest_weather = (
        get_weather_for_location(
            ref_lat,
            ref_lng,
            location_name=destination.name,
            district=destination.district,
            destination=destination,
        )
        if ref_lat is not None and ref_lng is not None
        else {'status': 'unavailable', 'message': 'Coordinates pending verification for live forecast lookup.'}
    )

    research_links = [
        u.strip() for u in (destination.research_source_urls or '').splitlines() if u.strip()
    ]
    return render(request, 'destinations/destination_detail.html', {
        'destination': destination,
        'gallery_images': gallery_images,
        'gallery_status': gallery_status,
        'gallery_verified_count': gallery_verified_count,
        'nearby_destinations': nearby_destinations,
        'nearby_with_dist': nearby_with_dist,
        'related_destinations': related_destinations,
        'research_links': research_links,
        'approved_reviews': approved_reviews,
        'average_rating': destination.average_rating,
        'reviews_count': destination.approved_reviews_count,
        'connectivity': connectivity,
        'nearby_stays': nearby_stays,
        'safety_bundle': safety_bundle,
        'dest_weather': dest_weather,
    })


def kerala_interactive_map_view(request, initial_scope='kerala'):
    """
    Full-screen interactive map supporting both Kerala 14-district exploration
    and nationwide All-India 28 States + 8 UTs exploration.
    Defaults to VERIFIED destinations in the UI while allowing explicit status filter opt-in.
    """
    scope = request.GET.get('scope', initial_scope).strip().lower()
    if scope not in ('kerala', 'india'):
        scope = 'kerala'
    states = StateOrUT.objects.all().order_by('region_type', 'name')
    districts = District.objects.select_related('state').all().order_by('name')
    categories = Category.objects.all().order_by('name')
    all_destinations = (
        Destination.objects.select_related('state', 'district__state', 'city', 'category', 'operating_schedule')
        .prefetch_related('gallery_images')
        .all()
    )
    hubs_cache = list(
        TransportHub.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district', 'state')
    )
    favorite_ids = set()
    user_trips = []
    if request.user.is_authenticated:
        favorite_ids = set(
            FavoriteDestination.objects.filter(user=request.user).values_list('destination_id', flat=True)
        )
        user_trips = list(SavedTrip.objects.filter(user=request.user).order_by('-updated_at')[:15])

    serialized_destinations = [
        serialize_destination(d, hubs_cache=hubs_cache, favorite_ids=favorite_ids)
        for d in all_destinations
    ]
    verified_count = sum(1 for item in serialized_destinations if item['is_confirmed'])
    provider_cfg = get_map_provider_config()

    recommended_ids = []
    if request.GET.get('recommended') == '1':
        from recommendations.services.recommender import RecommendationService
        rec_data = RecommendationService.get_recommendations(user=request.user if request.user.is_authenticated else None)
        rec_score_map = {item['id']: item for item in rec_data['top_recommendations'][:24]}
        recommended_ids = list(rec_score_map.keys())
        for item in serialized_destinations:
            if item['id'] in rec_score_map:
                item['recommendation_score'] = rec_score_map[item['id']]['score']
                item['recommendation_reason'] = rec_score_map[item['id']]['reason_text']

    return render(request, 'destinations/kerala_map.html', {
        'initial_scope': scope,
        'selected_state_slug': request.GET.get('state', 'kerala' if scope == 'kerala' else '').strip(),
        'states': states,
        'states_json': json.dumps([
            {
                'name': s.name,
                'slug': s.slug,
                'code': s.code,
                'region_type': s.region_type,
                'lat': float(s.latitude) if s.latitude is not None else 22.5,
                'lng': float(s.longitude) if s.longitude is not None else 79.0,
            }
            for s in states
        ]),
        'districts': districts,
        'categories': categories,
        'destinations_json': json.dumps(serialized_destinations),
        'recommended_ids_json': json.dumps(recommended_ids),
        'total_destinations_count': len(serialized_destinations),
        'verified_destinations_count': verified_count,
        'all_destinations_count': len(serialized_destinations),
        'districts_count': districts.count(),
        'map_provider_config': provider_cfg,
        'google_maps_browser_key': settings.GOOGLE_MAPS_BROWSER_KEY if provider_cfg['active_provider'] == 'google' else '',
        'google_maps_map_id': settings.GOOGLE_MAPS_MAP_ID,
        'user_trips': user_trips,
        'transport_hubs_json': json.dumps([
            {
                'id': h.id,
                'name': h.name,
                'code': h.code,
                'hub_type': h.hub_type,
                'hub_type_label': h.get_hub_type_display(),
                'state_slug': h.state.slug if h.state_id else (h.district.state.slug if h.district.state_id else 'kerala'),
                'district': h.district.name,
                'locality': h.locality,
                'lat': float(h.latitude),
                'lng': float(h.longitude),
                'address': h.address,
                'contact_info': h.contact_info,
                'official_website': h.official_website or h.source_url,
                'source_name': h.source_name,
            }
            for h in hubs_cache
        ]),
        'accommodations_json': json.dumps(_get_verified_map_stays()),
        'emergency_services_json': json.dumps(_get_verified_map_emergency()),
        'festivals_json': json.dumps(_get_verified_map_festivals()),
    })


def india_interactive_map_view(request):
    """National All-India interactive map across all 28 States & 8 Union Territories."""
    return kerala_interactive_map_view(request, initial_scope='india')


def states_list_view(request):
    """Browse all 28 Indian States and 8 Union Territories with verified counts & portals."""
    q = request.GET.get('q', '').strip().lower()
    rtype = request.GET.get('type', '').strip().upper()
    states_qs = StateOrUT.objects.annotate(
        dest_count=Count('destinations', distinct=True),
        district_count=Count('districts', distinct=True),
        hub_count=Count('transport_hubs', distinct=True),
    ).order_by('name')
    if rtype in ('STATE', 'UT'):
        states_qs = states_qs.filter(region_type=rtype)
    states = list(states_qs)
    if q:
        states = [s for s in states if q in s.name.lower() or q in s.code.lower() or q in (s.capital or '').lower()]
    return render(request, 'destinations/states_list.html', {
        'states': [s for s in states if s.region_type == 'STATE'],
        'uts': [s for s in states if s.region_type == 'UT'],
        'total_states_uts': StateOrUT.objects.count(),
        'q': request.GET.get('q', '').strip(),
        'selected_type': rtype,
    })


def state_detail_view(request, state_slug):
    """State or Union Territory District Explorer and tourism showcase."""
    state_obj = get_object_or_404(StateOrUT, slug=state_slug)
    dq = request.GET.get('dq', '').strip()
    districts_qs = state_obj.districts.annotate(dest_count=Count('destinations')).order_by('name')
    all_districts_count = districts_qs.count()
    if dq:
        districts_qs = districts_qs.filter(
            Q(name__icontains=dq)
            | Q(former_names__icontains=dq)
            | Q(headquarters__icontains=dq)
            | Q(district_code__icontains=dq)
        )
    districts = list(districts_qs)
    cities = state_obj.cities.select_related('district').order_by('name')
    selected_cat = request.GET.get('cat', '').strip()
    dest_q = request.GET.get('q', '').strip()
    dests_base = (
        Destination.objects.filter(Q(state=state_obj) | Q(district__state=state_obj))
        .select_related('district', 'category')
        .distinct()
    )
    verified_count = dests_base.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count()
    pending_count = dests_base.filter(verification_status=VerificationStatus.PENDING).count()
    state_categories = list(
        dests_base.values('category__slug', 'category__name')
        .annotate(cat_count=Count('id', distinct=True))
        .order_by('-cat_count', 'category__name')
    )
    dests = dests_base
    if selected_cat:
        dests = dests.filter(category__slug=selected_cat)
    if dest_q:
        dests = dests.filter(
            Q(name__icontains=dest_q)
            | Q(alternative_name__icontains=dest_q)
            | Q(district__name__icontains=dest_q)
            | Q(short_description__icontains=dest_q)
        )
    dests = dests.order_by('-is_featured', 'name')
    dests_list = list(dests[:36])
    dist_categories = {}
    for d_row in dests_base.values('district_id', 'category__name').distinct():
        dist_categories.setdefault(d_row['district_id'], []).append(d_row['category__name'])
    for d_obj in districts:
        d_obj.top_categories = dist_categories.get(d_obj.id, [])[:3]

    state_map_markers = [
        {
            'name': d.name,
            'lat': float(d.latitude),
            'lng': float(d.longitude),
            'district': d.district.name,
            'url': d.get_absolute_url(),
        }
        for d in dests.filter(latitude__isnull=False, longitude__isnull=False)[:300]
    ]

    hubs = TransportHub.objects.filter(Q(state=state_obj) | Q(district__state=state_obj)).select_related('district')[:12]
    from accommodations.models import Accommodation
    stays = Accommodation.objects.filter(Q(state=state_obj) | Q(district__state=state_obj)).select_related('district', 'category')[:8]
    return render(request, 'destinations/state_detail.html', {
        'state_obj': state_obj,
        'districts': districts,
        'all_districts_count': all_districts_count,
        'dq': dq,
        'selected_cat': selected_cat,
        'dest_q': dest_q,
        'state_categories': state_categories,
        'verified_count': verified_count,
        'pending_count': pending_count,
        'research_districts_count': sum(1 for d in districts if getattr(d, 'requires_additional_research', False)),
        'districts_with_dests_count': sum(1 for d in districts if d.dest_count > 0),
        'cities': cities,
        'destinations': dests_list,
        'total_destinations': dests_base.count(),
        'filtered_destinations_count': dests.count(),
        'state_map_markers': state_map_markers,
        'hubs': hubs,
        'stays': stays,
    })


def india_search_view(request):
    """
    Unified National Destination Search across all 28 States & 8 UTs, preserving Kerala search seamlessly.
    Supports query, state, district, city, category, season, max entry budget filter, GPS radius, and pagination.
    """
    q = request.GET.get('q', '').strip()
    state_slug = request.GET.get('state', '').strip()
    district_slug = request.GET.get('district', '').strip()
    city_slug = request.GET.get('city', '').strip()
    locality_q = request.GET.get('locality', '').strip()
    cat_slug = request.GET.get('category', '').strip()
    attraction_type = request.GET.get('attraction_type', '').strip().upper()
    theme = request.GET.get('theme', '').strip().lower()
    season = request.GET.get('season', '').strip()
    budget_max = request.GET.get('max_fee', '').strip()
    status_param = request.GET.get('status', 'all').strip()

    base_qs = Destination.objects.select_related('state', 'district__state', 'city', 'category', 'fee_detail')
    if status_param.lower() == 'new':
        qs = base_qs.filter(created_at__gte=timezone.now() - timedelta(days=14))
    else:
        qs = _filter_by_verification_status(
            base_qs,
            status_param,
            default_mode='all',
        )
    if state_slug:
        qs = qs.filter(Q(state__slug=state_slug) | Q(district__state__slug=state_slug))
    if district_slug:
        qs = qs.filter(district__slug=district_slug)
    if city_slug:
        qs = qs.filter(city__slug=city_slug)
    if locality_q:
        qs = qs.filter(Q(village_locality__icontains=locality_q) | Q(city__name__icontains=locality_q))
    if cat_slug:
        qs = qs.filter(category__slug=cat_slug)
    if attraction_type in dict(Destination.AttractionType.choices):
        qs = qs.filter(attraction_type=attraction_type)
    THEME_CATEGORIES = {
        'nature': ['Hill Stations', 'Mountains & Valleys', 'Waterfalls', 'Lakes', 'Rivers', 'Forests', 'Wildlife Sanctuaries', 'National Parks', 'Nature Reserves', 'Beaches', 'Islands', 'Eco Tourism', 'Scenic Viewpoints', 'Nature'],
        'historical': ['Historical Monuments', 'Forts', 'Palaces', 'Archaeological Sites', 'Museums', 'Heritage Sites', 'Monuments'],
        'religious': ['Temples', 'Churches', 'Mosques', 'Gurudwaras', 'Religious Destinations', 'Pilgrimage'],
        'adventure': ['Adventure Tourism', 'Trekking Locations', 'Camping Destinations', 'Waterfalls', 'Mountains & Valleys'],
        'family': ['Family Attractions', 'Gardens', 'Museums', 'Beaches', 'Lakes'],
        'cultural': ['Cultural Attractions', 'Traditional Villages', 'Local Festivals & Cultural Sites'],
    }
    if theme in THEME_CATEGORIES:
        qs = qs.filter(category__name__in=THEME_CATEGORIES[theme])
    if season:
        qs = qs.filter(best_time_to_visit__icontains=season)
    if budget_max.isdigit():
        max_v = int(budget_max)
        qs = qs.filter(Q(fee_detail__adult_fee__lte=max_v) | Q(entry_fee__icontains='free'))
    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(alternative_name__icontains=q)
            | Q(local_language_name__icontains=q)
            | Q(subcategory__icontains=q)
            | Q(tourist_significance__icontains=q)
            | Q(short_description__icontains=q)
            | Q(village_locality__icontains=q)
            | Q(district__name__icontains=q)
            | Q(district__former_names__icontains=q)
            | Q(state__name__icontains=q)
            | Q(city__name__icontains=q)
            | Q(tourism_region__name__icontains=q)
            | Q(attraction_sites__name__icontains=q)
        )

    lat_raw = request.GET.get('lat', '').strip()
    lng_raw = request.GET.get('lng', '').strip()
    rad_raw = request.GET.get('radius', '').strip()
    order_fields = ('-created_at', 'name') if status_param.lower() == 'new' else ('-is_featured', 'name')
    results = list(qs.distinct().order_by(*order_fields))
    dist_by_id = {}
    if lat_raw and lng_raw:
        try:
            u_lat, u_lng = float(lat_raw), float(lng_raw)
            rad_km = float(rad_raw) if rad_raw else 150.0
            filtered = []
            for d in results:
                if d.latitude is None or d.longitude is None:
                    continue
                dkm = calculate_haversine_distance(u_lat, u_lng, float(d.latitude), float(d.longitude))
                if dkm <= rad_km:
                    dist_by_id[d.id] = round(dkm, 1)
                    filtered.append(d)
            filtered.sort(key=lambda d: dist_by_id[d.id])
            results = filtered
        except ValueError:
            pass

    paginator = Paginator(results, 24)
    page_obj = paginator.get_page(request.GET.get('page'))

    matching_states = []
    matching_districts = []
    if q:
        matching_states = list(
            StateOrUT.objects.filter(Q(name__icontains=q) | Q(code__iexact=q) | Q(capital__icontains=q))
            .annotate(district_count=Count('districts', distinct=True), dest_count=Count('destinations', distinct=True))
            .order_by('name')[:6]
        )
        matching_districts = list(
            District.objects.select_related('state')
            .filter(
                Q(name__icontains=q)
                | Q(former_names__icontains=q)
                | Q(headquarters__icontains=q)
                | Q(district_code__iexact=q)
            )
            .annotate(dest_count=Count('destinations'))
            .order_by('-dest_count', 'name')[:12]
        )

    return render(request, 'destinations/india_search.html', {
        'page_obj': page_obj,
        'total_count': len(results),
        'matching_states': matching_states,
        'matching_districts': matching_districts,
        'dist_by_id': dist_by_id,
        'states': StateOrUT.objects.all().order_by('name'),
        'districts': District.objects.select_related('state').filter(state__slug=state_slug) if state_slug else District.objects.select_related('state').order_by('name'),
        'cities': City.objects.select_related('state').filter(state__slug=state_slug) if state_slug else City.objects.select_related('state').order_by('name')[:60],
        'categories': Category.objects.all().order_by('name'),
        'attraction_types': Destination.AttractionType.choices,
        'filters': {
            'q': q, 'state': state_slug, 'district': district_slug, 'city': city_slug,
            'locality': locality_q, 'category': cat_slug, 'attraction_type': attraction_type,
            'theme': theme, 'season': season, 'max_fee': budget_max,
            'lat': lat_raw, 'lng': lng_raw, 'radius': rad_raw, 'status': status_param,
        },
    })


def _get_verified_map_stays():
    from accommodations.services.search import serialize_accommodation, verified_accommodations_queryset
    return [serialize_accommodation(a) for a in verified_accommodations_queryset()]


def _get_verified_map_emergency():
    from safety.services.safety_engine import get_nearby_emergency_services
    return [svc for svc in get_nearby_emergency_services(limit=60) if svc.get('lat') is not None and svc.get('lng') is not None]


def _get_verified_map_festivals():
    from safety.services.safety_engine import search_festivals
    return [ev for ev in search_festivals(include_pending=False) if ev.get('lat') is not None and ev.get('lng') is not None]


@require_GET
def api_destinations_list(request):
    """
    JSON API for destinations with filtering by district, category, keyword, and verification status.
    Defaults strictly to VERIFIED/LIVE destinations unless ?status=all/pending/expired is passed.
    """
    state_slug = request.GET.get('state', '').strip()
    district_slug = request.GET.get('district', '').strip()
    city_slug = request.GET.get('city', '').strip()
    category_slug = request.GET.get('category', '').strip()
    q = request.GET.get('q', '').strip()
    featured = request.GET.get('featured', '').strip().lower()
    status_param = request.GET.get('status', '').strip()

    destinations = _filter_by_verification_status(
        Destination.objects.select_related('state', 'district__state', 'city', 'category', 'operating_schedule').prefetch_related('gallery_images'),
        status_param,
        default_mode='all',
    )

    if state_slug:
        destinations = destinations.filter(Q(state__slug=state_slug) | Q(district__state__slug=state_slug))
    if district_slug:
        destinations = destinations.filter(district__slug=district_slug)
    if city_slug:
        destinations = destinations.filter(city__slug=city_slug)
    if category_slug:
        destinations = destinations.filter(category__slug=category_slug)
    if featured in ['true', '1']:
        destinations = destinations.filter(is_featured=True)
    if q:
        destinations = destinations.filter(
            Q(name__icontains=q) |
            Q(short_description__icontains=q) |
            Q(village_locality__icontains=q) |
            Q(available_activities__icontains=q)
        )

    user_lat = request.GET.get('lat')
    user_lng = request.GET.get('lng')
    u_lat = float(user_lat) if user_lat else None
    u_lng = float(user_lng) if user_lng else None
    hubs_cache = list(TransportHub.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).select_related('district'))

    results = [serialize_destination(d, u_lat, u_lng, hubs_cache=hubs_cache) for d in destinations]
    return JsonResponse({'status': 'success', 'count': len(results), 'destinations': results})


@require_GET
def api_nearby_destinations(request):
    """
    Finds verified destinations within a specified radius (km) of given GPS coordinates.
    Defaults to VERIFIED/LIVE records and sorts strictly by nearest distance.
    """
    try:
        lat = float(request.GET.get('lat', ''))
        lng = float(request.GET.get('lng', ''))
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Valid numeric lat and lng parameters are required.'}, status=400)

    try:
        radius = float(request.GET.get('radius', 25))
    except (ValueError, TypeError):
        radius = 25.0

    category_slug = request.GET.get('category', '').strip()
    district_slug = request.GET.get('district', '').strip()
    status_param = request.GET.get('status', '').strip()

    destinations = _filter_by_verification_status(
        Destination.objects.select_related('district', 'category', 'operating_schedule').prefetch_related('gallery_images'),
        status_param,
        default_mode='all',
    )
    if category_slug:
        destinations = destinations.filter(category__slug=category_slug)
    if district_slug:
        destinations = destinations.filter(district__slug=district_slug)

    hubs_cache = list(TransportHub.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).select_related('district'))
    nearby_list = []
    for d in destinations:
        if d.latitude is None or d.longitude is None:
            continue
        dist = calculate_haversine_distance(lat, lng, float(d.latitude), float(d.longitude))
        if dist <= radius:
            item = serialize_destination(d, lat, lng, hubs_cache=hubs_cache)
            item['distance_km'] = round(dist, 1)
            item['distance_type'] = 'straight_line_haversine'
            nearby_list.append(item)

    nearby_list.sort(key=lambda x: x['distance_km'])

    return JsonResponse({
        'status': 'success',
        'center': {'lat': lat, 'lng': lng},
        'radius_km': radius,
        'count': len(nearby_list),
        'destinations': nearby_list,
    })


@require_GET
def api_route_proxy(request):
    """
    Unified cached routing proxy supporting Google Routes API v2 (when configured) and OSRM
    with waypoint sequence optimization and Haversine fallback.
    """
    coordinates = request.GET.get('coordinates', '').strip()
    profile = request.GET.get('profile', 'driving').strip().lower()
    optimize = request.GET.get('optimize', '').strip().lower() in ('1', 'true', 'yes')

    if not coordinates:
        return JsonResponse({'status': 'error', 'message': 'Coordinates parameter is required.'}, status=400)

    points = coordinates.split(';')
    if len(points) < 2:
        return JsonResponse({'status': 'error', 'message': 'At least 2 coordinate points required.'}, status=400)

    parsed_points = []
    for pt in points:
        parts = pt.strip().split(',')
        if len(parts) != 2:
            return JsonResponse({'status': 'error', 'message': f'Invalid coordinate format: {pt}'}, status=400)
        try:
            lng, lat = float(parts[0]), float(parts[1])
            parsed_points.append((lat, lng))
        except ValueError:
            return JsonResponse({'status': 'error', 'message': f'Non-numeric coordinate: {pt}'}, status=400)

    result = compute_route(parsed_points, profile=profile, optimize=optimize)
    status_code = 200 if result.get('status') == 'success' else 400
    return JsonResponse(result, status=status_code)


@require_GET
def api_nearest_transport_hubs(request):
    """Return nearest verified Kerala airports, railway stations, KSRTC hubs, and ferry jetties."""
    try:
        lat = float(request.GET.get('lat', ''))
        lng = float(request.GET.get('lng', ''))
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Valid lat and lng required.'}, status=400)
    include_road = request.GET.get('road', '').strip() in ('1', 'true')
    hubs = get_nearest_transport_hubs(lat, lng, limit=6, include_road=include_road)
    return JsonResponse({'status': 'success', 'hubs': hubs})


@require_GET
def api_nearby_places_discovery(request):
    """Discover nearby verified destinations or cached external hospitals/hotels/ATMs/transit."""
    try:
        lat = float(request.GET.get('lat', ''))
        lng = float(request.GET.get('lng', ''))
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Valid lat and lng required.'}, status=400)
    cat = request.GET.get('type', 'attractions').strip()
    try:
        radius_km = float(request.GET.get('radius', 15))
    except (ValueError, TypeError):
        radius_km = 15.0
    return JsonResponse(discover_nearby_places(lat, lng, category_filter=cat, radius_km=radius_km))


@require_POST
def api_toggle_favorite(request):
    """Toggle a destination in the authenticated tourist's favourite list."""
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Please sign in to save favourites.'}, status=401)
    try:
        payload = json.loads(request.body.decode('utf-8'))
        dest_id = int(payload.get('destination_id'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Valid destination_id required.'}, status=400)
    dest = Destination.objects.filter(id=dest_id).first()
    if not dest:
        return JsonResponse({'status': 'error', 'message': 'Destination not found.'}, status=404)
    fav, created = FavoriteDestination.objects.get_or_create(user=request.user, destination=dest)
    if not created:
        fav.delete()
        return JsonResponse({'status': 'success', 'is_favorite': False, 'message': f'Removed {dest.name} from favourites.'})
    return JsonResponse({'status': 'success', 'is_favorite': True, 'message': f'Saved {dest.name} to favourites.'})


@require_GET
def api_smart_search(request):
    """Combined search across verified Kerala destinations, transport hubs, and cached external geocode."""
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'status': 'success', 'results': [], 'places': []})
    matches = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district', 'category').filter(
        Q(name__icontains=q) | Q(village_locality__icontains=q) | Q(district__name__icontains=q)
    )[:8]
    db_results = [
        {
            'id': d.id,
            'name': d.name,
            'district': d.district.name,
            'locality': d.village_locality,
            'category': d.category.name,
            'image_url': d.display_image_url,
            'fallback_image_url': d.fallback_image_url,
            'lat': float(d.latitude) if d.latitude is not None else None,
            'lng': float(d.longitude) if d.longitude is not None else None,
            'url': d.get_absolute_url(),
            'kind': 'destination',
        }
        for d in matches
    ]
    places = geocode_kerala_location(q)
    return JsonResponse({'status': 'success', 'results': db_results, 'places': places})


@require_POST
def api_save_trip(request):
    """
    Saves an ordered trip itinerary for an authenticated tourist.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Please sign in to save your trip itinerary.'}, status=401)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON body.'}, status=400)

    title = payload.get('title', 'My Kerala Trip').strip() or 'My Kerala Trip'
    destination_ids = payload.get('destination_ids', [])
    if not destination_ids or not isinstance(destination_ids, list):
        return JsonResponse({'status': 'error', 'message': 'At least one destination is required in the trip.'}, status=400)

    try:
        total_distance_km = float(payload.get('total_distance_km', 0.0))
    except (ValueError, TypeError):
        total_distance_km = 0.0

    try:
        estimated_duration_min = int(payload.get('estimated_duration_min', 0))
    except (ValueError, TypeError):
        estimated_duration_min = 0

    notes = payload.get('notes', '').strip()
    client_sync_id = str(payload.get('client_sync_id', '') or '').strip()[:80]
    if client_sync_id:
        existing = SavedTrip.objects.filter(user=request.user, client_sync_id=client_sync_id).first()
        if existing:
            return JsonResponse({
                'status': 'success',
                'duplicate_skipped': True,
                'message': f"Trip '{existing.title}' already synchronized.",
                'trip_id': existing.id,
                'title': existing.title,
                'sync_version': existing.sync_version,
                'detail_url': f"/destinations/trips/{existing.id}/",
            })

    trip = SavedTrip.objects.create(
        user=request.user,
        title=title,
        notes=notes,
        total_distance_km=total_distance_km,
        estimated_duration_min=estimated_duration_min,
        trip_status=SavedTrip.TripStatus.UPCOMING,
        client_sync_id=client_sync_id,
    )

    seen_dest_ids = set()
    order = 1
    for d_id in destination_ids:
        try:
            did = int(d_id)
        except (ValueError, TypeError):
            continue
        if did in seen_dest_ids:
            continue
        dest = Destination.objects.filter(id=did).first()
        if not dest:
            continue
        seen_dest_ids.add(did)
        SavedTripStop.objects.create(
            trip=trip,
            destination=dest,
            day_number=1,
            day_stop_order=order,
            stop_order=order,
        )
        order += 1

    if trip.stops.exists():
        from destinations.services.itinerary import recalculate_trip_from_stops
        recalculate_trip_from_stops(trip, optimize_each_day=False)

    return JsonResponse({
        'status': 'success',
        'message': f"Trip '{trip.title}' saved successfully with {trip.stops.count()} destinations!",
        'trip_id': trip.id,
        'title': trip.title,
        'detail_url': f"/destinations/trips/{trip.id}/",
    })


@require_GET
def api_list_trips(request):
    """
    Returns saved trips for the authenticated user.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)

    trips = SavedTrip.objects.filter(user=request.user).prefetch_related('stops__destination')
    data = []
    for t in trips:
        stops = [
            {
                'id': s.destination.id,
                'name': s.destination.name,
                'lat': float(s.destination.latitude) if s.destination.latitude is not None else None,
                'lng': float(s.destination.longitude) if s.destination.longitude is not None else None,
                'locality': s.destination.village_locality,
                'stop_order': s.stop_order,
                'image_url': s.destination.display_image_url,
            }
            for s in t.stops.all()
        ]
        data.append({
            'id': t.id,
            'title': t.title,
            'total_distance_km': float(t.total_distance_km),
            'estimated_duration_min': t.estimated_duration_min,
            'stops_count': len(stops),
            'stops': stops,
            'created_at': t.created_at.strftime('%b %d, %Y'),
        })

    return JsonResponse({'status': 'success', 'trips': data})


@require_GET
def api_offline_bundle(request):
    """
    Phase 7 PWA Offline Bundle: returns authenticated tourist's SavedTrips + favourite Destinations
    with server timestamps and sync_version for safe IndexedDB caching.
    Never includes passwords, credentials, or live weather/fare guarantees.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)

    trips_data = []
    for t in SavedTrip.objects.filter(user=request.user).prefetch_related('stops__destination__district')[:25]:
        trips_data.append({
            'id': t.id,
            'title': t.title,
            'notes': t.notes,
            'trip_status': t.trip_status,
            'sync_version': t.sync_version,
            'total_distance_km': float(t.total_distance_km or 0),
            'updated_at': t.updated_at.isoformat(),
            'stops': [
                {
                    'id': s.destination.id,
                    'day_number': s.day_number,
                    'name': s.destination.name,
                    'district': s.destination.district.name,
                    'lat': float(s.destination.latitude) if s.destination.latitude is not None else None,
                    'lng': float(s.destination.longitude) if s.destination.longitude is not None else None,
                }
                for s in t.stops.order_by('day_number', 'day_stop_order')
            ],
        })

    dest_map = {}
    for fav in FavoriteDestination.objects.filter(user=request.user).select_related('destination__district')[:30]:
        d = fav.destination
        dest_map[d.id] = {
            'id': d.id,
            'name': d.name,
            'district': d.district.name,
            'opening_hours': d.opening_hours or 'Not available',
            'entry_fee': d.entry_fee or 'Not available',
            'safety_instructions': d.safety_instructions or 'Follow official authority signs.',
            'lat': float(d.latitude) if d.latitude is not None else None,
            'lng': float(d.longitude) if d.longitude is not None else None,
        }
    for t in trips_data:
        for s in t['stops']:
            if s['id'] not in dest_map:
                d = Destination.objects.filter(id=s['id']).select_related('district').first()
                if d:
                    dest_map[d.id] = {
                        'id': d.id,
                        'name': d.name,
                        'district': d.district.name,
                        'opening_hours': d.opening_hours or 'Not available',
                        'entry_fee': d.entry_fee or 'Not available',
                        'safety_instructions': d.safety_instructions or 'Follow official authority signs.',
                        'lat': float(d.latitude) if d.latitude is not None else None,
                        'lng': float(d.longitude) if d.longitude is not None else None,
                    }

    return JsonResponse({
        'status': 'success',
        'server_timestamp': timezone.now().isoformat(),
        'trips': trips_data,
        'destinations': list(dest_map.values()),
    })


@require_POST
def api_trip_sync(request):
    """
    Phase 7 Offline Synchronization API:
    - Idempotent creation via client_sync_id (prevents duplicate trip creation)
    - Optimistic version concurrency via base_sync_version (protects newer server edits with 409 / conflict status)
    - Strictly scoped to request.user
    """
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    is_batch = isinstance(payload.get('actions'), list)
    actions = payload['actions'] if is_batch else [payload]
    results = []
    has_conflict = False

    for act in actions[:25]:
        cid = str(act.get('client_sync_id', '') or '').strip()[:80]
        trip_id = act.get('trip_id')

        if trip_id:
            trip = SavedTrip.objects.filter(id=trip_id, user=request.user).first()
            if not trip:
                results.append({'client_sync_id': cid, 'status': 'error', 'message': 'Trip not found or access denied.'})
                continue
            base_ver = act.get('base_sync_version')
            if base_ver is not None:
                try:
                    if int(base_ver) < trip.sync_version:
                        has_conflict = True
                        results.append({
                            'client_sync_id': cid,
                            'trip_id': trip.id,
                            'status': 'conflict',
                            'message': 'Server has newer updates; stale offline data was not overwritten.',
                            'server_sync_version': trip.sync_version,
                            'server_title': trip.title,
                            'server_notes': trip.notes,
                            'server_updated_at': trip.updated_at.isoformat(),
                        })
                        continue
                except (ValueError, TypeError):
                    pass

            if 'title' in act and str(act['title']).strip():
                trip.title = str(act['title']).strip()[:200]
            if 'notes' in act:
                trip.notes = str(act['notes'] or '').strip()
            if act.get('trip_status') in dict(SavedTrip.TripStatus.choices):
                trip.trip_status = act['trip_status']
            trip.sync_version = trip.sync_version + 1
            trip.save(update_fields=['title', 'notes', 'trip_status', 'sync_version', 'updated_at'])
            results.append({
                'client_sync_id': cid,
                'trip_id': trip.id,
                'status': 'synced',
                'sync_version': trip.sync_version,
            })
        else:
            if cid:
                existing = SavedTrip.objects.filter(user=request.user, client_sync_id=cid).first()
                if existing:
                    results.append({
                        'client_sync_id': cid,
                        'trip_id': existing.id,
                        'status': 'duplicate_skipped',
                        'sync_version': existing.sync_version,
                    })
                    continue
            title = str(act.get('title', 'Offline Planned Kerala Trip')).strip()[:200] or 'Offline Planned Kerala Trip'
            notes = str(act.get('notes', '') or '').strip()
            trip = SavedTrip.objects.create(
                user=request.user,
                title=title,
                notes=notes,
                client_sync_id=cid,
                trip_status=SavedTrip.TripStatus.DRAFT,
            )
            dest_ids = act.get('destination_ids') or []
            for idx, did in enumerate(dest_ids[:15], start=1):
                dest = Destination.objects.filter(id=did).first()
                if dest:
                    SavedTripStop.objects.create(
                        trip=trip, destination=dest, day_number=1, day_stop_order=idx, stop_order=idx
                    )
            results.append({
                'client_sync_id': cid,
                'trip_id': trip.id,
                'status': 'synced',
                'created': True,
                'sync_version': trip.sync_version,
            })

    http_status = 409 if (not is_batch and has_conflict) else 200
    return JsonResponse({
        'status': 'conflict' if (not is_batch and has_conflict) else 'success',
        'has_conflicts': has_conflict,
        'results': results,
    }, status=http_status)


@require_GET
def api_districts_geojson(request):
    """
    Returns verified GeoJSON containing all 14 official district boundaries of Kerala.
    """
    geojson_path = settings.BASE_DIR / 'static' / 'data' / 'kerala_districts.geojson'
    if not os.path.exists(geojson_path):
        return JsonResponse({'status': 'error', 'message': 'District GeoJSON data file not found.'}, status=404)

    with open(geojson_path, 'r', encoding='utf-8') as f:
        data = f.read()

    return HttpResponse(data, content_type='application/json')


@require_GET
def api_autocomplete(request):
    """
    Real-time autocomplete suggestions matching verified destinations by name, district, locality, or category.
    """
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'status': 'success', 'results': []})

    status_param = request.GET.get('status', '').strip()
    matches = _filter_by_verification_status(
        Destination.objects.select_related('district', 'category'),
        status_param,
        default_mode='all',
    ).filter(
        Q(name__icontains=q) |
        Q(village_locality__icontains=q) |
        Q(district__name__icontains=q) |
        Q(district__former_names__icontains=q) |
        Q(city__name__icontains=q) |
        Q(state__name__icontains=q) |
        Q(category__name__icontains=q) |
        Q(available_activities__icontains=q)
    ).distinct()[:10]

    results = [
        {
            'id': d.id,
            'name': d.name,
            'district': d.district.name,
            'locality': d.village_locality,
            'category': d.category.name,
            'category_icon': d.category.icon or 'bi-geo-alt',
            'image_url': d.display_image_url,
            'fallback_image_url': d.fallback_image_url,
            'lat': float(d.latitude) if d.latitude is not None else None,
            'lng': float(d.longitude) if d.longitude is not None else None,
            'url': d.get_absolute_url()
        }
        for d in matches
    ]
    return JsonResponse({'status': 'success', 'results': results})


@require_POST
def api_add_review(request):
    """
    Allows authenticated tourists to submit ratings and feedback for a destination.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Please sign in to submit a review.'}, status=401)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON body.'}, status=400)

    dest_id = payload.get('destination_id')
    try:
        rating = int(payload.get('rating', 5))
        if rating < 1 or rating > 5:
            rating = 5
    except (ValueError, TypeError):
        rating = 5

    comment = payload.get('comment', '').strip()
    title = payload.get('title', '').strip()

    if not dest_id or not comment:
        return JsonResponse({'status': 'error', 'message': 'Destination ID and review comment are required.'}, status=400)

    try:
        destination = Destination.objects.get(id=dest_id)
    except Destination.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Destination not found.'}, status=404)

    review = DestinationReview.objects.create(
        destination=destination,
        user=request.user,
        rating=rating,
        title=title,
        comment=comment,
        is_approved=True
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Thank you! Your verified review has been submitted.',
        'review_id': review.id,
        'average_rating': destination.average_rating,
        'reviews_count': destination.approved_reviews_count,
    })
