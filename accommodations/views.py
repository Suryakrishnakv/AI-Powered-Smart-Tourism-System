from decimal import Decimal, InvalidOperation
import json

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accommodations.models import (
    Accommodation,
    AccommodationAvailability,
    AccommodationCategory,
    AccommodationDataSource,
    AccommodationFacility,
    AccommodationImage,
    AccommodationPricing,
    AccommodationRoomType,
    AccommodationVerificationHistory,
    AccommodationVerificationStatus,
    TouristFavouriteAccommodation,
    TripAccommodation,
    validate_stay_image,
)
from accommodations.services.pricing import calculate_trip_accommodation_summary
from accommodations.services.recommender import AccommodationRecommendationService
from accommodations.services.search import (
    LIVE_AVAIL_UNAVAILABLE_MSG,
    LIVE_PRICE_UNAVAILABLE_MSG,
    find_nearby_accommodations,
    search_accommodations,
    serialize_accommodation,
    verified_accommodations_queryset,
)
from core.models import VerificationStatus
from destinations.models import Destination, District, SavedTrip
from destinations.services.itinerary import calculate_trip_expenses


def _user_favourite_ids(user):
    if user and getattr(user, 'is_authenticated', False):
        return set(
            TouristFavouriteAccommodation.objects.filter(user=user).values_list('accommodation_id', flat=True)
        )
    return set()


def _parse_int(val, default=1, min_val=1, max_val=50):
    try:
        return max(min_val, min(max_val, int(val)))
    except (TypeError, ValueError):
        return default


def _parse_decimal(val):
    raw = str(val or '').strip()
    if not raw:
        return None
    try:
        d = Decimal(raw)
        return d if d >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def accommodation_search_view(request):
    """Find Your Stay in Kerala — responsive search, filters, sorting, and AI recommendations."""
    q = request.GET.get('q', '').strip()
    district_slug = request.GET.get('district', '').strip()
    category_slug = request.GET.get('category', '').strip()
    dest_id = request.GET.get('destination_id', '').strip()
    nearby_loc = request.GET.get('location', '').strip()
    check_in = request.GET.get('check_in', '').strip()
    check_out = request.GET.get('check_out', '').strip()
    adults = _parse_int(request.GET.get('adults', 2), default=2, min_val=1, max_val=20)
    children = _parse_int(request.GET.get('children', 0), default=0, min_val=0, max_val=15)
    rooms = _parse_int(request.GET.get('rooms', 1), default=1, min_val=1, max_val=10)
    min_budget = _parse_decimal(request.GET.get('min_budget'))
    max_budget = _parse_decimal(request.GET.get('max_budget'))
    facility_slugs = [f for f in request.GET.getlist('facility') if f.strip()]
    family_only = request.GET.get('family_friendly') == '1'
    accessible_only = request.GET.get('accessible') == '1'
    ac_only = request.GET.get('ac') == '1'
    sort_by = request.GET.get('sort', 'distance').strip()

    fav_ids = _user_favourite_ids(request.user)
    search_data = search_accommodations(
        query=q,
        district_slug=district_slug,
        category_slug=category_slug,
        destination_id=dest_id or None,
        nearby_location=nearby_loc,
        adults=adults,
        children=children,
        rooms=rooms,
        min_budget=min_budget,
        max_budget=max_budget,
        facility_slugs=facility_slugs,
        family_only=family_only,
        accessible_only=accessible_only,
        ac_only=ac_only,
        sort_by=sort_by,
        include_road=False,
        favourite_ids=fav_ids,
    )

    paginator = Paginator(search_data['results'], 12)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    ai_reco = AccommodationRecommendationService.recommend(
        user=request.user,
        destination_id=dest_id or None,
        location_query=nearby_loc or q,
        district_slug=district_slug,
        budget_total=max_budget,
        travellers=adults + children,
        rooms=rooms,
        accessible_only=accessible_only,
        family_friendly=family_only,
        limit=4,
        favourite_ids=fav_ids,
    )

    user_trips = (
        SavedTrip.objects.filter(user=request.user).order_by('-updated_at')[:12]
        if request.user.is_authenticated
        else []
    )

    return render(request, 'accommodations/search.html', {
        'page_obj': page_obj,
        'total_count': search_data['count'],
        'reference': search_data['reference'],
        'ai_recommendations': ai_reco['recommendations'],
        'districts': District.objects.all().order_by('name'),
        'categories': AccommodationCategory.objects.all().order_by('display_order', 'name'),
        'facilities': AccommodationFacility.objects.all().order_by('name'),
        'destinations': Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district').order_by('district__name', 'name'),
        'user_trips': user_trips,
        'filters': {
            'q': q,
            'district': district_slug,
            'category': category_slug,
            'destination_id': dest_id,
            'location': nearby_loc,
            'check_in': check_in,
            'check_out': check_out,
            'adults': adults,
            'children': children,
            'rooms': rooms,
            'min_budget': request.GET.get('min_budget', ''),
            'max_budget': request.GET.get('max_budget', ''),
            'facility_slugs': facility_slugs,
            'family_friendly': family_only,
            'accessible': accessible_only,
            'ac': ac_only,
            'sort': sort_by,
        },
        'live_avail_msg': LIVE_AVAIL_UNAVAILABLE_MSG,
        'live_price_msg': LIVE_PRICE_UNAVAILABLE_MSG,
    })


def accommodation_list_view(request):
    """District-wise verified accommodation listing across all 14 Kerala districts."""
    fav_ids = _user_favourite_ids(request.user)
    districts = District.objects.all().order_by('name')
    grouped = []
    for d in districts:
        stays = [
            serialize_accommodation(a, is_favourite=(a.id in fav_ids))
            for a in verified_accommodations_queryset().filter(district=d)
        ]
        if stays:
            grouped.append({'district': d, 'stays': stays})

    return render(request, 'accommodations/listing.html', {
        'grouped_districts': grouped,
        'categories': AccommodationCategory.objects.all().order_by('display_order', 'name'),
        'total_verified': Accommodation.objects.filter(
            verification_status=AccommodationVerificationStatus.VERIFIED
        ).count(),
    })


def accommodation_detail_view(request, slug):
    """Full verified accommodation details, rooms, pricing transparency, booking portal & Add-to-Trip."""
    qs = Accommodation.objects.select_related('category', 'district', 'data_source').prefetch_related(
        'facilities', 'gallery_images', 'room_types__pricings', 'availability_records'
    )
    if request.user.is_staff:
        acc = get_object_or_404(qs, slug=slug)
    else:
        acc = get_object_or_404(qs, slug=slug, verification_status=AccommodationVerificationStatus.VERIFIED)

    fav_ids = _user_favourite_ids(request.user)
    stay_data = serialize_accommodation(acc, is_favourite=(acc.id in fav_ids))

    # Nearby tourist destinations (VERIFIED only) sorted by straight-line GPS distance
    from destinations.services.routing import calculate_haversine_km
    nearby_dests = []
    for d in Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district', 'category'):
        dist_km = round(
            calculate_haversine_km(stay_data['lat'], stay_data['lng'], float(d.latitude), float(d.longitude)), 2
        )
        if dist_km <= 35.0:
            nearby_dests.append({
                'id': d.id,
                'name': d.name,
                'district': d.district.name,
                'category': d.category.name,
                'distance_km': dist_km,
                'detail_url': d.get_absolute_url(),
            })
    nearby_dests.sort(key=lambda item: item['distance_km'])

    user_trips = (
        SavedTrip.objects.filter(user=request.user).order_by('-updated_at')[:12]
        if request.user.is_authenticated
        else []
    )

    return render(request, 'accommodations/detail.html', {
        'acc': acc,
        'stay': stay_data,
        'nearby_destinations': nearby_dests[:6],
        'user_trips': user_trips,
        'cost_scopes': TripAccommodation.CostScope.choices,
        'live_avail_msg': LIVE_AVAIL_UNAVAILABLE_MSG,
    })


def nearby_accommodations_view(request):
    """Nearby Accommodation Finder using GPS coordinates or selected Kerala Destination."""
    dest_id = request.GET.get('destination_id', '').strip()
    lat_raw = request.GET.get('lat', '').strip()
    lng_raw = request.GET.get('lng', '').strip()

    destinations = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district').order_by('district__name', 'name')

    selected_dest = destinations.filter(id=int(dest_id)).first() if dest_id.isdigit() else None
    ref_lat, ref_lng = None, None
    ref_label = ''

    if selected_dest:
        ref_lat, ref_lng = float(selected_dest.latitude), float(selected_dest.longitude)
        ref_label = f'{selected_dest.name} ({selected_dest.district.name})'
    elif lat_raw and lng_raw:
        try:
            ref_lat, ref_lng = float(lat_raw), float(lng_raw)
            ref_label = f'Selected GPS ({ref_lat:.4f}, {ref_lng:.4f})'
        except ValueError:
            ref_lat = ref_lng = None

    nearby_stays = []
    if ref_lat is not None and ref_lng is not None:
        nearby_stays = find_nearby_accommodations(
            ref_lat, ref_lng, limit=12, max_km=80.0, include_road=False,
            favourite_ids=_user_favourite_ids(request.user),
        )

    return render(request, 'accommodations/nearby.html', {
        'destinations': destinations,
        'selected_dest': selected_dest,
        'ref_lat': ref_lat,
        'ref_lng': ref_lng,
        'ref_label': ref_label,
        'nearby_stays': nearby_stays,
    })


def compare_accommodations_view(request):
    """Side-by-side comparison of up to 4 verified Kerala stays without inventing ratings."""
    raw_ids = [x for x in request.GET.getlist('ids') if str(x).isdigit()]
    if not raw_ids and request.GET.get('ids_csv'):
        raw_ids = [x.strip() for x in request.GET.get('ids_csv', '').split(',') if x.strip().isdigit()]

    selected_ids = []
    for raw in raw_ids:
        iid = int(raw)
        if iid not in selected_ids:
            selected_ids.append(iid)
        if len(selected_ids) >= 4:
            break

    dest_id = request.GET.get('destination_id', '').strip()
    ref_dest = Destination.objects.filter(id=int(dest_id)).first() if dest_id.isdigit() else None
    ref_lat = float(ref_dest.latitude) if ref_dest else None
    ref_lng = float(ref_dest.longitude) if ref_dest else None

    fav_ids = _user_favourite_ids(request.user)
    compared = [
        serialize_accommodation(a, ref_lat=ref_lat, ref_lng=ref_lng, is_favourite=(a.id in fav_ids))
        for a in verified_accommodations_queryset().filter(id__in=selected_ids)
    ]

    all_verified = verified_accommodations_queryset().order_by('district__name', 'name')
    return render(request, 'accommodations/compare.html', {
        'compared': compared,
        'selected_ids': selected_ids,
        'all_verified': all_verified,
        'ref_dest': ref_dest,
    })


def accommodation_map_view(request):
    """Dedicated Accommodation Map covering Hotels, Resorts, Homestays, KTDC, Forest/Eco, Houseboats, Campsites."""
    fav_ids = _user_favourite_ids(request.user)
    stays = [
        serialize_accommodation(a, is_favourite=(a.id in fav_ids))
        for a in verified_accommodations_queryset()
    ]
    return render(request, 'accommodations/map.html', {
        'stays_json': stays,
        'districts': District.objects.all().order_by('name'),
        'marker_groups': AccommodationCategory.MapMarkerGroup.choices,
        'categories': AccommodationCategory.objects.all().order_by('display_order', 'name'),
        'stays_count': len(stays),
    })


@login_required(login_url='accounts:login')
def favourite_accommodations_view(request):
    """My Favourite Stays — tourist-private list."""
    favs = TouristFavouriteAccommodation.objects.filter(
        user=request.user,
        accommodation__verification_status=AccommodationVerificationStatus.VERIFIED,
    ).select_related('accommodation__category', 'accommodation__district').prefetch_related(
        'accommodation__facilities', 'accommodation__room_types__pricings', 'accommodation__availability_records'
    )
    items = [serialize_accommodation(f.accommodation, is_favourite=True) for f in favs]
    return render(request, 'accommodations/favourites.html', {
        'favourite_stays': items,
    })


# ---------------- JSON API ENDPOINTS ----------------

@require_GET
def api_accommodation_search(request):
    """JSON search & filter API strictly exposing VERIFIED properties to public callers."""
    facility_slugs = [f for f in request.GET.getlist('facility') if f.strip()]
    data = search_accommodations(
        query=request.GET.get('q', '').strip(),
        district_slug=request.GET.get('district', '').strip(),
        category_slug=request.GET.get('category', '').strip(),
        destination_id=request.GET.get('destination_id') or None,
        nearby_location=request.GET.get('location', '').strip(),
        adults=_parse_int(request.GET.get('adults', 2), 2, 1, 20),
        children=_parse_int(request.GET.get('children', 0), 0, 0, 15),
        rooms=_parse_int(request.GET.get('rooms', 1), 1, 1, 10),
        min_budget=_parse_decimal(request.GET.get('min_budget')),
        max_budget=_parse_decimal(request.GET.get('max_budget')),
        facility_slugs=facility_slugs,
        family_only=request.GET.get('family_friendly') == '1',
        accessible_only=request.GET.get('accessible') == '1',
        ac_only=request.GET.get('ac') == '1',
        sort_by=request.GET.get('sort', 'distance').strip(),
        include_road=request.GET.get('road', '').lower() in ('1', 'true'),
        favourite_ids=_user_favourite_ids(request.user),
        include_pending=request.GET.get('status') == 'all',
        is_staff=request.user.is_staff,
    )
    return JsonResponse({'status': 'success', **data})


@require_GET
def api_nearby_accommodations(request):
    """Nearby verified stays around a destination_id or lat/lng with optional OSRM road distance."""
    dest_id = request.GET.get('destination_id', '').strip()
    include_road = request.GET.get('road', '').lower() in ('1', 'true', 'yes')
    if dest_id.isdigit():
        dest = Destination.objects.filter(id=int(dest_id)).first()
        if not dest:
            return JsonResponse({'status': 'error', 'message': 'Destination not found.'}, status=404)
        lat, lng = float(dest.latitude), float(dest.longitude)
    else:
        try:
            lat = float(request.GET.get('lat', ''))
            lng = float(request.GET.get('lng', ''))
        except (TypeError, ValueError):
            return JsonResponse({'status': 'error', 'message': 'Valid lat/lng or destination_id required.'}, status=400)

    stays = find_nearby_accommodations(
        lat, lng, limit=8, max_km=80.0, include_road=include_road,
        favourite_ids=_user_favourite_ids(request.user),
    )
    return JsonResponse({'status': 'success', 'center': {'lat': lat, 'lng': lng}, 'count': len(stays), 'stays': stays})


@require_GET
def api_recommend_accommodations(request):
    """AI integrated accommodation recommendation JSON API."""
    result = AccommodationRecommendationService.recommend(
        user=request.user,
        destination_id=request.GET.get('destination_id') or None,
        location_query=request.GET.get('location', '').strip(),
        district_slug=request.GET.get('district', '').strip(),
        budget_total=_parse_decimal(request.GET.get('budget')),
        nights=_parse_int(request.GET.get('nights', 2), 2, 1, 30),
        travellers=_parse_int(request.GET.get('travellers', 2), 2, 1, 20),
        rooms=_parse_int(request.GET.get('rooms', 1), 1, 1, 10),
        accessible_only=request.GET.get('accessible') == '1',
        family_friendly=request.GET.get('family_friendly') == '1',
        limit=_parse_int(request.GET.get('limit', 8), 8, 1, 20),
        favourite_ids=_user_favourite_ids(request.user),
    )
    return JsonResponse({'status': 'success', **result})


@require_GET
def api_compare_accommodations(request):
    """JSON endpoint comparing up to 4 verified stays."""
    raw_ids = [int(x) for x in request.GET.get('ids', '').split(',') if x.strip().isdigit()][:4]
    stays = [serialize_accommodation(a) for a in verified_accommodations_queryset().filter(id__in=raw_ids)]
    return JsonResponse({'status': 'success', 'count': len(stays), 'stays': stays})


@require_POST
def api_toggle_favourite_accommodation(request):
    """Authenticated tourist-only toggle for saving favourite stays."""
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    try:
        payload = json.loads(request.body.decode('utf-8'))
        acc_id = int(payload.get('accommodation_id', 0))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    acc = Accommodation.objects.filter(
        id=acc_id, verification_status=AccommodationVerificationStatus.VERIFIED
    ).first()
    if not acc:
        return JsonResponse({'status': 'error', 'message': 'Verified accommodation not found.'}, status=404)

    fav = TouristFavouriteAccommodation.objects.filter(user=request.user, accommodation=acc).first()
    if fav:
        fav.delete()
        return JsonResponse({'status': 'success', 'is_favourite': False})
    TouristFavouriteAccommodation.objects.create(user=request.user, accommodation=acc)
    return JsonResponse({'status': 'success', 'is_favourite': True})


@require_http_methods(['GET', 'POST', 'DELETE'])
def api_trip_stays(request, trip_id):
    """Owner-only SavedTrip accommodation attachment, update, and expense sync endpoint."""
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    trip = SavedTrip.objects.filter(id=trip_id, user=request.user).first()
    if not trip:
        return JsonResponse({'status': 'error', 'message': 'Trip not found or access denied.'}, status=404)

    if request.method == 'GET':
        return JsonResponse({'status': 'success', 'summary': calculate_trip_accommodation_summary(trip)})

    if request.method == 'DELETE':
        stay_id = request.GET.get('stay_id', '').strip()
        if not stay_id.isdigit():
            return JsonResponse({'status': 'error', 'message': 'Valid stay_id required.'}, status=400)
        deleted, _ = TripAccommodation.objects.filter(id=int(stay_id), trip=trip).delete()
        if not deleted:
            return JsonResponse({'status': 'error', 'message': 'Stay entry not found.'}, status=404)
        calculate_trip_expenses(trip)
        return JsonResponse({'status': 'success', 'summary': calculate_trip_accommodation_summary(trip)})

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    acc_id = str(payload.get('accommodation_id', '')).strip()
    acc = Accommodation.objects.filter(
        id=int(acc_id), verification_status=AccommodationVerificationStatus.VERIFIED
    ).first() if acc_id.isdigit() else None
    if not acc:
        return JsonResponse({'status': 'error', 'message': 'Verified accommodation required.'}, status=400)

    rt_id = str(payload.get('room_type_id', '')).strip()
    rt = AccommodationRoomType.objects.filter(id=int(rt_id), accommodation=acc).first() if rt_id.isdigit() else None

    from datetime import date as dt_date
    check_in = None
    check_out = None
    if payload.get('check_in_date'):
        try:
            check_in = dt_date.fromisoformat(str(payload['check_in_date']).strip())
        except ValueError:
            return JsonResponse({'status': 'error', 'message': 'Invalid check_in_date format.'}, status=400)
    if payload.get('check_out_date'):
        try:
            check_out = dt_date.fromisoformat(str(payload['check_out_date']).strip())
        except ValueError:
            return JsonResponse({'status': 'error', 'message': 'Invalid check_out_date format.'}, status=400)
    if check_in and check_out and check_out <= check_in:
        return JsonResponse({'status': 'error', 'message': 'Check-out date must be after check-in date.'}, status=400)

    rooms_count = _parse_int(payload.get('rooms_count', 1), 1, 1, 20)
    nights_count = (check_out - check_in).days if (check_in and check_out) else _parse_int(payload.get('nights_count', 1), 1, 1, 30)
    start_day = _parse_int(payload.get('start_day_number', 1), 1, 1, 30)
    end_day = max(start_day, _parse_int(payload.get('end_day_number', start_day + nights_count), start_day + nights_count, 1, 30))

    cost_raw = payload.get('entered_cost')
    entered_cost = _parse_decimal(cost_raw) if cost_raw not in (None, '') else None
    if cost_raw not in (None, '') and entered_cost is None:
        return JsonResponse({'status': 'error', 'message': 'Invalid non-negative numeric cost.'}, status=400)

    scope = payload.get('pricing_scope', TripAccommodation.CostScope.TOTAL_BOOKING if entered_cost is not None else TripAccommodation.CostScope.UNAVAILABLE)
    if scope not in dict(TripAccommodation.CostScope.choices):
        scope = TripAccommodation.CostScope.TOTAL_BOOKING

    stay = TripAccommodation.objects.create(
        trip=trip,
        accommodation=acc,
        room_type=rt,
        check_in_date=check_in,
        check_out_date=check_out,
        start_day_number=start_day,
        end_day_number=end_day,
        rooms_count=rooms_count,
        nights_count=nights_count,
        pricing_scope=scope,
        entered_cost=entered_cost,
        cost_basis_note=str(payload.get('cost_basis_note', 'User Entered')).strip()[:150],
        notes=str(payload.get('notes', '')).strip()[:255],
    )
    expenses = calculate_trip_expenses(trip)
    return JsonResponse({
        'status': 'success',
        'stay_id': stay.id,
        'summary': calculate_trip_accommodation_summary(trip),
        'trip_accommodation_cost': str(expenses['accommodation_cost']),
        'total_estimated_cost': str(expenses['total_estimated_cost']),
    })


# ---------------- ADMIN ACCOMMODATION MANAGEMENT ----------------

@staff_member_required
def admin_accommodation_manager_view(request):
    """Staff-only Kerala accommodation verification, room/pricing, photo upload & audit console."""
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()

        if action == 'create_stay':
            dist = get_object_or_404(District, id=request.POST.get('district_id'))
            cat = get_object_or_404(AccommodationCategory, id=request.POST.get('category_id'))
            name = request.POST.get('name', '').strip()
            try:
                lat_val = Decimal(str(request.POST.get('latitude')))
                lng_val = Decimal(str(request.POST.get('longitude')))
            except (InvalidOperation, TypeError):
                messages.error(request, 'Valid Kerala latitude and longitude are required.')
                return redirect('accommodations:admin_manager')

            if Accommodation.objects.filter(name__iexact=name, district=dist).exists():
                messages.warning(request, f'Accommodation "{name}" already exists in {dist.name}.')
                return redirect('accommodations:admin_manager')

            acc = Accommodation(
                name=name,
                slug=slugify(f'{name}-{dist.slug}')[:220],
                category=cat,
                district=dist,
                provider_name=request.POST.get('provider_name', '').strip(),
                locality=request.POST.get('locality', '').strip(),
                full_address=request.POST.get('full_address', '').strip(),
                latitude=lat_val,
                longitude=lng_val,
                description=request.POST.get('description', '').strip() or f'Verified stay in {dist.name}.',
                contact_number=request.POST.get('contact_number', '').strip(),
                official_website=request.POST.get('official_website', '').strip(),
                booking_url=request.POST.get('booking_url', '').strip(),
                source_name=request.POST.get('source_name', '').strip() or 'Official Kerala Tourism Source',
                source_url=request.POST.get('official_website', '').strip(),
                verification_status=request.POST.get('verification_status', AccommodationVerificationStatus.PENDING),
                last_verified_date=timezone.now().date(),
                verified_by=request.user,
            )
            try:
                acc.full_clean()
                acc.save()
            except ValidationError as exc:
                messages.error(request, f'Validation error: {exc}')
                return redirect('accommodations:admin_manager')

            AccommodationVerificationHistory.objects.create(
                accommodation=acc,
                entity_type='ACCOMMODATION',
                entity_id=acc.id,
                entity_label=acc.name,
                changed_by=request.user,
                old_status='',
                new_status=acc.verification_status,
                change_summary='Created accommodation property via Admin Stay Manager',
                source_reference=acc.source_url or acc.source_name,
            )
            messages.success(request, f'Added property "{acc.name}" ({acc.verification_status}).')
            return redirect('accommodations:admin_manager')

        if action == 'update_stay':
            acc = get_object_or_404(Accommodation, id=request.POST.get('accommodation_id'))
            old_status = acc.verification_status
            try:
                acc.latitude = Decimal(str(request.POST.get('latitude')))
                acc.longitude = Decimal(str(request.POST.get('longitude')))
            except (InvalidOperation, TypeError):
                pass
            acc.verification_status = request.POST.get('verification_status', acc.verification_status)
            acc.contact_number = request.POST.get('contact_number', acc.contact_number).strip()
            acc.booking_url = request.POST.get('booking_url', acc.booking_url).strip()
            acc.source_name = request.POST.get('source_name', acc.source_name).strip()
            acc.check_in_time = request.POST.get('check_in_time', acc.check_in_time).strip()
            acc.check_out_time = request.POST.get('check_out_time', acc.check_out_time).strip()
            acc.last_verified_date = timezone.now().date()
            acc.verified_by = request.user
            try:
                acc.full_clean()
                acc.save()
            except ValidationError as exc:
                messages.error(request, f'Update rejected: {exc}')
                return redirect('accommodations:admin_manager')

            AccommodationVerificationHistory.objects.create(
                accommodation=acc,
                entity_type='ACCOMMODATION',
                entity_id=acc.id,
                entity_label=acc.name,
                changed_by=request.user,
                old_status=old_status,
                new_status=acc.verification_status,
                change_summary=request.POST.get('change_note', 'Updated stay verification, contact, coords, or policy'),
                source_reference=acc.booking_url or acc.source_name,
            )
            messages.success(request, f'Saved updates for "{acc.name}".')
            return redirect('accommodations:admin_manager')

        if action == 'upsert_room_price':
            acc = get_object_or_404(Accommodation, id=request.POST.get('accommodation_id'))
            rname = request.POST.get('room_name', '').strip() or 'Standard Double Room'
            rcat = request.POST.get('room_category', AccommodationRoomType.RoomCategory.DOUBLE)
            occ = _parse_int(request.POST.get('max_occupancy', 2), 2, 1, 20)
            rt, _ = AccommodationRoomType.objects.update_or_create(
                accommodation=acc,
                room_name=rname,
                defaults={
                    'room_category': rcat,
                    'max_occupancy': occ,
                    'max_adults': occ,
                    'has_ac': request.POST.get('has_ac') == 'on',
                    'has_attached_bathroom': True,
                },
            )
            pub_price = _parse_decimal(request.POST.get('published_price'))
            basis = request.POST.get('price_basis', AccommodationPricing.PriceBasis.PER_ROOM_NIGHT)
            nature = request.POST.get(
                'price_nature',
                AccommodationPricing.PriceNature.PUBLISHED_TARIFF if pub_price is not None else AccommodationPricing.PriceNature.UNAVAILABLE,
            )
            src = request.POST.get('price_source', acc.source_name).strip()
            pricing, _ = AccommodationPricing.objects.update_or_create(
                room_type=rt,
                price_source=src,
                defaults={
                    'published_price': pub_price,
                    'price_basis': basis,
                    'price_nature': nature,
                    'tax_notes': request.POST.get('tax_notes', 'Taxes as per official portal').strip(),
                    'is_current': True,
                    'last_updated_date': timezone.now().date(),
                },
            )
            AccommodationVerificationHistory.objects.create(
                accommodation=acc,
                entity_type='ROOM_PRICING',
                entity_id=pricing.id,
                entity_label=f'{acc.name} / {rt.room_name}',
                changed_by=request.user,
                old_status='',
                new_status=nature,
                change_summary=f'Updated tariff to Rs.{pub_price} ({basis})',
                source_reference=src,
            )
            messages.success(request, f'Updated room pricing for "{acc.name} — {rt.room_name}".')
            return redirect('accommodations:admin_manager')

        if action == 'upload_photo':
            acc = get_object_or_404(Accommodation, id=request.POST.get('accommodation_id'))
            upload = request.FILES.get('photo_file')
            if not upload:
                messages.error(request, 'Please select a valid JPG, PNG, or WEBP image file.')
                return redirect('accommodations:admin_manager')
            try:
                validate_stay_image(upload)
            except ValidationError as exc:
                messages.error(request, str(exc))
                return redirect('accommodations:admin_manager')

            if request.POST.get('set_as_main') == '1':
                acc.main_image = upload
                acc.image_caption = request.POST.get('caption', acc.name).strip()
                acc.save(update_fields=['main_image', 'image_caption', 'updated_at'])
            else:
                AccommodationImage.objects.create(
                    accommodation=acc,
                    image=upload,
                    caption=request.POST.get('caption', acc.name).strip(),
                    source_name=request.POST.get('photo_source', acc.source_name).strip(),
                    is_verified_photo=True,
                )
            AccommodationVerificationHistory.objects.create(
                accommodation=acc,
                entity_type='PHOTO',
                entity_id=acc.id,
                entity_label=acc.name,
                changed_by=request.user,
                old_status=acc.verification_status,
                new_status=acc.verification_status,
                change_summary='Uploaded verified property photograph',
                source_reference=request.POST.get('photo_source', acc.source_name),
            )
            messages.success(request, f'Uploaded validated photograph for "{acc.name}".')
            return redirect('accommodations:admin_manager')

    status_filter = request.GET.get('status', '').strip().upper()
    district_filter = request.GET.get('district', '').strip()
    stays = Accommodation.objects.select_related('category', 'district').prefetch_related('room_types__pricings').all()
    if status_filter:
        stays = stays.filter(verification_status=status_filter)
    if district_filter:
        stays = stays.filter(district__slug=district_filter)

    all_stays = Accommodation.objects.all()
    missing_price_count = (
        Accommodation.objects.filter(
            Q(room_types__isnull=True) | ~Q(room_types__pricings__published_price__isnull=False)
        ).distinct().count()
    )
    missing_photo_count = all_stays.filter(Q(main_image='') & Q(main_image_url='')).count()
    district_counts = list(
        District.objects.annotate(stays_count=Count('accommodations')).order_by('name').values('name', 'slug', 'stays_count')
    )

    return render(request, 'accommodations/admin_manager.html', {
        'stays': stays,
        'all_stays_dropdown': all_stays.order_by('name'),
        'districts': District.objects.all().order_by('name'),
        'categories': AccommodationCategory.objects.all().order_by('display_order', 'name'),
        'room_categories': AccommodationRoomType.RoomCategory.choices,
        'status_choices': AccommodationVerificationStatus.choices,
        'price_basis_choices': AccommodationPricing.PriceBasis.choices,
        'price_nature_choices': AccommodationPricing.PriceNature.choices,
        'sources': AccommodationDataSource.objects.all(),
        'audit_logs': AccommodationVerificationHistory.objects.select_related('changed_by')[:25],
        'district_counts': district_counts,
        'selected_status': status_filter,
        'selected_district': district_filter,
        'metrics': {
            'total_stays': all_stays.count(),
            'verified_stays': all_stays.filter(verification_status=AccommodationVerificationStatus.VERIFIED).count(),
            'pending_stays': all_stays.filter(verification_status=AccommodationVerificationStatus.PENDING).count(),
            'expired_stays': all_stays.filter(verification_status=AccommodationVerificationStatus.EXPIRED).count(),
            'rejected_stays': all_stays.filter(verification_status=AccommodationVerificationStatus.REJECTED).count(),
            'missing_price_stays': missing_price_count,
            'missing_photo_stays': missing_photo_count,
        },
    })
