import datetime
from decimal import Decimal
from django.db import transaction
from core.models import VerificationStatus
from destinations.models import (
    Destination,
    DestinationEntryFee,
    DestinationOperatingSchedule,
    DestinationPermit,
    SavedTrip,
    SavedTripStop,
    TripDay,
)
from destinations.services.routing import (
    calculate_haversine_km,
    compute_route,
    local_nearest_two_opt,
)

KERALA_CITY_COORDS = {
    'kochi (ernakulam)': (9.9312, 76.2673),
    'kochi': (9.9312, 76.2673),
    'ernakulam': (9.9816, 76.2999),
    'thiruvananthapuram': (8.5241, 76.9366),
    'trivandrum': (8.5241, 76.9366),
    'kollam': (8.8932, 76.6141),
    'pathanamthitta': (9.2648, 76.7870),
    'alappuzha': (9.4981, 76.3388),
    'kottayam': (9.5916, 76.5222),
    'idukki / munnar': (10.0889, 77.0595),
    'munnar': (10.0889, 77.0595),
    'thrissur': (10.5276, 76.2144),
    'palakkad': (10.7867, 76.6548),
    'malappuram': (11.0510, 76.0711),
    'kozhikode': (11.2588, 75.7804),
    'wayanad / kalpetta': (11.6103, 76.0825),
    'kalpetta': (11.6103, 76.0825),
    'kannur': (11.8745, 75.3704),
    'kasaragod': (12.4996, 74.9869),
}

INDIA_CITY_COORDS = {
    **KERALA_CITY_COORDS,
    'coimbatore': (11.0168, 76.9558),
    'ooty': (11.4102, 76.6950),
    'mysuru': (12.2958, 76.6394),
    'bengaluru': (12.9716, 77.5946),
    'bangalore': (12.9716, 77.5946),
    'chennai': (13.0827, 80.2707),
    'hyderabad': (17.3850, 78.4867),
    'mumbai': (19.0760, 72.8777),
    'pune': (18.5204, 73.8567),
    'panaji': (15.4909, 73.8278),
    'goa': (15.4909, 73.8278),
    'new delhi': (28.6139, 77.2090),
    'delhi': (28.6139, 77.2090),
    'jaipur': (26.9124, 75.7873),
    'agra': (27.1767, 78.0081),
    'varanasi': (25.3176, 82.9739),
    'kolkata': (22.5726, 88.3639),
    'darjeeling': (27.0410, 88.2663),
    'bhubaneswar': (20.2961, 85.8245),
    'guwahati': (26.1445, 91.7362),
    'gangtok': (27.3314, 88.6138),
    'shimla': (31.1048, 77.1734),
    'srinagar': (34.0837, 74.7973),
    'leh': (34.1526, 77.5771),
    'amritsar': (31.6340, 74.8723),
    'chandigarh': (30.7333, 76.7794),
    'puducherry': (11.9416, 79.8083),
    'port blair': (11.6234, 92.7265),
}

DAY_START_TIME = datetime.time(8, 30)
DAY_END_MINUTES = 18 * 60 + 30  # 6:30 PM daylight cutoff
MAX_DAY_DRIVE_KM = 420.0
DRIVING_RATE_INR_PER_KM = Decimal('14.00')  # Transparent estimated cab/fuel reference


def resolve_starting_coordinates(trip):
    """Return validated (lat, lng) starting coordinates for a SavedTrip across India."""
    if trip.starting_latitude is not None and trip.starting_longitude is not None:
        return float(trip.starting_latitude), float(trip.starting_longitude)
    if getattr(trip, 'starting_transport_hub_id', None) and trip.starting_transport_hub:
        return float(trip.starting_transport_hub.latitude), float(trip.starting_transport_hub.longitude)
    key = (trip.starting_location_name or '').strip().lower()
    if key in INDIA_CITY_COORDS:
        return INDIA_CITY_COORDS[key]
    for label, coords in INDIA_CITY_COORDS.items():
        if label in key:
            return coords
    if key:
        from destinations.models import City, StateOrUT
        city_match = City.objects.filter(name__iexact=key).first()
        if city_match:
            return float(city_match.latitude), float(city_match.longitude)
        state_match = StateOrUT.objects.filter(name__iexact=key).first()
        if state_match and state_match.latitude is not None:
            return float(state_match.latitude), float(state_match.longitude)
    if trip.destination_region_id and trip.destination_region:
        return float(trip.destination_region.latitude), float(trip.destination_region.longitude)
    return 9.9312, 76.2673


def _minutes_since_midnight(t):
    return t.hour * 60 + t.minute


def _time_from_minutes(total_min):
    clamped = max(0, min(23 * 60 + 55, int(round(total_min))))
    return datetime.time(clamped // 60, clamped % 60)


def evaluate_schedule_warnings(destination, visit_date=None, arrival_time=None, visit_duration_min=90):
    """
    Evaluate verification status, weekly closing day, opening/last-entry times, and temporary closures.
    Never invents missing opening schedules: unverified schedules state so explicitly.
    """
    warnings = []
    if destination.verification_status not in (VerificationStatus.VERIFIED, VerificationStatus.LIVE):
        warnings.append(
            f"Verification notice: Status is {destination.verification_status}. Verify details before travel."
        )

    sched = getattr(destination, 'operating_schedule', None)
    if sched is None or not sched.is_verified:
        warnings.append('Operating schedule not verified. Please confirm local timings before arrival.')
        return warnings

    if sched.is_temporarily_closed:
        warnings.append(
            sched.closure_notice
            or 'Temporary closure warning: Check official Kerala tourism notices before visiting.'
        )

    if sched.seasonal_notes:
        warnings.append(f'Seasonal advisory: {sched.seasonal_notes}')

    if visit_date is not None:
        closed_days = sched.closed_weekday_indices()
        if visit_date.weekday() in closed_days:
            day_name = visit_date.strftime('%A')
            warnings.append(
                f'Warning: {destination.name} may be closed on your selected visit date ({day_name}). '
                'Please verify the latest official schedule.'
            )

    if arrival_time is not None:
        arr_min = _minutes_since_midnight(arrival_time)
        if sched.opening_time and arr_min < _minutes_since_midnight(sched.opening_time):
            warnings.append(
                f'Arriving before opening time ({sched.opening_time.strftime("%I:%M %p")}).'
            )
        if sched.last_entry_time and arr_min > _minutes_since_midnight(sched.last_entry_time):
            warnings.append(
                f'Warning: Planned arrival ({arrival_time.strftime("%I:%M %p")}) is after last entry time '
                f'({sched.last_entry_time.strftime("%I:%M %p")}).'
            )
        elif sched.closing_time:
            dep_min = arr_min + int(visit_duration_min or sched.recommended_duration_min or 90)
            if dep_min > _minutes_since_midnight(sched.closing_time):
                warnings.append(
                    f'Planned visit extends past closing time ({sched.closing_time.strftime("%I:%M %p")}).'
                )

    return warnings


def summarize_permits_and_fees(trip):
    """
    Build structured permit checklist and entry/permit/activity fee breakdown cleanly separating
    CONFIRMED vs ESTIMATED vs UNKNOWN costs.
    """
    travellers = max(1, int(trip.number_of_travellers or 1))
    stops = (
        trip.stops.select_related(
            'destination',
            'destination__district',
            'destination__permit_detail',
            'destination__fee_detail',
        )
        .order_by('day_number', 'day_stop_order', 'stop_order')
    )

    checklist = []
    confirmed_entry_total = Decimal('0.00')
    estimated_entry_total = Decimal('0.00')
    permit_charges_known = Decimal('0.00')
    activity_charges_known = Decimal('0.00')
    unknown_fee_count = 0
    permits_required_count = 0
    advance_booking_count = 0

    for stop in stops:
        dest = stop.destination
        permit = getattr(dest, 'permit_detail', None)
        fee = getattr(dest, 'fee_detail', None)

        p_req = permit.permit_required if permit else DestinationPermit.RequirementStatus.UNKNOWN
        if p_req == DestinationPermit.RequirementStatus.YES:
            permits_required_count += 1
        if permit and permit.requires_advance_booking:
            advance_booking_count += 1

        p_fee_total = Decimal('0.00')
        if permit and permit.permit_fee is not None:
            p_fee_total = permit.permit_fee * travellers
            permit_charges_known += p_fee_total

        f_status = fee.fee_status if fee else DestinationEntryFee.FeeStatus.UNKNOWN
        adult_unit = fee.adult_fee if (fee and fee.adult_fee is not None) else None
        stop_entry_total = Decimal('0.00')
        if adult_unit is not None:
            stop_entry_total = adult_unit * travellers
            if f_status == DestinationEntryFee.FeeStatus.CONFIRMED:
                confirmed_entry_total += stop_entry_total
            elif f_status == DestinationEntryFee.FeeStatus.ESTIMATED:
                estimated_entry_total += stop_entry_total
        else:
            unknown_fee_count += 1

        if fee and fee.activity_fee_estimate is not None:
            activity_charges_known += fee.activity_fee_estimate * travellers

        checklist.append({
            'day_number': stop.day_number,
            'destination_id': dest.id,
            'destination_name': dest.name,
            'district': dest.district.name,
            'permit_required': p_req,
            'permit_required_display': (
                permit.get_permit_required_display() if permit else 'Permit Requirement Unknown'
            ),
            'permit_name': permit.permit_name if permit else '',
            'issuing_authority': permit.issuing_authority if permit else '',
            'booking_website': (permit.booking_website if permit else '') or dest.official_website or dest.source_url,
            'booking_instructions': permit.booking_instructions if permit else '',
            'required_documents': permit.required_documents if permit else '',
            'requires_advance_booking': bool(permit and permit.requires_advance_booking),
            'entry_fee_text': dest.entry_fee or 'Fee not available',
            'adult_fee_unit': adult_unit,
            'stop_entry_total': stop_entry_total if adult_unit is not None else None,
            'fee_status': f_status,
            'activity_charges_note': fee.activity_charges_note if fee else '',
            'last_verified_date': (
                (permit.last_verified_date if permit and permit.last_verified_date else None)
                or (fee.last_verified_date if fee and fee.last_verified_date else None)
                or dest.last_verified_date
            ),
        })

    return {
        'travellers': travellers,
        'checklist': checklist,
        'confirmed_entry_total': confirmed_entry_total.quantize(Decimal('0.01')),
        'estimated_entry_total': estimated_entry_total.quantize(Decimal('0.01')),
        'permit_charges_known': permit_charges_known.quantize(Decimal('0.01')),
        'activity_charges_known': activity_charges_known.quantize(Decimal('0.01')),
        'unknown_fee_count': unknown_fee_count,
        'permits_required_count': permits_required_count,
        'advance_booking_count': advance_booking_count,
    }


def calculate_trip_expenses(trip):
    """
    Compute transparent multi-category trip expense breakdown using database fees + distance estimates.
    Never fabricates hotel prices; uses user-entered accommodation budget or marks unbudgeted.
    """
    summary = summarize_permits_and_fees(trip)
    travellers = summary['travellers']
    dist_km = Decimal(str(trip.total_distance_km or 0))

    segment_summary = None
    if trip.transport_segments.exists():
        from transport.services.expenses import calculate_segment_transport_summary
        segment_summary = calculate_segment_transport_summary(trip)
        transport_cost = segment_summary['total_group_transport_cost']
        seg_count = segment_summary['segments_count']
        if segment_summary['missing_fare_count'] > 0:
            unavail = segment_summary['missing_fare_count']
            transport_note = (
                f'Multi-modal segments ({seg_count} leg(s)): Rs.{transport_cost} confirmed/entered; '
                f'{unavail} segment(s) await official/user fare'
            )
        else:
            transport_note = f'Multi-modal segments ({seg_count} verified/user-entered leg(s)) for {travellers} traveller(s)'
    elif trip.travel_mode == SavedTrip.TravelMode.DRIVING:
        transport_cost = (dist_km * DRIVING_RATE_INR_PER_KM).quantize(Decimal('0.01'))
        transport_note = f'Estimated cab/fuel across {dist_km} km @ Rs.{DRIVING_RATE_INR_PER_KM}/km (approx., not a fixed fare)'
    elif trip.travel_mode == SavedTrip.TravelMode.TRANSIT:
        transport_cost = (dist_km * Decimal('2.50') * travellers).quantize(Decimal('0.01'))
        transport_note = f'Rough KSRTC/train estimate across {dist_km} km for {travellers} traveller(s)'
    else:
        transport_cost = Decimal('0.00')
        transport_note = f'Minimal direct transit cost ({trip.get_travel_mode_display()})'

    entry_cost = (summary['confirmed_entry_total'] + summary['estimated_entry_total']).quantize(Decimal('0.01'))
    permit_cost = summary['permit_charges_known']
    other_cost = summary['activity_charges_known']

    stay_summary = None
    if trip.accommodation_stays.exists():
        from accommodations.services.pricing import calculate_trip_accommodation_summary
        stay_summary = calculate_trip_accommodation_summary(trip)
        accommodation_cost = stay_summary['total_accommodation_cost']
        trip.estimated_accommodation_cost = accommodation_cost
    else:
        accommodation_cost = Decimal(str(trip.estimated_accommodation_cost or 0)).quantize(Decimal('0.01'))

    trip.estimated_transport_cost = transport_cost
    trip.estimated_entry_cost = entry_cost
    trip.estimated_permit_cost = permit_cost
    trip.estimated_other_cost = other_cost
    trip.save(update_fields=[
        'estimated_transport_cost', 'estimated_entry_cost',
        'estimated_permit_cost', 'estimated_other_cost', 'estimated_accommodation_cost', 'updated_at',
    ])

    total_cost = (transport_cost + entry_cost + permit_cost + accommodation_cost + other_cost).quantize(Decimal('0.01'))
    cost_per_traveller = (total_cost / travellers).quantize(Decimal('0.01'))
    budget = trip.total_budget
    budget_remaining = (budget - total_cost).quantize(Decimal('0.01')) if budget is not None else None
    budget_exceeded = bool(budget_remaining is not None and budget_remaining < 0)

    return {
        **summary,
        'transport_cost': transport_cost,
        'transport_cost_per_person': (
            segment_summary['transport_cost_per_person']
            if segment_summary
            else (transport_cost / travellers).quantize(Decimal('0.01'))
        ),
        'segment_summary': segment_summary,
        'stay_summary': stay_summary,
        'accommodation_per_night': stay_summary['cost_per_night'] if stay_summary else Decimal('0.00'),
        'accommodation_total_nights': stay_summary['total_nights'] if stay_summary else trip.duration_days,
        'accommodation_per_traveller': stay_summary['cost_per_traveller'] if stay_summary else (accommodation_cost / travellers).quantize(Decimal('0.01')),
        'transport_note': transport_note,
        'entry_cost': entry_cost,
        'permit_cost': permit_cost,
        'accommodation_cost': accommodation_cost,
        'other_cost': other_cost,
        'total_estimated_cost': total_cost,
        'cost_per_traveller': cost_per_traveller,
        'total_budget': budget,
        'budget_remaining': budget_remaining,
        'budget_exceeded': budget_exceeded,
    }


def _recompute_day_and_trip_metrics(trip, day_stops_map, optimize_each_day=False):
    """
    Persist TripDay + SavedTripStop timings, distances, warnings, and optimized polylines.
    """
    start_lat, start_lng = resolve_starting_coordinates(trip)
    start_label = trip.starting_location_name or 'Starting Point'
    num_days = max(1, trip.duration_days, max(day_stops_map.keys(), default=1))

    TripDay.objects.filter(trip=trip, day_number__gt=num_days).delete()

    total_distance_km = 0.0
    total_duration_min = 0
    original_distance_km = 0.0
    overall_order = 1
    current_origin = (start_lat, start_lng)
    current_origin_name = start_label

    for day_num in range(1, num_days + 1):
        stops_list = list(day_stops_map.get(day_num, []))
        planned_date = (trip.start_date + datetime.timedelta(days=day_num - 1)) if trip.start_date else None

        if stops_list:
            # Compute baseline straight-line-guided route cost in user order before optimizing
            orig_pts = [current_origin] + [(float(d.latitude), float(d.longitude)) for d in stops_list]
            orig_km = sum(
                calculate_haversine_km(orig_pts[i][0], orig_pts[i][1], orig_pts[i + 1][0], orig_pts[i + 1][1]) * 1.35
                for i in range(len(orig_pts) - 1)
            )
            original_distance_km += orig_km

            if optimize_each_day and len(stops_list) >= 2:
                idx_order = local_nearest_two_opt(orig_pts)
                stops_list = [stops_list[i - 1] for i in idx_order[1:]]

            route_pts = [current_origin] + [(float(d.latitude), float(d.longitude)) for d in stops_list]
            route_res = compute_route(route_pts, profile=trip.travel_mode or 'driving', optimize=False)
            if route_res.get('status') == 'success':
                day_dist = float(route_res.get('distance_km', 0.0))
                day_drive_min = int(route_res.get('duration_min', 0))
                legs = route_res.get('legs') or []
                geometry = route_res.get('geometry') or {}
                route_note = route_res.get('note', '')
            else:
                day_dist = round(orig_km, 2)
                day_drive_min = max(15, int(round(day_dist / 38.0 * 60)))
                legs = []
                geometry = {}
                route_note = route_res.get('message', 'Route unavailable')

            overnight_area = f"{stops_list[-1].village_locality or stops_list[-1].district.name}, {stops_list[-1].district.name}"
        else:
            day_dist = 0.0
            day_drive_min = 0
            legs = []
            geometry = {}
            route_note = 'Leisure / travel buffer day (no destinations scheduled).'
            overnight_area = current_origin_name

        day_obj, _ = TripDay.objects.update_or_create(
            trip=trip,
            day_number=day_num,
            defaults={
                'planned_date': planned_date,
                'start_location_name': current_origin_name,
                'overnight_area': overnight_area[:200],
                'distance_km': Decimal(f'{day_dist:.2f}'),
                'travel_duration_min': day_drive_min,
                'route_geometry_json': geometry,
                'summary_notes': route_note,
            },
        )

        clock_min = _minutes_since_midnight(DAY_START_TIME)
        for idx, dest in enumerate(stops_list):
            if idx < len(legs):
                leg_km = float(legs[idx].get('distance_km', 0.0))
                leg_min = int(legs[idx].get('duration_min', 0))
            else:
                prev_pt = current_origin if idx == 0 else (float(stops_list[idx - 1].latitude), float(stops_list[idx - 1].longitude))
                leg_km = round(calculate_haversine_km(prev_pt[0], prev_pt[1], float(dest.latitude), float(dest.longitude)) * 1.35, 2)
                leg_min = max(10, int(round((leg_km / 38.0) * 60)))

            clock_min += leg_min
            arrival_t = _time_from_minutes(clock_min)
            sched = getattr(dest, 'operating_schedule', None)
            visit_min = int(sched.recommended_duration_min) if sched else 90
            departure_t = _time_from_minutes(clock_min + visit_min)
            clock_min += visit_min

            warns = evaluate_schedule_warnings(
                dest,
                visit_date=planned_date,
                arrival_time=arrival_t,
                visit_duration_min=visit_min,
            )
            if day_dist > MAX_DAY_DRIVE_KM:
                warns.append(f'Heavy travel day ({day_dist:.1f} km total road distance). Consider splitting across days.')

            SavedTripStop.objects.create(
                trip=trip,
                trip_day=day_obj,
                destination=dest,
                day_number=day_num,
                day_stop_order=idx + 1,
                stop_order=overall_order,
                planned_arrival_time=arrival_t,
                planned_departure_time=departure_t,
                visit_duration_min=visit_min,
                leg_distance_km=Decimal(f'{leg_km:.2f}'),
                leg_duration_min=leg_min,
                schedule_warning=' | '.join(warns),
            )
            overall_order += 1

        if stops_list:
            current_origin = (float(stops_list[-1].latitude), float(stops_list[-1].longitude))
            current_origin_name = f'{stops_list[-1].name} ({stops_list[-1].district.name})'

        total_distance_km += day_dist
        total_duration_min += day_drive_min

    trip.total_distance_km = Decimal(f'{total_distance_km:.2f}')
    trip.original_distance_km = Decimal(f'{max(original_distance_km, total_distance_km):.2f}')
    trip.estimated_duration_min = total_duration_min
    trip.optimization_applied = bool(optimize_each_day)
    trip.save(update_fields=[
        'total_distance_km', 'original_distance_km', 'estimated_duration_min', 'optimization_applied', 'updated_at',
    ])


@transaction.atomic
def generate_smart_itinerary(trip, selected_destinations, optimize=True):
    """
    Distribute selected destinations across trip days minimizing backtracking, avoiding verified
    closure days where possible, respecting daylight limits, and reporting infeasible overflow.
    """
    valid_dests = []
    seen_ids = set()
    skipped_unverified = []
    for d in selected_destinations:
        if d.id in seen_ids:
            continue
        seen_ids.add(d.id)
        if not trip.include_unverified and d.verification_status not in (VerificationStatus.VERIFIED, VerificationStatus.LIVE):
            skipped_unverified.append(d.name)
            continue
        valid_dests.append(d)

    num_days = max(1, trip.duration_days)
    start_pt = resolve_starting_coordinates(trip)

    if not valid_dests:
        SavedTripStop.objects.filter(trip=trip).delete()
        TripDay.objects.filter(trip=trip).delete()
        trip.total_distance_km = Decimal('0.00')
        trip.estimated_duration_min = 0
        trip.save(update_fields=['total_distance_km', 'estimated_duration_min', 'updated_at'])
        return {
            'scheduled_count': 0,
            'unscheduled': [],
            'skipped_unverified': skipped_unverified,
            'advice': ['Select at least one VERIFIED destination to build your itinerary.'],
        }

    # Global nearest-neighbor + 2-opt tour starting from tourist's origin
    all_pts = [start_pt] + [(float(d.latitude), float(d.longitude)) for d in valid_dests]
    order_idx = local_nearest_two_opt(all_pts) if optimize else list(range(len(all_pts)))
    ordered_dests = [valid_dests[i - 1] for i in order_idx[1:]]

    day_buckets = {d: [] for d in range(1, num_days + 1)}
    unscheduled = []
    advice = []

    if skipped_unverified:
        advice.append(
            f'Skipped unverified destination(s): {", ".join(skipped_unverified)}. '
            'Enable "Include Unverified Destinations" only if you plan to verify them independently.'
        )

    # Balance stops geographically along the route chain respecting max realistic stops per day
    cur_day = 1
    cur_clock = _minutes_since_midnight(DAY_START_TIME)
    cur_drive_km = 0.0
    prev_pt = start_pt

    for dest in ordered_dests:
        dpt = (float(dest.latitude), float(dest.longitude))
        hop_km = calculate_haversine_km(prev_pt[0], prev_pt[1], dpt[0], dpt[1]) * 1.35
        hop_min = max(10, int(round((hop_km / 38.0) * 60)))
        sched = getattr(dest, 'operating_schedule', None)
        dur_min = int(sched.recommended_duration_min) if sched else 90

        would_exceed = bool(
            day_buckets[cur_day]
            and (cur_clock + hop_min + dur_min > DAY_END_MINUTES or cur_drive_km + hop_km > MAX_DAY_DRIVE_KM or len(day_buckets[cur_day]) >= 5)
        )
        if would_exceed:
            if cur_day < num_days:
                cur_day += 1
                cur_clock = _minutes_since_midnight(DAY_START_TIME)
                cur_drive_km = 0.0
                hop_km = calculate_haversine_km(prev_pt[0], prev_pt[1], dpt[0], dpt[1]) * 1.35
                hop_min = max(10, int(round((hop_km / 38.0) * 60)))
            else:
                unscheduled.append({
                    'destination': dest,
                    'reason': (
                        f'Exceeds realistic {num_days}-day daylight & driving limits '
                        f'(+{hop_km:.0f} km / +{dur_min} min).'
                    ),
                })
                continue

        day_buckets[cur_day].append(dest)
        cur_clock += hop_min + dur_min
        cur_drive_km += hop_km
        prev_pt = dpt

    # Closure-day avoidance check & smart day swap when trip.start_date is set
    if trip.start_date and num_days > 1:
        for day_num in range(1, num_days + 1):
            pdate = trip.start_date + datetime.timedelta(days=day_num - 1)
            for idx, dest in enumerate(list(day_buckets[day_num])):
                sched = getattr(dest, 'operating_schedule', None)
                if sched and sched.is_verified and pdate.weekday() in sched.closed_weekday_indices():
                    # Look for an alternative day where this destination is open and not overloaded
                    for alt_day in range(1, num_days + 1):
                        if alt_day == day_num or len(day_buckets[alt_day]) >= 5:
                            continue
                        alt_date = trip.start_date + datetime.timedelta(days=alt_day - 1)
                        if alt_date.weekday() not in sched.closed_weekday_indices():
                            day_buckets[day_num].pop(idx)
                            day_buckets[alt_day].append(dest)
                            advice.append(
                                f'Moved "{dest.name}" from Day {day_num} ({pdate.strftime("%A")} closure) '
                                f'to Day {alt_day} ({alt_date.strftime("%A")}).'
                            )
                            break

    SavedTripStop.objects.filter(trip=trip).delete()
    _recompute_day_and_trip_metrics(trip, day_buckets, optimize_each_day=optimize)
    expenses = calculate_trip_expenses(trip)

    if unscheduled:
        names = ', '.join(u['destination'].name for u in unscheduled)
        advice.append(
            f'{len(unscheduled)} destination(s) could not fit realistically inside {num_days} day(s) without overloading '
            f'({names}). Extend your end date by {max(1, (len(unscheduled) + 2) // 3)} day(s) or remove distant stops.'
        )

    return {
        'scheduled_count': sum(len(v) for v in day_buckets.values()),
        'unscheduled': unscheduled,
        'skipped_unverified': skipped_unverified,
        'advice': advice,
        'expenses': expenses,
    }


@transaction.atomic
def recalculate_trip_from_stops(trip, optimize_each_day=False):
    """
    Recomputes TripDay polylines, stop timings, closure warnings, permits, and expenses after
    manual stop reordering, day reassignment, or stop removal.
    """
    stops = list(
        trip.stops.select_related(
            'destination', 'destination__district', 'destination__operating_schedule'
        ).order_by('day_number', 'day_stop_order', 'stop_order')
    )
    day_buckets = {}
    for s in stops:
        day_buckets.setdefault(max(1, s.day_number), []).append(s.destination)

    trip.stops.all().delete()
    if day_buckets:
        _recompute_day_and_trip_metrics(trip, day_buckets, optimize_each_day=optimize_each_day)
    else:
        TripDay.objects.filter(trip=trip).delete()
        trip.total_distance_km = Decimal('0.00')
        trip.original_distance_km = Decimal('0.00')
        trip.estimated_duration_min = 0
        trip.save(update_fields=['total_distance_km', 'original_distance_km', 'estimated_duration_min', 'updated_at'])

    return calculate_trip_expenses(trip)
