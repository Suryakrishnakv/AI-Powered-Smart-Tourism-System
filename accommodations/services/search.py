from decimal import Decimal
from django.db.models import Prefetch, Q

from accommodations.models import (
    Accommodation,
    AccommodationAvailability,
    AccommodationPricing,
    AccommodationRoomType,
    AccommodationVerificationStatus,
)
from destinations.models import Destination
from destinations.services.itinerary import KERALA_CITY_COORDS
from destinations.services.routing import calculate_haversine_km
from transport.services.connectivity import get_true_road_metrics


LIVE_PRICE_UNAVAILABLE_MSG = 'Published room tariff is currently unavailable. Please verify current rates on the official booking portal.'
LIVE_AVAIL_UNAVAILABLE_MSG = 'Live room availability is currently unavailable. Confirm availability directly with the official provider.'


def verified_accommodations_queryset():
    """Base strictly VERIFIED queryset excluding PENDING, EXPIRED, and REJECTED stays."""
    return (
        Accommodation.objects.filter(verification_status=AccommodationVerificationStatus.VERIFIED)
        .select_related('category', 'district', 'data_source')
        .prefetch_related(
            'facilities',
            'gallery_images',
            Prefetch(
                'room_types',
                queryset=AccommodationRoomType.objects.prefetch_related(
                    Prefetch('pricings', queryset=AccommodationPricing.objects.filter(is_current=True))
                ),
            ),
            'availability_records',
        )
    )


def serialize_accommodation(acc, ref_lat=None, ref_lng=None, include_road=False, is_favourite=False):
    """Serialize an Accommodation record with honest distance and pricing attribution."""
    alat, alng = float(acc.latitude), float(acc.longitude)
    straight_km = (
        round(calculate_haversine_km(ref_lat, ref_lng, alat, alng), 2)
        if ref_lat is not None and ref_lng is not None
        else None
    )
    road_km = None
    road_min = None
    road_provider = 'not_requested'
    if include_road and straight_km is not None and straight_km <= 150.0:
        road_km, road_min, road_provider = get_true_road_metrics(ref_lat, ref_lng, alat, alng)

    room_rows = []
    lowest_pricing = None
    for rt in acc.room_types.all():
        current_price = next((p for p in rt.pricings.all() if p.is_current), None)
        if current_price and current_price.published_price is not None:
            if lowest_pricing is None or current_price.published_price < lowest_pricing['published_price']:
                lowest_pricing = {
                    'published_price': current_price.published_price,
                    'price_basis': current_price.price_basis,
                    'price_basis_label': current_price.get_price_basis_display(),
                    'price_nature': current_price.price_nature,
                    'price_nature_label': current_price.get_price_nature_display(),
                    'meal_inclusion': current_price.get_meal_inclusion_display(),
                    'tax_notes': current_price.tax_notes,
                }
        room_rows.append({
            'id': rt.id,
            'room_category': rt.room_category,
            'room_category_label': rt.get_room_category_display(),
            'room_name': rt.room_name,
            'max_occupancy': rt.max_occupancy,
            'number_of_beds': rt.number_of_beds,
            'total_rooms_count': rt.total_rooms_count,
            'has_ac': rt.has_ac,
            'has_attached_bathroom': rt.has_attached_bathroom,
            'is_accessible': rt.is_accessible,
            'published_price': float(current_price.published_price) if (current_price and current_price.published_price is not None) else None,
            'price_basis': current_price.get_price_basis_display() if current_price else 'Not available',
            'price_nature': current_price.get_price_nature_display() if current_price else 'Tariff Currently Unavailable',
        })

    avail = next(iter(acc.availability_records.all()), None)
    directions_url = (
        f'https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route={ref_lat:.6f}%2C{ref_lng:.6f}%3B{alat:.6f}%2C{alng:.6f}'
        if ref_lat is not None and ref_lng is not None
        else acc.directions_url
    )

    return {
        'id': acc.id,
        'name': acc.name,
        'slug': acc.slug,
        'detail_url': acc.get_absolute_url(),
        'category': acc.category.name,
        'category_slug': acc.category.slug,
        'category_icon': acc.category.icon,
        'map_marker_group': acc.category.map_marker_group,
        'district': acc.district.name,
        'district_slug': acc.district.slug,
        'locality': acc.locality or 'Not available',
        'full_address': acc.full_address or 'Not available',
        'provider_name': acc.provider_name or 'Not available',
        'lat': alat,
        'lng': alng,
        'description': acc.description,
        'image_url': acc.display_image_url,
        'fallback_image_url': acc.fallback_image_url,
        'has_verified_photo': acc.has_verified_photo,
        'facilities': [{'name': f.name, 'slug': f.slug, 'icon': f.icon} for f in acc.facilities.all()],
        'has_ac': acc.has_ac,
        'has_attached_bathroom': acc.has_attached_bathroom,
        'has_food_facility': acc.has_food_facility,
        'has_parking': acc.has_parking,
        'is_family_friendly': acc.is_family_friendly,
        'is_wheelchair_accessible': acc.is_wheelchair_accessible,
        'accessibility_info': acc.accessibility_info or 'Not available',
        'check_in_time': acc.check_in_time or 'Not available',
        'check_out_time': acc.check_out_time or 'Not available',
        'cancellation_policy': acc.cancellation_policy or 'Not available',
        'contact_number': acc.contact_number or 'Not available',
        'official_website': acc.official_website,
        'booking_url': acc.booking_url or acc.official_website,
        'source_name': acc.source_name,
        'source_url': acc.source_url,
        'verification_status': acc.verification_status,
        'last_verified_date': acc.last_verified_date.isoformat() if acc.last_verified_date else None,
        'straight_line_km': straight_km,
        'road_distance_km': road_km,
        'road_duration_min': road_min,
        'road_provider': road_provider,
        'directions_url': directions_url,
        'rooms': room_rows,
        'lowest_price': float(lowest_pricing['published_price']) if lowest_pricing else None,
        'lowest_price_basis': lowest_pricing['price_basis_label'] if lowest_pricing else 'Not available',
        'lowest_price_nature': lowest_pricing['price_nature_label'] if lowest_pricing else 'Published tariff not integrated',
        'price_display': (
            f"Rs. {lowest_pricing['published_price']} ({lowest_pricing['price_basis_label']})"
            if lowest_pricing
            else 'Not available (check official portal)'
        ),
        'availability_mode': avail.get_availability_mode_display() if avail else 'Verify on Official Portal',
        'availability_notice': avail.status_message if avail else LIVE_AVAIL_UNAVAILABLE_MSG,
        'is_live_availability': bool(avail and avail.is_live_api_verified),
        'is_favourite': is_favourite,
    }


def resolve_stay_reference_coords(destination_id=None, district_slug='', location_text=''):
    """Resolve optional (lat, lng, label) strictly from verified Destination, District, or KERALA_CITY_COORDS."""
    if destination_id and str(destination_id).isdigit():
        dest = Destination.objects.filter(id=int(destination_id)).select_related('district').first()
        if dest:
            return float(dest.latitude), float(dest.longitude), dest.name

    loc = (location_text or '').strip().lower()
    if loc:
        dest_match = Destination.objects.filter(
            Q(name__icontains=loc) | Q(village_locality__icontains=loc)
        ).first()
        if dest_match:
            return float(dest_match.latitude), float(dest_match.longitude), dest_match.name
        if loc in KERALA_CITY_COORDS:
            c = KERALA_CITY_COORDS[loc]
            return c[0], c[1], location_text.strip()
        for key, c in KERALA_CITY_COORDS.items():
            if key in loc:
                return c[0], c[1], location_text.strip()

    if district_slug:
        from destinations.models import District
        dist = District.objects.filter(slug=district_slug).first()
        if dist:
            return float(dist.latitude), float(dist.longitude), dist.name

    return None, None, ''


def search_accommodations(
    query='',
    district_slug='',
    category_slug='',
    destination_id=None,
    nearby_location='',
    adults=2,
    children=0,
    rooms=1,
    min_budget=None,
    max_budget=None,
    facility_slugs=None,
    family_only=False,
    accessible_only=False,
    ac_only=False,
    sort_by='distance',
    include_road=False,
    favourite_ids=None,
    include_pending=False,
    is_staff=False,
):
    """Filter and sort Kerala accommodations strictly respecting verification status and capacity."""
    if include_pending and is_staff:
        qs = Accommodation.objects.filter(
            verification_status__in=[
                AccommodationVerificationStatus.VERIFIED,
                AccommodationVerificationStatus.PENDING,
            ]
        ).select_related('category', 'district', 'data_source').prefetch_related(
            'facilities', 'gallery_images', 'room_types__pricings', 'availability_records'
        )
    else:
        qs = verified_accommodations_queryset()

    if district_slug:
        qs = qs.filter(district__slug=district_slug)
    if category_slug:
        qs = qs.filter(Q(category__slug=category_slug) | Q(category__map_marker_group=category_slug.upper()))
    if query:
        qs = qs.filter(
            Q(name__icontains=query)
            | Q(locality__icontains=query)
            | Q(provider_name__icontains=query)
            | Q(district__name__icontains=query)
            | Q(category__name__icontains=query)
        )
    if family_only:
        qs = qs.filter(is_family_friendly=True)
    if accessible_only:
        qs = qs.filter(is_wheelchair_accessible=True)
    if ac_only:
        qs = qs.filter(has_ac=True)
    if facility_slugs:
        for fslug in facility_slugs:
            qs = qs.filter(facilities__slug=fslug)

    qs = qs.distinct()
    ref_lat, ref_lng, ref_label = resolve_stay_reference_coords(
        destination_id=destination_id,
        district_slug=district_slug,
        location_text=nearby_location,
    )

    required_pax = max(1, int(adults or 1)) + max(0, int(children or 0))
    req_rooms = max(1, int(rooms or 1))
    fav_set = set(favourite_ids or ())

    results = []
    for idx, acc in enumerate(qs):
        # Capacity check across property's room types (if room types exist)
        room_list = list(acc.room_types.all())
        if room_list:
            max_cap = max(r.max_occupancy for r in room_list) * req_rooms
            if max_cap < required_pax:
                continue

        item = serialize_accommodation(
            acc,
            ref_lat=ref_lat,
            ref_lng=ref_lng,
            include_road=bool(include_road and idx < 6),
            is_favourite=(acc.id in fav_set),
        )

        # Budget filtering: if explicit min/max budget set, compare against published_price when present
        lp = item['lowest_price']
        if min_budget is not None or max_budget is not None:
            if lp is None:
                continue
            if min_budget is not None and lp < float(min_budget):
                continue
            if max_budget is not None and lp > float(max_budget):
                continue

        results.append(item)

    if sort_by == 'price_low':
        results.sort(key=lambda r: (r['lowest_price'] is None, r['lowest_price'] or 999999, r['name']))
    elif sort_by == 'price_high':
        results.sort(key=lambda r: (r['lowest_price'] is None, -(r['lowest_price'] or 0), r['name']))
    elif sort_by == 'name':
        results.sort(key=lambda r: r['name'])
    elif ref_lat is not None and ref_lng is not None:
        results.sort(key=lambda r: (r['straight_line_km'] is None, r['straight_line_km'] or 9999, r['name']))
    else:
        results.sort(key=lambda r: (r['district'], r['name']))

    return {
        'results': results,
        'count': len(results),
        'reference': {'lat': ref_lat, 'lng': ref_lng, 'label': ref_label},
    }


def find_nearby_accommodations(lat, lng, limit=6, max_km=50.0, include_road=False, favourite_ids=None):
    """Locate nearest VERIFIED accommodations sorted strictly by Haversine distance (+ optional OSRM road km)."""
    fav_set = set(favourite_ids or ())
    candidates = []
    for acc in verified_accommodations_queryset():
        d_km = calculate_haversine_km(lat, lng, float(acc.latitude), float(acc.longitude))
        if d_km <= max_km:
            candidates.append((d_km, acc))
    candidates.sort(key=lambda pair: pair[0])

    out = []
    for idx, (_d, acc) in enumerate(candidates[:limit]):
        out.append(
            serialize_accommodation(
                acc,
                ref_lat=lat,
                ref_lng=lng,
                include_road=bool(include_road and idx < 4),
                is_favourite=(acc.id in fav_set),
            )
        )
    return out
