import datetime
import json
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from core.models import VerificationStatus
from destinations.models import (
    Category,
    Destination,
    District,
    FavoriteDestination,
    SavedTrip,
    SavedTripStop,
    TransportHub,
    TripDay,
    TripShare,
)
from transport.models import DataBasisChoices, FareScopeChoices, TransportMode
from destinations.services.itinerary import (
    KERALA_CITY_COORDS,
    calculate_trip_expenses,
    generate_smart_itinerary,
    recalculate_trip_from_stops,
)
from destinations.services.pdf_export import generate_trip_pdf_bytes
from destinations.services.routing import get_map_provider_config

INTEREST_FILTERS = [
    ('hill-stations', 'Hill Stations', {'category_slugs': ['hill-stations-and-nature'], 'keywords': ['hill', 'peak', 'viewpoint', 'mist']}),
    ('beaches', 'Beaches', {'category_slugs': ['beaches-and-coastal'], 'keywords': ['beach', 'coast']}),
    ('waterfalls', 'Waterfalls', {'category_slugs': ['waterfalls'], 'keywords': ['waterfall', 'falls']}),
    ('wildlife', 'Wildlife', {'category_slugs': ['wildlife-and-ecotourism'], 'keywords': ['wildlife', 'sanctuary', 'tiger', 'bird']}),
    ('temples', 'Temples', {'category_slugs': ['temples-and-religious'], 'keywords': ['temple', 'church', 'mosque', 'masjid']}),
    ('historical', 'Historical Places', {'category_slugs': ['historical-places-and-museums'], 'keywords': ['fort', 'palace', 'museum', 'historic']}),
    ('adventure', 'Adventure', {'category_slugs': [], 'keywords': ['trek', 'kayak', 'rafting', 'zipline', 'boating', 'safari', 'camp']}),
    ('nature', 'Nature', {'category_slugs': ['hill-stations-and-nature', 'wildlife-and-ecotourism', 'waterfalls'], 'keywords': ['nature', 'forest', 'valley']}),
    ('backwaters', 'Backwaters', {'category_slugs': ['dams-lakes-and-backwaters'], 'keywords': ['backwater', 'lake', 'houseboat', 'dam', 'estuary']}),
    ('cultural', 'Cultural Attractions', {'category_slugs': ['parks-culture-and-entertainment', 'historical-places-and-museums'], 'keywords': ['culture', 'museum', 'art', 'kathakali', 'theyyam', 'folklore']}),
]


def _parse_date(val):
    val = (val or '').strip()
    if not val:
        return None
    try:
        return datetime.date.fromisoformat(val)
    except ValueError:
        return None


def _build_trip_map_payload(trip):
    """Build clean non-sensitive GeoJSON/map JSON for a SavedTrip (for owner or shared token)."""
    days = trip.days.prefetch_related('stops__destination__district', 'stops__destination__category').order_by('day_number')
    day_list = []
    for d in days:
        stops_payload = []
        for s in d.stops.all().order_by('day_stop_order', 'stop_order'):
            dest = s.destination
            stops_payload.append({
                'stop_id': s.id,
                'destination_id': dest.id,
                'name': dest.name,
                'district': dest.district.name,
                'category': dest.category.name,
                'lat': float(dest.latitude) if dest.latitude is not None else None,
                'lng': float(dest.longitude) if dest.longitude is not None else None,
                'image_url': dest.display_image_url,
                'fallback_image_url': dest.fallback_image_url,
                'detail_url': dest.get_absolute_url(),
                'verification_status': dest.verification_status,
                'day_number': s.day_number,
                'day_stop_order': s.day_stop_order,
                'arrival': s.planned_arrival_time.strftime('%I:%M %p') if s.planned_arrival_time else 'Flexible',
                'departure': s.planned_departure_time.strftime('%I:%M %p') if s.planned_departure_time else 'Flexible',
                'visit_duration_min': s.visit_duration_min,
                'leg_distance_km': float(s.leg_distance_km),
                'leg_duration_min': s.leg_duration_min,
                'schedule_warning': s.schedule_warning,
            })
        day_list.append({
            'day_number': d.day_number,
            'planned_date': d.planned_date.strftime('%a, %d %b %Y') if d.planned_date else f'Day {d.day_number}',
            'start_location_name': d.start_location_name,
            'overnight_area': d.overnight_area,
            'distance_km': float(d.distance_km),
            'travel_duration_min': d.travel_duration_min,
            'geometry': d.route_geometry_json or {},
            'summary_notes': d.summary_notes,
            'stops': stops_payload,
        })
    from destinations.services.itinerary import INDIA_CITY_COORDS, resolve_starting_coordinates
    s_lat, s_lng = resolve_starting_coordinates(trip)
    stays_payload = [
        {
            'id': st.id,
            'name': st.accommodation.name,
            'category': st.accommodation.category.name,
            'lat': float(st.accommodation.latitude),
            'lng': float(st.accommodation.longitude),
            'detail_url': st.accommodation.get_absolute_url(),
            'nights_count': st.nights_count,
            'rooms_count': st.rooms_count,
        }
        for st in trip.accommodation_stays.select_related('accommodation__category').all()
    ]
    states_crossed = []
    seen_st = set()
    for d in days:
        for s in d.stops.all():
            st_obj = s.destination.state or (s.destination.district.state if s.destination.district_id else None)
            if st_obj and st_obj.name not in seen_st:
                seen_st.add(st_obj.name)
                states_crossed.append(st_obj.name)

    return {
        'trip_id': trip.id,
        'title': trip.title,
        'states_crossed': states_crossed,
        'is_multi_state': len(states_crossed) > 1,
        'starting_location': {
            'name': trip.starting_location_name or 'Kochi',
            'lat': s_lat,
            'lng': s_lng,
        },
        'days': day_list,
        'accommodations': stays_payload,
    }


@login_required(login_url='accounts:login')
def my_trips_dashboard_view(request):
    """Displays Tourist's Draft, Upcoming, and Completed trips alongside Saved Favourites."""
    trips = SavedTrip.objects.filter(user=request.user).select_related('destination_region').prefetch_related('stops__destination')
    upcoming_trips = [t for t in trips if t.trip_status == SavedTrip.TripStatus.UPCOMING]
    draft_trips = [t for t in trips if t.trip_status == SavedTrip.TripStatus.DRAFT]
    completed_trips = [t for t in trips if t.trip_status == SavedTrip.TripStatus.COMPLETED]
    favorites = FavoriteDestination.objects.filter(user=request.user).select_related('destination__district', 'destination__category')[:12]

    return render(request, 'destinations/trips_dashboard.html', {
        'upcoming_trips': upcoming_trips,
        'draft_trips': draft_trips,
        'completed_trips': completed_trips,
        'all_trips_count': trips.count(),
        'favorites': favorites,
    })


@login_required(login_url='accounts:login')
def trip_planner_form_view(request, trip_id=None):
    """
    Create or edit a SavedTrip, pick multiple VERIFIED destinations via rich filters,
    and automatically generate an optimized day-wise Kerala itinerary.
    """
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user) if trip_id else None
    districts = District.objects.all().order_by('name')
    categories = Category.objects.all().order_by('name')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip() or 'My Kerala Trip'
        starting_location = request.POST.get('starting_location_name', '').strip() or 'Kochi (Ernakulam)'
        start_date = _parse_date(request.POST.get('start_date'))
        end_date = _parse_date(request.POST.get('end_date'))
        region_id = request.POST.get('destination_region') or None
        travellers_raw = request.POST.get('number_of_travellers', '1')
        budget_raw = request.POST.get('total_budget', '').strip()
        accomm_raw = request.POST.get('estimated_accommodation_cost', '0').strip() or '0'
        travel_mode = request.POST.get('travel_mode', SavedTrip.TravelMode.DRIVING)
        trip_status = request.POST.get('trip_status', SavedTrip.TripStatus.UPCOMING)
        prefs_selected = request.POST.getlist('travel_preferences')
        notes = request.POST.get('notes', '').strip()
        include_unverified = request.POST.get('include_unverified') == 'on'
        optimize_route = request.POST.get('optimize_route', 'on') == 'on'
        dest_ids_raw = request.POST.getlist('destination_ids')

        errors = []
        if start_date and end_date and end_date < start_date:
            errors.append('End date cannot be earlier than start date.')

        try:
            travellers = int(travellers_raw)
            if travellers < 1:
                errors.append('Number of travellers must be a positive integer (at least 1).')
        except ValueError:
            errors.append('Number of travellers must be a valid integer.')
            travellers = 1

        total_budget = None
        if budget_raw:
            try:
                total_budget = Decimal(budget_raw)
                if total_budget < 0:
                    errors.append('Total trip budget cannot be negative.')
            except InvalidOperation:
                errors.append('Total trip budget must be a valid numeric amount.')

        try:
            accomm_cost = Decimal(accomm_raw)
            if accomm_cost < 0:
                accomm_cost = Decimal('0.00')
        except InvalidOperation:
            accomm_cost = Decimal('0.00')

        valid_dest_ids = []
        seen = set()
        for raw_id in dest_ids_raw:
            try:
                did = int(raw_id)
                if did not in seen:
                    seen.add(did)
                    valid_dest_ids.append(did)
            except ValueError:
                continue

        if not valid_dest_ids:
            errors.append('Please select at least one destination for your itinerary.')

        if errors:
            for err in errors:
                messages.error(request, err)
        else:
            dest_qs = Destination.objects.filter(id__in=valid_dest_ids).select_related(
                'district', 'category', 'operating_schedule', 'permit_detail', 'fee_detail'
            )
            dest_map = {d.id: d for d in dest_qs}
            ordered_dests = [dest_map[did] for did in valid_dest_ids if did in dest_map]

            if not include_unverified:
                blocked = [d.name for d in ordered_dests if d.verification_status not in (VerificationStatus.VERIFIED, VerificationStatus.LIVE)]
                if blocked:
                    messages.warning(
                        request,
                        f'Excluded unverified destination(s): {", ".join(blocked)}. '
                        'Only VERIFIED destinations are included unless you explicitly allow unverified entries.'
                    )
                    ordered_dests = [d for d in ordered_dests if d.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE)]

            if not ordered_dests:
                messages.error(request, 'No verified destinations remained in your selection.')
            else:
                if trip is None:
                    trip = SavedTrip(user=request.user)
                trip.title = title
                start_hub_raw = request.POST.get('starting_transport_hub', '').strip()
                start_hub = TransportHub.objects.filter(id=int(start_hub_raw)).first() if start_hub_raw.isdigit() else None
                trip.starting_transport_hub = start_hub
                if start_hub:
                    trip.starting_location_name = f'{start_hub.name} ({start_hub.district.name})'
                    trip.starting_latitude = start_hub.latitude
                    trip.starting_longitude = start_hub.longitude
                else:
                    trip.starting_location_name = starting_location
                    from destinations.services.itinerary import INDIA_CITY_COORDS
                    city_coords = INDIA_CITY_COORDS.get(starting_location.lower())
                    if city_coords:
                        trip.starting_latitude = Decimal(f'{city_coords[0]:.6f}')
                        trip.starting_longitude = Decimal(f'{city_coords[1]:.6f}')
                trip.destination_region_id = int(region_id) if region_id else None
                trip.start_date = start_date
                trip.end_date = end_date
                trip.number_of_travellers = travellers
                trip.total_budget = total_budget
                trip.estimated_accommodation_cost = accomm_cost
                trip.travel_mode = travel_mode if travel_mode in dict(SavedTrip.TravelMode.choices) else SavedTrip.TravelMode.DRIVING
                trip.trip_status = trip_status if trip_status in dict(SavedTrip.TripStatus.choices) else SavedTrip.TripStatus.UPCOMING
                trip.travel_preferences = ', '.join(prefs_selected)
                trip.notes = notes
                trip.include_unverified = include_unverified
                trip.save()

                result = generate_smart_itinerary(trip, ordered_dests, optimize=optimize_route)
                for msg in result.get('advice', []):
                    messages.warning(request, msg)
                messages.success(
                    request,
                    f"Saved '{trip.title}' with {result['scheduled_count']} destination(s) across {trip.duration_days} day(s)."
                )
                return redirect('destinations:trip_detail', trip_id=trip.id)

    selected_ids = list(trip.stops.values_list('destination_id', flat=True)) if trip else []
    dest_candidates = Destination.objects.select_related('district', 'category', 'operating_schedule').all().order_by('district__name', 'name')
    candidates_json = [
        {
            'id': d.id,
            'name': d.name,
            'district': d.district.name,
            'district_slug': d.district.slug,
            'category': d.category.name,
            'category_slug': d.category.slug,
            'locality': d.village_locality or d.district.name,
            'short_description': d.short_description,
            'image_url': d.display_image_url,
            'fallback_image_url': d.fallback_image_url,
            'verification_status': d.verification_status,
            'is_confirmed': d.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE),
            'activities': d.available_activities or '',
            'weekly_closing_day': d.weekly_closing_day or '',
            'entry_fee': d.entry_fee or 'Check official counter',
        }
        for d in dest_candidates
    ]

    starting_cities = [
        'Kochi (Ernakulam)', 'Thiruvananthapuram', 'Kozhikode', 'Thrissur',
        'Idukki / Munnar', 'Wayanad / Kalpetta', 'Alappuzha', 'Kottayam',
        'Kollam', 'Kannur', 'Palakkad', 'Kasaragod', 'Pathanamthitta', 'Malappuram',
    ]
    preference_choices = ['Nature', 'Photography', 'Heritage', 'Beaches', 'Wildlife', 'Adventure', 'Pilgrimage', 'Relaxation']

    return render(request, 'destinations/trip_planner_form.html', {
        'trip': trip,
        'districts': districts,
        'categories': categories,
        'interest_filters': [
            {
                'slug': slug,
                'label': label,
                'category_slugs': cfg['category_slugs'],
                'keywords': cfg['keywords'],
            }
            for slug, label, cfg in INTEREST_FILTERS
        ],
        'candidates_json': json.dumps(candidates_json),
        'selected_ids_json': json.dumps(selected_ids),
        'starting_cities': starting_cities,
        'transport_hubs': TransportHub.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district').order_by('hub_type', 'name'),
        'preference_choices': preference_choices,
        'selected_prefs': trip.preferences_list if trip else [],
    })


@login_required(login_url='accounts:login')
def trip_detail_view(request, trip_id):
    """
    Full Trip Details, Day-Wise Itinerary Editor, Route Comparison, Dedicated Trip Map,
    Permit & Entry Fee Checklist, Expense Breakdown, Export & Sharing Controls.
    """
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    expenses = calculate_trip_expenses(trip)
    days = trip.days.prefetch_related(
        'stops__destination__district',
        'stops__destination__category',
        'stops__destination__operating_schedule',
    ).order_by('day_number')
    all_destinations = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district', 'state').order_by('state__name', 'district__name', 'name')
    existing_dest_ids = set(trip.stops.values_list('destination_id', flat=True))
    available_to_add = [d for d in all_destinations if d.id not in existing_dest_ids]

    share_obj = getattr(trip, 'share_link', None)
    share_url = (
        request.build_absolute_uri(
            f"/destinations/trips/share/{share_obj.token}/"
        )
        if share_obj and share_obj.is_valid_now()
        else ''
    )

    provider_cfg = get_map_provider_config()
    trip_map_data = _build_trip_map_payload(trip)

    distance_saved_km = max(Decimal('0.00'), (trip.original_distance_km or Decimal('0.00')) - (trip.total_distance_km or Decimal('0.00')))

    # Phase 6: Weather forecast & travel safety advisory report (never auto-modifies trip)
    from safety.services.safety_engine import evaluate_trip_weather_and_safety
    trip_safety_report = evaluate_trip_weather_and_safety(trip)

    return render(request, 'destinations/trip_detail.html', {
        'trip': trip,
        'days': days,
        'expenses': expenses,
        'available_to_add': available_to_add,
        'share_obj': share_obj,
        'share_url': share_url,
        'share_is_valid': bool(share_obj and share_obj.is_valid_now()),
        'trip_map_json': json.dumps(trip_map_data),
        'distance_saved_km': distance_saved_km,
        'transport_hubs': TransportHub.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district').order_by('hub_type', 'name'),
        'transport_modes': TransportMode.choices,
        'fare_bases': DataBasisChoices.choices,
        'fare_scopes': FareScopeChoices.choices,
        'verified_stays': _get_verified_stays_for_trip_select(),
        'stay_cost_scopes': _get_stay_cost_scopes(),
        'trip_safety_report': trip_safety_report,
        'map_provider_config': provider_cfg,
        'google_maps_browser_key': settings.GOOGLE_MAPS_BROWSER_KEY if provider_cfg['active_provider'] == 'google' else '',
    })


def _get_verified_stays_for_trip_select():
    from accommodations.models import Accommodation, AccommodationVerificationStatus
    return Accommodation.objects.filter(
        verification_status=AccommodationVerificationStatus.VERIFIED
    ).select_related('district', 'category').order_by('district__name', 'name')


def _get_stay_cost_scopes():
    from accommodations.models import TripAccommodation
    return TripAccommodation.CostScope.choices


@login_required(login_url='accounts:login')
@require_POST
def trip_delete_view(request, trip_id):
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    title = trip.title
    trip.delete()
    messages.success(request, f"Deleted trip '{title}'.")
    return redirect('destinations:trips_dashboard')


@login_required(login_url='accounts:login')
@require_POST
def trip_clone_view(request, trip_id):
    orig = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    with transaction.atomic():
        clone = SavedTrip.objects.create(
            user=request.user,
            title=f'{orig.title} (Copy)',
            notes=orig.notes,
            starting_location_name=orig.starting_location_name,
            starting_latitude=orig.starting_latitude,
            starting_longitude=orig.starting_longitude,
            destination_region=orig.destination_region,
            start_date=orig.start_date,
            end_date=orig.end_date,
            number_of_travellers=orig.number_of_travellers,
            total_budget=orig.total_budget,
            travel_preferences=orig.travel_preferences,
            travel_mode=orig.travel_mode,
            trip_status=SavedTrip.TripStatus.DRAFT,
            include_unverified=orig.include_unverified,
            estimated_accommodation_cost=orig.estimated_accommodation_cost,
        )
        day_map = {}
        for d in orig.days.all():
            day_map[d.day_number] = TripDay.objects.create(
                trip=clone,
                day_number=d.day_number,
                planned_date=d.planned_date,
                start_location_name=d.start_location_name,
                overnight_area=d.overnight_area,
                distance_km=d.distance_km,
                travel_duration_min=d.travel_duration_min,
                route_geometry_json=d.route_geometry_json,
                summary_notes=d.summary_notes,
            )
        for s in orig.stops.all():
            SavedTripStop.objects.create(
                trip=clone,
                trip_day=day_map.get(s.day_number),
                destination=s.destination,
                day_number=s.day_number,
                day_stop_order=s.day_stop_order,
                stop_order=s.stop_order,
                planned_arrival_time=s.planned_arrival_time,
                planned_departure_time=s.planned_departure_time,
                visit_duration_min=s.visit_duration_min,
                leg_distance_km=s.leg_distance_km,
                leg_duration_min=s.leg_duration_min,
                schedule_warning=s.schedule_warning,
                custom_notes=s.custom_notes,
            )
        recalculate_trip_from_stops(clone, optimize_each_day=False)
    messages.success(request, f"Created copy '{clone.title}'.")
    return redirect('destinations:trip_detail', trip_id=clone.id)


@login_required(login_url='accounts:login')
@require_POST
def trip_mutate_view(request, trip_id):
    """Handles manual itinerary adjustments: move day, reorder, add/remove stop, change origin, optimize."""
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    action = request.POST.get('action', '').strip()

    if action == 'optimize_all':
        dests = [s.destination for s in trip.stops.select_related('destination__district', 'destination__operating_schedule').order_by('day_number', 'day_stop_order')]
        res = generate_smart_itinerary(trip, dests, optimize=True)
        for msg in res.get('advice', []):
            messages.warning(request, msg)
        messages.success(request, 'Re-optimized trip sequence and daily driving routes.')

    elif action == 'optimize_per_day':
        recalculate_trip_from_stops(trip, optimize_each_day=True)
        messages.success(request, 'Optimized stop order within each planned day.')

    elif action == 'move_day':
        stop_id = request.POST.get('stop_id')
        try:
            target_day = max(1, int(request.POST.get('target_day', 1)))
        except ValueError:
            target_day = 1
        stop = get_object_or_404(SavedTripStop, id=stop_id, trip=trip)
        stop.day_number = target_day
        stop.day_stop_order = 999
        stop.save(update_fields=['day_number', 'day_stop_order'])
        recalculate_trip_from_stops(trip, optimize_each_day=False)
        messages.success(request, f"Moved '{stop.destination.name}' to Day {target_day} and recalculated routes.")

    elif action in ('move_up', 'move_down'):
        stop = get_object_or_404(SavedTripStop, id=request.POST.get('stop_id'), trip=trip)
        day_stops = list(trip.stops.filter(day_number=stop.day_number).order_by('day_stop_order', 'stop_order'))
        idx = next((i for i, item in enumerate(day_stops) if item.id == stop.id), None)
        if idx is not None:
            swap_idx = idx - 1 if action == 'move_up' else idx + 1
            if 0 <= swap_idx < len(day_stops):
                day_stops[idx], day_stops[swap_idx] = day_stops[swap_idx], day_stops[idx]
                for pos, st in enumerate(day_stops, start=1):
                    st.day_stop_order = pos
                    st.save(update_fields=['day_stop_order'])
                recalculate_trip_from_stops(trip, optimize_each_day=False)
                messages.success(request, f"Reordered stops on Day {stop.day_number}.")

    elif action == 'remove_stop':
        stop = get_object_or_404(SavedTripStop, id=request.POST.get('stop_id'), trip=trip)
        name = stop.destination.name
        stop.delete()
        recalculate_trip_from_stops(trip, optimize_each_day=False)
        messages.info(request, f"Removed '{name}' and updated itinerary.")

    elif action == 'add_stop':
        try:
            dest_id = int(request.POST.get('destination_id', 0))
            target_day = max(1, int(request.POST.get('target_day', 1)))
        except ValueError:
            dest_id, target_day = 0, 1
        dest = Destination.objects.filter(id=dest_id).first()
        if not dest:
            messages.error(request, 'Invalid destination ID.')
        elif SavedTripStop.objects.filter(trip=trip, destination=dest).exists():
            messages.warning(request, f"'{dest.name}' is already in this trip.")
        elif not trip.include_unverified and dest.verification_status not in (VerificationStatus.VERIFIED, VerificationStatus.LIVE):
            messages.error(request, f"'{dest.name}' is currently {dest.verification_status}. Enable unverified destinations in Edit Trip if needed.")
        else:
            next_order = (trip.stops.count()) + 1
            SavedTripStop.objects.create(
                trip=trip,
                destination=dest,
                day_number=target_day,
                day_stop_order=999,
                stop_order=next_order,
            )
            recalculate_trip_from_stops(trip, optimize_each_day=False)
            messages.success(request, f"Added '{dest.name}' to Day {target_day}.")

    elif action == 'accept_alternative':
        stop = get_object_or_404(SavedTripStop, id=request.POST.get('stop_id'), trip=trip)
        try:
            alt_dest_id = int(request.POST.get('destination_id', 0))
        except ValueError:
            alt_dest_id = 0
        alt_dest = Destination.objects.filter(
            id=alt_dest_id,
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        ).first()
        if not alt_dest:
            messages.error(request, 'Alternative destination not found or not verified.')
        elif SavedTripStop.objects.filter(trip=trip, destination=alt_dest).exclude(id=stop.id).exists():
            messages.warning(request, f"'{alt_dest.name}' is already in this trip itinerary.")
        else:
            old_name = stop.destination.name
            stop.destination = alt_dest
            stop.save(update_fields=['destination'])
            recalculate_trip_from_stops(trip, optimize_each_day=False)
            messages.success(
                request,
                f"Replaced '{old_name}' with alternative '{alt_dest.name}' on Day {stop.day_number} after your confirmation.",
            )

    elif action == 'update_logistics':
        start_hub_raw = request.POST.get('starting_transport_hub', '').strip()
        start_hub = TransportHub.objects.filter(id=int(start_hub_raw)).first() if start_hub_raw.isdigit() else None
        start_name = request.POST.get('starting_location_name', '').strip() or trip.starting_location_name
        accomm_raw = request.POST.get('estimated_accommodation_cost', '0').strip() or '0'
        trip.starting_transport_hub = start_hub
        if start_hub:
            trip.starting_location_name = f'{start_hub.name} ({start_hub.district.name})'
            trip.starting_latitude = start_hub.latitude
            trip.starting_longitude = start_hub.longitude
        else:
            trip.starting_location_name = start_name
            city_coords = KERALA_CITY_COORDS.get(start_name.lower())
            if city_coords:
                trip.starting_latitude = Decimal(f'{city_coords[0]:.6f}')
                trip.starting_longitude = Decimal(f'{city_coords[1]:.6f}')
        try:
            accomm = Decimal(accomm_raw)
            if accomm >= 0:
                trip.estimated_accommodation_cost = accomm
        except InvalidOperation:
            pass
        trip.save(update_fields=[
            'starting_transport_hub', 'starting_location_name',
            'starting_latitude', 'starting_longitude',
            'estimated_accommodation_cost', 'updated_at',
        ])
        recalculate_trip_from_stops(trip, optimize_each_day=False)
        messages.success(request, 'Updated starting location / accommodation estimate and recalculated trip.')

    SavedTrip.objects.filter(pk=trip.pk).update(sync_version=F('sync_version') + 1)
    return redirect('destinations:trip_detail', trip_id=trip.id)


@login_required(login_url='accounts:login')
@require_GET
def trip_print_view(request, trip_id):
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    expenses = calculate_trip_expenses(trip)
    days = trip.days.prefetch_related('stops__destination__district').order_by('day_number')
    return render(request, 'destinations/trip_print.html', {
        'trip': trip,
        'days': days,
        'expenses': expenses,
        'is_shared_view': False,
    })


@login_required(login_url='accounts:login')
@require_GET
def trip_pdf_view(request, trip_id):
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    expenses = calculate_trip_expenses(trip)
    pdf_bytes = generate_trip_pdf_bytes(trip, expenses)
    safe_slug = ''.join(c if c.isalnum() or c in ('-', '_') else '_' for c in trip.title.lower())[:50]
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{safe_slug or "kerala_trip"}_itinerary.pdf"'
    return response


@login_required(login_url='accounts:login')
@require_POST
def trip_share_manage_view(request, trip_id):
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    action = request.POST.get('action', 'create').strip()
    if action == 'revoke':
        TripShare.objects.filter(trip=trip).update(is_active=False, revoked_at=timezone.now())
        trip.is_public = False
        trip.save(update_fields=['is_public', 'updated_at'])
        messages.info(request, 'Public share link has been revoked.')
    else:
        days_valid = request.POST.get('expiry_days', '').strip()
        expires_at = None
        if days_valid:
            try:
                d_int = max(1, int(days_valid))
                expires_at = timezone.now() + datetime.timedelta(days=d_int)
            except ValueError:
                expires_at = None
        from destinations.models import generate_share_token
        share_obj, _ = TripShare.objects.update_or_create(
            trip=trip,
            defaults={
                'token': generate_share_token(),
                'is_active': True,
                'revoked_at': None,
                'expires_at': expires_at,
            },
        )
        trip.is_public = True
        trip.save(update_fields=['is_public', 'updated_at'])
        messages.success(request, 'Created secure read-only share link.')
    return redirect('destinations:trip_detail', trip_id=trip.id)


@require_GET
def shared_trip_public_view(request, token):
    """
    Public read-only view for an active, unexpired TripShare token.
    Never exposes user email, phone number, or edit actions.
    """
    share_obj = get_object_or_404(TripShare.objects.select_related('trip'), token=token)
    if not share_obj.is_valid_now():
        return render(request, 'destinations/trip_share_expired.html', status=404)

    trip = share_obj.trip
    expenses = calculate_trip_expenses(trip)
    days = trip.days.prefetch_related('stops__destination__district').order_by('day_number')
    return render(request, 'destinations/trip_print.html', {
        'trip': trip,
        'days': days,
        'expenses': expenses,
        'is_shared_view': True,
        'share_obj': share_obj,
        'trip_map_json': json.dumps(_build_trip_map_payload(trip)),
    })


@login_required(login_url='accounts:login')
@require_GET
def api_trip_detail_json(request, trip_id):
    """JSON payload of an authenticated tourist's SavedTrip for direct overlay on Kerala Interactive Map."""
    trip = get_object_or_404(SavedTrip, id=trip_id, user=request.user)
    return JsonResponse({'status': 'success', 'trip': _build_trip_map_payload(trip)})
