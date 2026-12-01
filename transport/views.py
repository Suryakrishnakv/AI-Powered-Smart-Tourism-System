import datetime
import json
from decimal import Decimal, InvalidOperation

from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from core.models import VerificationStatus
from destinations.models import Destination, District, SavedTrip, TransportHub
from destinations.services.itinerary import KERALA_CITY_COORDS, calculate_trip_expenses
from transport.models import (
    DataBasisChoices,
    DestinationTransportConnection,
    FareScopeChoices,
    TransportDataSource,
    TransportFare,
    TransportMode,
    TransportProvider,
    TransportRoute,
    TransportSchedule,
    TransportVerificationHistory,
    TripTransportSegment,
)
from transport.services.connectivity import (
    LIVE_UNAVAILABLE_MSG,
    find_nearest_hubs_grouped,
    get_destination_connectivity,
    get_true_road_metrics,
    plan_multimodal_journey,
    resolve_location_point,
    search_transport_to_destination,
    serialize_hub,
)
from transport.services.expenses import calculate_segment_transport_summary


def _parse_optional_date(raw_val):
    raw_val = (raw_val or '').strip()
    if not raw_val:
        return None
    try:
        return datetime.date.fromisoformat(raw_val)
    except ValueError:
        return None


def _verified_hubs_queryset():
    return TransportHub.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district')


def transport_search_view(request):
    """Find Transport to Destination search UI covering Kerala corridors, modes, and honest live gaps."""
    origin = request.GET.get('origin', '').strip()
    destination_q = request.GET.get('destination', '').strip()
    preferred_mode = request.GET.get('mode', '').strip().upper()
    travel_date = _parse_optional_date(request.GET.get('travel_date'))
    try:
        travellers = max(1, int(request.GET.get('travellers', 1)))
    except (TypeError, ValueError):
        travellers = 1

    search_results = None
    if origin or destination_q:
        search_results = search_transport_to_destination(
            origin_query=origin,
            dest_query=destination_q,
            preferred_mode=preferred_mode,
            travellers=travellers,
            travel_date=travel_date,
            include_road=True,
        )

    featured_corridors = TransportRoute.objects.filter(
        is_active=True,
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
    ).select_related('provider', 'origin_hub__district', 'destination_hub__district')[:10]

    sample_destinations = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district').order_by('district__name', 'name')[:120]

    return render(request, 'transport/transport_search.html', {
        'origin': origin,
        'destination_q': destination_q,
        'preferred_mode': preferred_mode,
        'travel_date': travel_date.isoformat() if travel_date else '',
        'travellers': travellers,
        'mode_choices': TransportMode.choices,
        'city_choices': sorted({k.title() for k in KERALA_CITY_COORDS.keys()}),
        'sample_destinations': sample_destinations,
        'search_results': search_results,
        'featured_corridors': featured_corridors,
        'live_unavailable_message': LIVE_UNAVAILABLE_MSG,
    })


def how_to_reach_view(request, destination_id=None):
    """Dedicated 'How to Reach This Destination' page with Airports, Rail, Bus, Water & Last-Mile info."""
    destinations = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district').order_by('district__name', 'name')

    dest = None
    if destination_id is not None:
        dest = get_object_or_404(Destination.objects.select_related('district', 'category'), id=destination_id)
    else:
        did = request.GET.get('destination_id', '').strip()
        if did.isdigit():
            dest = Destination.objects.select_related('district', 'category').filter(id=int(did)).first()
        if not dest:
            dest = destinations.first()

    include_road = request.GET.get('road', '1').strip() in ('1', 'true', 'yes')
    connectivity = get_destination_connectivity(dest, include_road=include_road) if dest else None

    return render(request, 'transport/how_to_reach.html', {
        'destination': dest,
        'destinations': destinations,
        'connectivity': connectivity,
        'live_unavailable_message': LIVE_UNAVAILABLE_MSG,
    })


def nearby_hubs_view(request):
    """Browse Kerala Airports, Railway Stations, KSRTC Stands, Ferry Jetties & Water Metro Terminals."""
    district_slug = request.GET.get('district', '').strip()
    hub_type = request.GET.get('hub_type', '').strip().upper()
    q = request.GET.get('q', '').strip()
    lat_raw = request.GET.get('lat', '').strip()
    lng_raw = request.GET.get('lng', '').strip()

    hubs_qs = _verified_hubs_queryset()
    if district_slug:
        hubs_qs = hubs_qs.filter(district__slug=district_slug)
    if hub_type:
        hubs_qs = hubs_qs.filter(hub_type=hub_type)
    if q:
        hubs_qs = hubs_qs.filter(
            Q(name__icontains=q) | Q(code__icontains=q) | Q(locality__icontains=q) | Q(address__icontains=q)
        )

    ref_lat, ref_lng = None, None
    try:
        if lat_raw and lng_raw:
            ref_lat, ref_lng = float(lat_raw), float(lng_raw)
    except ValueError:
        ref_lat, ref_lng = None, None

    hub_rows = [serialize_hub(h, ref_lat=ref_lat, ref_lng=ref_lng, include_road=False) for h in hubs_qs]
    if ref_lat is not None and ref_lng is not None:
        hub_rows.sort(key=lambda item: item['straight_line_km'] or 9999)

    paginator = Paginator(hub_rows, 24)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'transport/nearby_hubs.html', {
        'page_obj': page_obj,
        'hub_count': len(hub_rows),
        'districts': District.objects.all().order_by('name'),
        'hub_types': TransportHub.HubType.choices,
        'selected_district': district_slug,
        'selected_hub_type': hub_type,
        'query': q,
        'ref_lat': lat_raw,
        'ref_lng': lng_raw,
    })


def multimodal_journey_view(request):
    """Multi-Modal Journey Planner combining feeder, KSRTC/rail trunk routes, and verified last-mile steps."""
    origin = request.GET.get('origin', '').strip()
    dest_id = request.GET.get('destination_id', '').strip()
    try:
        travellers = max(1, int(request.GET.get('travellers', 1)))
    except (TypeError, ValueError):
        travellers = 1

    destinations = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district').order_by('district__name', 'name')

    selected_dest = destinations.filter(id=int(dest_id)).first() if dest_id.isdigit() else None
    journey = None
    if origin and selected_dest:
        journey = plan_multimodal_journey(origin, selected_dest, travellers=travellers, include_road=True)

    user_trips = (
        SavedTrip.objects.filter(user=request.user).order_by('-updated_at')[:12]
        if request.user.is_authenticated
        else []
    )

    return render(request, 'transport/multimodal_planner.html', {
        'origin': origin,
        'selected_dest': selected_dest,
        'destinations': destinations,
        'travellers': travellers,
        'journey': journey,
        'user_trips': user_trips,
        'city_choices': sorted({k.title() for k in KERALA_CITY_COORDS.keys()}),
    })


def transport_expense_calculator_view(request):
    """Interactive Multi-Modal Transport Expense Calculator synced with SavedTrips and manual entries."""
    trip = None
    trip_id = request.GET.get('trip_id', '').strip()
    if request.user.is_authenticated and trip_id.isdigit():
        trip = SavedTrip.objects.filter(id=int(trip_id), user=request.user).first()

    calc_result = None
    if request.method == 'POST':
        mode = request.POST.get('mode', TransportMode.BUS)
        basis = request.POST.get('fare_basis', DataBasisChoices.USER_ENTERED)
        scope = request.POST.get('charge_scope', FareScopeChoices.PER_PERSON)
        try:
            travellers = max(1, int(request.POST.get('travellers', 1)))
        except (TypeError, ValueError):
            travellers = 1
        try:
            raw_fare = request.POST.get('fare_amount', '').strip()
            fare_amount = Decimal(raw_fare) if raw_fare else None
            if fare_amount is not None and fare_amount < 0:
                fare_amount = None
        except (InvalidOperation, TypeError):
            fare_amount = None

        if fare_amount is None:
            calc_result = {
                'has_fare': False,
                'travellers': travellers,
                'mode': mode,
                'notice': LIVE_UNAVAILABLE_MSG,
            }
        else:
            group_total = fare_amount * travellers if scope == FareScopeChoices.PER_PERSON else fare_amount
            per_person = (group_total / travellers).quantize(Decimal('0.01'))
            calc_result = {
                'has_fare': True,
                'mode': mode,
                'basis': basis,
                'scope': scope,
                'travellers': travellers,
                'group_total': group_total.quantize(Decimal('0.01')),
                'per_person': per_person,
            }

    user_trips = (
        SavedTrip.objects.filter(user=request.user).order_by('-updated_at')[:12]
        if request.user.is_authenticated
        else []
    )
    segment_summary = calculate_segment_transport_summary(trip) if trip else None
    trip_expenses = calculate_trip_expenses(trip) if trip else None

    return render(request, 'transport/expense_calculator.html', {
        'trip': trip,
        'user_trips': user_trips,
        'segment_summary': segment_summary,
        'trip_expenses': trip_expenses,
        'calc_result': calc_result,
        'mode_choices': TransportMode.choices,
        'basis_choices': DataBasisChoices.choices,
        'scope_choices': FareScopeChoices.choices,
    })


# ---------------- SECURE JSON API ENDPOINTS ----------------

@require_GET
def api_hubs_search(request):
    """Search verified Kerala transport hubs by keyword, district, or mode."""
    q = request.GET.get('q', '').strip()
    district_slug = request.GET.get('district', '').strip()
    hub_type = request.GET.get('hub_type', '').strip().upper()
    status_param = request.GET.get('status', 'verified').strip().lower()

    if status_param == 'all' and request.user.is_staff:
        qs = TransportHub.objects.select_related('district').all()
    else:
        qs = _verified_hubs_queryset()

    if district_slug:
        qs = qs.filter(district__slug=district_slug)
    if hub_type:
        qs = qs.filter(hub_type=hub_type)
    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(code__iexact=q) | Q(locality__icontains=q) | Q(district__name__icontains=q)
        )

    hubs = [serialize_hub(h) for h in qs[:80]]
    return JsonResponse({'status': 'success', 'count': len(hubs), 'hubs': hubs})


@require_GET
def api_nearest_hubs(request):
    """Return grouped nearest airports, rail stations, bus terminals, ferry & Water Metro hubs."""
    dest_id = request.GET.get('destination_id', '').strip()
    include_road = request.GET.get('road', '').strip().lower() in ('1', 'true', 'yes')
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

    grouped = find_nearest_hubs_grouped(lat, lng, include_road=include_road, limit_per_type=3)
    return JsonResponse({'status': 'success', 'center': {'lat': lat, 'lng': lng}, 'hubs_by_category': grouped})


@require_GET
def api_destination_connectivity(request, destination_id):
    """JSON connectivity bundle ('How to Reach') for any destination."""
    dest = get_object_or_404(Destination.objects.select_related('district', 'category'), id=destination_id)
    include_road = request.GET.get('road', '').strip().lower() in ('1', 'true', 'yes')
    return JsonResponse({'status': 'success', 'connectivity': get_destination_connectivity(dest, include_road=include_road)})


@require_GET
def api_bus_routes_search(request):
    """KSRTC & bus route search JSON endpoint."""
    origin = request.GET.get('origin', '').strip()
    dest = request.GET.get('destination', '').strip()
    res = search_transport_to_destination(
        origin_query=origin,
        dest_query=dest,
        preferred_mode=TransportMode.BUS,
        include_road=False,
    )
    return JsonResponse({
        'status': 'success',
        'count': len(res['transit_routes']),
        'routes': res['transit_routes'],
        'live_unavailable_message': LIVE_UNAVAILABLE_MSG,
    })


@require_GET
def api_rail_connectivity(request):
    """Nearest Kerala railway stations and official Indian Railways route connectivity JSON API."""
    dest_id = request.GET.get('destination_id', '').strip()
    q = request.GET.get('q', '').strip()
    include_road = request.GET.get('road', '').strip().lower() in ('1', 'true', 'yes')

    stations = []
    if dest_id.isdigit():
        dest = get_object_or_404(Destination, id=int(dest_id))
        grouped = find_nearest_hubs_grouped(float(dest.latitude), float(dest.longitude), include_road=include_road, limit_per_type=5)
        stations = grouped.get(TransportHub.HubType.RAILWAY, [])
    else:
        qs = _verified_hubs_queryset().filter(hub_type=TransportHub.HubType.RAILWAY)
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(code__iexact=q) | Q(district__name__icontains=q))
        stations = [serialize_hub(h) for h in qs[:30]]

    rail_routes = TransportRoute.objects.filter(
        mode=TransportMode.TRAIN,
        is_active=True,
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
    ).select_related('origin_hub__district', 'destination_hub__district', 'provider')[:15]

    return JsonResponse({
        'status': 'success',
        'stations': stations,
        'routes': [
            {
                'code': r.code,
                'name': r.name,
                'origin': r.origin_hub.name,
                'destination': r.destination_hub.name,
                'service_type': r.service_type,
                'booking_url': r.booking_url or 'https://www.irctc.co.in/',
                'notice': LIVE_UNAVAILABLE_MSG,
            }
            for r in rail_routes
        ],
    })


@require_GET
def api_airport_connectivity(request):
    """Airport connectivity & comparison across COK, TRV, CCJ, and CNN."""
    dest_id = request.GET.get('destination_id', '').strip()
    include_road = request.GET.get('road', '').strip().lower() in ('1', 'true', 'yes')
    ref_lat, ref_lng = None, None
    if dest_id.isdigit():
        dest = get_object_or_404(Destination, id=int(dest_id))
        ref_lat, ref_lng = float(dest.latitude), float(dest.longitude)
    elif request.GET.get('lat') and request.GET.get('lng'):
        try:
            ref_lat = float(request.GET.get('lat'))
            ref_lng = float(request.GET.get('lng'))
        except ValueError:
            return JsonResponse({'status': 'error', 'message': 'Invalid lat/lng parameters.'}, status=400)

    if ref_lat is not None and ref_lng is not None:
        grouped = find_nearest_hubs_grouped(ref_lat, ref_lng, include_road=include_road, limit_per_type=4)
        airports = grouped.get(TransportHub.HubType.AIRPORT, [])
    else:
        airports = [serialize_hub(a) for a in _verified_hubs_queryset().filter(hub_type=TransportHub.HubType.AIRPORT)]
    return JsonResponse({'status': 'success', 'airports': airports})


@require_GET
def api_multimodal_plan(request):
    """Multi-modal journey planner JSON endpoint."""
    origin = request.GET.get('origin', '').strip()
    dest_id = request.GET.get('destination_id', '').strip()
    if not origin or not dest_id.isdigit():
        return JsonResponse({'status': 'error', 'message': 'Both origin and numeric destination_id are required.'}, status=400)
    dest = get_object_or_404(Destination.objects.select_related('district'), id=int(dest_id))
    try:
        travellers = max(1, int(request.GET.get('travellers', 1)))
    except (TypeError, ValueError):
        travellers = 1
    include_road = request.GET.get('road', '1').strip().lower() in ('1', 'true', 'yes')
    return JsonResponse({'status': 'success', 'journey': plan_multimodal_journey(origin, dest, travellers=travellers, include_road=include_road)})


@require_GET
def api_fare_estimate(request):
    """Transparent fare computation honoring per-person vs per-vehicle basis without inventing prices."""
    raw_fare = request.GET.get('fare', '').strip()
    scope = request.GET.get('scope', FareScopeChoices.PER_PERSON).strip().upper()
    try:
        travellers = max(1, int(request.GET.get('travellers', 1)))
    except (TypeError, ValueError):
        travellers = 1

    if not raw_fare:
        return JsonResponse({
            'status': 'success',
            'fare_available': False,
            'message': LIVE_UNAVAILABLE_MSG,
            'travellers': travellers,
        })
    try:
        fare_val = Decimal(raw_fare)
        if fare_val < 0:
            return JsonResponse({'status': 'error', 'message': 'Fare cannot be negative.'}, status=400)
    except InvalidOperation:
        return JsonResponse({'status': 'error', 'message': 'Invalid numeric fare.'}, status=400)

    if scope not in dict(FareScopeChoices.choices):
        return JsonResponse({'status': 'error', 'message': 'Invalid fare scope.'}, status=400)

    if scope == FareScopeChoices.UNSPECIFIED:
        return JsonResponse({
            'status': 'success',
            'fare_available': True,
            'unit_fare': float(fare_val),
            'group_total': None,
            'per_person': None,
            'scope': scope,
            'warning': 'Fare basis (per person vs per vehicle) not confirmed; group total not assumed.',
        })

    group_total = fare_val * travellers if scope == FareScopeChoices.PER_PERSON else fare_val
    per_person = (group_total / travellers).quantize(Decimal('0.01'))
    return JsonResponse({
        'status': 'success',
        'fare_available': True,
        'unit_fare': float(fare_val),
        'group_total': float(group_total.quantize(Decimal('0.01'))),
        'per_person': float(per_person),
        'scope': scope,
        'travellers': travellers,
    })


@require_http_methods(['GET', 'POST', 'DELETE'])
def api_trip_segments(request, trip_id):
    """Authenticated owner-only API to inspect, add, delete, or set start hub for SavedTrip transport."""
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    trip = SavedTrip.objects.filter(id=trip_id, user=request.user).first()
    if not trip:
        return JsonResponse({'status': 'error', 'message': 'Trip not found or access denied.'}, status=404)

    if request.method == 'GET':
        return JsonResponse({'status': 'success', 'summary': calculate_segment_transport_summary(trip)})

    if request.method == 'DELETE':
        seg_id = request.GET.get('segment_id', '').strip()
        if not seg_id.isdigit():
            return JsonResponse({'status': 'error', 'message': 'Valid segment_id required.'}, status=400)
        deleted, _ = TripTransportSegment.objects.filter(id=int(seg_id), trip=trip).delete()
        if not deleted:
            return JsonResponse({'status': 'error', 'message': 'Segment not found.'}, status=404)
        calculate_trip_expenses(trip)
        return JsonResponse({'status': 'success', 'summary': calculate_segment_transport_summary(trip)})

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    # Optional update of starting transport hub
    start_hub_id = payload.get('starting_hub_id')
    if start_hub_id:
        hub = TransportHub.objects.filter(id=int(start_hub_id)).first()
        if not hub:
            return JsonResponse({'status': 'error', 'message': 'Starting hub not found.'}, status=404)
        trip.starting_transport_hub = hub
        trip.starting_location_name = hub.name
        trip.starting_latitude = hub.latitude
        trip.starting_longitude = hub.longitude
        trip.save(update_fields=[
            'starting_transport_hub', 'starting_location_name', 'starting_latitude', 'starting_longitude', 'updated_at'
        ])
        if payload.get('only_set_start_hub'):
            return JsonResponse({'status': 'success', 'starting_hub': serialize_hub(hub), 'summary': calculate_segment_transport_summary(trip)})

    mode = payload.get('mode', TransportMode.BUS)
    if mode not in dict(TransportMode.choices):
        return JsonResponse({'status': 'error', 'message': 'Invalid transport mode.'}, status=400)

    origin_label = str(payload.get('origin_label', '')).strip()[:200]
    destination_label = str(payload.get('destination_label', '')).strip()[:200]
    if not origin_label or not destination_label:
        return JsonResponse({'status': 'error', 'message': 'Origin and destination labels are required.'}, status=400)

    fare_raw = payload.get('fare_amount')
    try:
        fare_val = Decimal(str(fare_raw)) if fare_raw not in (None, '') else None
        if fare_val is not None and fare_val < 0:
            return JsonResponse({'status': 'error', 'message': 'Fare cannot be negative.'}, status=400)
    except InvalidOperation:
        return JsonResponse({'status': 'error', 'message': 'Invalid numeric fare.'}, status=400)

    fare_basis = payload.get('fare_basis', DataBasisChoices.USER_ENTERED if fare_val is not None else DataBasisChoices.UNAVAILABLE)
    if fare_basis not in dict(DataBasisChoices.choices):
        fare_basis = DataBasisChoices.USER_ENTERED
    charge_scope = payload.get('charge_scope', FareScopeChoices.PER_PERSON)
    if charge_scope not in dict(FareScopeChoices.choices):
        charge_scope = FareScopeChoices.PER_PERSON

    dist_raw = payload.get('distance_km')
    dur_raw = payload.get('duration_min')
    origin_hub = TransportHub.objects.filter(id=payload['origin_hub_id']).first() if str(payload.get('origin_hub_id', '')).isdigit() else None
    dest_hub = TransportHub.objects.filter(id=payload['destination_hub_id']).first() if str(payload.get('destination_hub_id', '')).isdigit() else None

    next_order = (trip.transport_segments.order_by('-segment_order').values_list('segment_order', flat=True).first() or 0) + 1
    seg = TripTransportSegment.objects.create(
        trip=trip,
        segment_order=next_order,
        mode=mode,
        origin_label=origin_label,
        destination_label=destination_label,
        origin_hub=origin_hub,
        destination_hub=dest_hub,
        provider_name=str(payload.get('provider_name', '')).strip()[:150],
        distance_km=Decimal(str(dist_raw)) if dist_raw not in (None, '') else None,
        duration_min=int(dur_raw) if dur_raw not in (None, '') else None,
        fare_amount=fare_val,
        fare_basis=fare_basis,
        charge_scope=charge_scope,
        booking_url=str(payload.get('booking_url', '')).strip()[:500],
        notes=str(payload.get('notes', '')).strip()[:255],
    )
    calculate_trip_expenses(trip)
    return JsonResponse({'status': 'success', 'segment_id': seg.id, 'summary': calculate_segment_transport_summary(trip)})


# ---------------- ADMIN TRANSPORT MANAGEMENT (STEP 5) ----------------

@staff_member_required
def admin_transport_manager_view(request):
    """Staff-only Kerala transport audit, hub verification, coordinate, fare, and schedule manager."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'update_hub':
            hub = get_object_or_404(TransportHub, id=request.POST.get('hub_id'))
            old_status = hub.verification_status
            try:
                lat_val = Decimal(str(request.POST.get('latitude')))
                lng_val = Decimal(str(request.POST.get('longitude')))
            except InvalidOperation:
                lat_val, lng_val = hub.latitude, hub.longitude
            hub.latitude = lat_val
            hub.longitude = lng_val
            hub.verification_status = request.POST.get('verification_status', hub.verification_status)
            hub.source_name = request.POST.get('source_name', hub.source_name).strip()
            hub.source_url = request.POST.get('source_url', hub.source_url).strip()
            hub.contact_info = request.POST.get('contact_info', hub.contact_info).strip()
            hub.last_verified_date = timezone.now().date()
            hub.verified_by = request.user
            hub.save()
            TransportVerificationHistory.objects.create(
                entity_type='HUB',
                entity_id=hub.id,
                entity_label=hub.name,
                changed_by=request.user,
                old_status=old_status,
                new_status=hub.verification_status,
                change_summary=request.POST.get('change_note', 'Updated hub coordinates/verification via Admin Transport Manager'),
                source_reference=hub.source_url or hub.source_name,
            )
            return redirect('transport:admin_manager')

        if action == 'create_hub':
            dist = get_object_or_404(District, id=request.POST.get('district_id'))
            hub, created = TransportHub.objects.get_or_create(
                name=request.POST.get('name', '').strip(),
                district=dist,
                hub_type=request.POST.get('hub_type', TransportHub.HubType.KSRTC_BUS),
                defaults={
                    'code': request.POST.get('code', '').strip().upper(),
                    'locality': request.POST.get('locality', '').strip(),
                    'address': request.POST.get('address', '').strip(),
                    'contact_info': request.POST.get('contact_info', '').strip(),
                    'official_website': request.POST.get('official_website', '').strip(),
                    'latitude': Decimal(str(request.POST.get('latitude'))),
                    'longitude': Decimal(str(request.POST.get('longitude'))),
                    'source_name': request.POST.get('source_name', 'Official Kerala Transport Authority').strip(),
                    'source_url': request.POST.get('official_website', '').strip(),
                    'verification_status': request.POST.get('verification_status', VerificationStatus.PENDING),
                    'last_verified_date': timezone.now().date(),
                    'verified_by': request.user,
                },
            )
            TransportVerificationHistory.objects.create(
                entity_type='HUB',
                entity_id=hub.id,
                entity_label=hub.name,
                changed_by=request.user,
                old_status='',
                new_status=hub.verification_status,
                change_summary='Created transport hub in Admin Transport Manager' if created else 'Matched existing hub',
                source_reference=hub.source_url or hub.source_name,
            )
            return redirect('transport:admin_manager')

        if action == 'update_route_fare':
            route = get_object_or_404(TransportRoute, id=request.POST.get('route_id'))
            fare = route.fares.first()
            old_status = route.verification_status
            raw_amt = request.POST.get('amount_inr', '').strip()
            amt = Decimal(raw_amt) if raw_amt else None
            basis = request.POST.get('fare_basis', DataBasisChoices.OFFICIAL_SCHEDULE if amt is not None else DataBasisChoices.UNAVAILABLE)
            scope = request.POST.get('charge_scope', FareScopeChoices.PER_PERSON)
            src = request.POST.get('source_name', route.source_name).strip()
            new_status = request.POST.get('verification_status', route.verification_status)
            route.verification_status = new_status
            route.source_name = src
            route.last_verified_date = timezone.now().date()
            route.verified_by = request.user
            route.save(update_fields=['verification_status', 'source_name', 'last_verified_date', 'verified_by', 'updated_at'])

            if fare:
                fare.amount_inr = amt
                fare.fare_basis = basis
                fare.charge_scope = scope
                fare.last_verified_date = timezone.now().date()
                fare.source_name = src
                fare.save()
            else:
                TransportFare.objects.create(
                    route=route,
                    fare_class='Verified Authority Tariff',
                    amount_inr=amt,
                    fare_basis=basis,
                    charge_scope=scope,
                    source_name=src,
                    verification_status=new_status,
                    last_verified_date=timezone.now().date(),
                )
            TransportVerificationHistory.objects.create(
                entity_type='ROUTE_FARE',
                entity_id=route.id,
                entity_label=route.name,
                changed_by=request.user,
                old_status=old_status,
                new_status=new_status,
                change_summary=f'Updated fare to Rs.{amt} ({basis}, {scope})',
                source_reference=src,
            )
            return redirect('transport:admin_manager')

    status_filter = request.GET.get('status', '').strip().upper()
    hubs = TransportHub.objects.select_related('district').all()
    if status_filter:
        hubs = hubs.filter(verification_status=status_filter)

    routes = TransportRoute.objects.select_related('provider', 'origin_hub', 'destination_hub').prefetch_related('fares', 'schedules').all()
    expired_hubs = TransportHub.objects.filter(verification_status=VerificationStatus.EXPIRED).count()
    missing_contact_hubs = TransportHub.objects.filter(contact_info='').count()
    missing_fare_routes = TransportRoute.objects.filter(Q(fares__isnull=True) | Q(fares__amount_inr__isnull=True)).distinct().count()

    return render(request, 'transport/admin_transport_manager.html', {
        'hubs': hubs,
        'routes': routes,
        'providers': TransportProvider.objects.select_related('data_source').all(),
        'sources': TransportDataSource.objects.all(),
        'audit_logs': TransportVerificationHistory.objects.select_related('changed_by')[:25],
        'districts': District.objects.all().order_by('name'),
        'hub_types': TransportHub.HubType.choices,
        'status_choices': VerificationStatus.choices,
        'basis_choices': DataBasisChoices.choices,
        'scope_choices': FareScopeChoices.choices,
        'selected_status': status_filter,
        'metrics': {
            'total_hubs': TransportHub.objects.count(),
            'verified_hubs': TransportHub.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count(),
            'expired_hubs': expired_hubs,
            'missing_contact_hubs': missing_contact_hubs,
            'missing_fare_routes': missing_fare_routes,
            'total_routes': TransportRoute.objects.count(),
        },
    })
