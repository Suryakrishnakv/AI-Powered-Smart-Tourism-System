from django.db.models import Q
from django.utils import timezone

from destinations.models import Destination
from destinations.services.routing import calculate_haversine_km
from safety.models import (
    DestinationSafetyNotice,
    EmergencyService,
    FestivalEvent,
    SafetyVerificationStatus,
    TravelAlert,
)
from safety.services.weather import get_weather_for_location
from transport.services.connectivity import get_true_road_metrics


def get_active_alerts(district=None, district_slug='', destination=None, category='', severity=''):
    """Return strictly currently valid, active, VERIFIED alerts (never expired/pending/rejected)."""
    now = timezone.now()
    qs = TravelAlert.objects.filter(
        is_active=True,
        verification_status=SafetyVerificationStatus.VERIFIED,
    ).filter(
        Q(valid_until__isnull=True) | Q(valid_until__gte=now)
    ).select_related('affected_district', 'affected_destination')

    if district:
        qs = qs.filter(Q(affected_district=district) | Q(affected_district__isnull=True))
    elif district_slug:
        qs = qs.filter(Q(affected_district__slug=district_slug) | Q(affected_district__isnull=True))

    if destination:
        qs = qs.filter(
            Q(affected_destination=destination)
            | (Q(affected_destination__isnull=True) & (Q(affected_district=destination.district) | Q(affected_district__isnull=True)))
        )

    if category:
        qs = qs.filter(category=category)
    if severity:
        qs = qs.filter(severity=severity)
    return list(qs)


def get_destination_safety_bundle(destination):
    """Aggregate verified safety notices, permit rules, closure notices, alerts, and nearest emergency hubs."""
    today = timezone.now().date()
    notices_qs = DestinationSafetyNotice.objects.filter(
        verification_status=SafetyVerificationStatus.VERIFIED
    ).filter(Q(valid_until__isnull=True) | Q(valid_until__gte=today))

    specific_notices = list(notices_qs.filter(destination=destination))
    terrain_hints = set()
    cat_slug = destination.category.slug if destination.category_id else ''
    if 'waterfall' in cat_slug:
        terrain_hints.add(DestinationSafetyNotice.TerrainType.WATERFALL)
    elif 'beach' in cat_slug:
        terrain_hints.add(DestinationSafetyNotice.TerrainType.BEACH)
    elif 'hill' in cat_slug:
        terrain_hints.add(DestinationSafetyNotice.TerrainType.HILL_STATION)
    elif 'wildlife' in cat_slug:
        terrain_hints.add(DestinationSafetyNotice.TerrainType.FOREST_WILDLIFE)
    elif 'lake' in cat_slug or 'backwater' in cat_slug:
        terrain_hints.add(DestinationSafetyNotice.TerrainType.BACKWATER)

    general_notices = (
        list(notices_qs.filter(destination__isnull=True, terrain_type__in=terrain_hints))
        if terrain_hints
        else []
    )

    alerts = get_active_alerts(destination=destination)
    sched = getattr(destination, 'operating_schedule', None)
    permit = getattr(destination, 'permit_detail', None)
    emerg_lat = destination.latitude if destination.latitude is not None else getattr(destination.district, 'latitude', None)
    emerg_lng = destination.longitude if destination.longitude is not None else getattr(destination.district, 'longitude', None)
    nearest_emerg = (
        get_nearby_emergency_services(
            float(emerg_lat), float(emerg_lng), limit=4, max_km=60.0, include_road=False
        )
        if emerg_lat is not None and emerg_lng is not None
        else []
    )

    return {
        'notices': specific_notices + general_notices,
        'active_alerts': alerts,
        'safety_instructions': destination.safety_instructions or '',
        'permit_requirements': destination.permit_requirements or '',
        'is_temporarily_closed': bool(sched and sched.is_temporarily_closed),
        'closure_notice': sched.closure_notice if sched else '',
        'permit_required': permit.permit_required if permit else 'UNKNOWN',
        'requires_guide': any(n.requires_authorized_guide for n in specific_notices),
        'nearest_emergency': nearest_emerg,
    }


def serialize_emergency_service(svc, ref_lat=None, ref_lng=None, include_road=False):
    slat = float(svc.latitude) if svc.latitude is not None else None
    slng = float(svc.longitude) if svc.longitude is not None else None
    straight_km = (
        round(calculate_haversine_km(ref_lat, ref_lng, slat, slng), 2)
        if (ref_lat is not None and ref_lng is not None and slat is not None and slng is not None)
        else None
    )
    road_km = None
    road_min = None
    if include_road and straight_km is not None and straight_km <= 120.0:
        road_km, road_min, _ = get_true_road_metrics(ref_lat, ref_lng, slat, slng)

    directions_url = (
        f'https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route={ref_lat:.6f}%2C{ref_lng:.6f}%3B{slat:.6f}%2C{slng:.6f}'
        if (ref_lat is not None and ref_lng is not None and slat is not None and slng is not None)
        else (
            f'https://www.openstreetmap.org/?mlat={slat:.6f}&mlon={slng:.6f}#map=15/{slat:.6f}/{slng:.6f}'
            if (slat is not None and slng is not None)
            else ''
        )
    )

    return {
        'id': svc.id,
        'organization_name': svc.organization_name,
        'category': svc.category,
        'category_label': svc.get_category_display(),
        'district': svc.district.name if svc.district else 'All Kerala (Statewide)',
        'district_slug': svc.district.slug if svc.district else '',
        'locality': svc.locality or '',
        'address': svc.address or 'Not available',
        'phone_number': svc.phone_number,
        'alternate_phone': svc.alternate_phone,
        'lat': slat,
        'lng': slng,
        'is_statewide_helpline': svc.is_statewide_helpline,
        'straight_line_km': straight_km,
        'road_distance_km': road_km,
        'road_duration_min': road_min,
        'directions_url': directions_url,
        'source_name': svc.source_name,
        'source_url': svc.source_url,
        'verification_status': svc.verification_status,
        'last_verified_date': svc.last_verified_date.isoformat() if svc.last_verified_date else None,
        'capacity_notice': 'Verify operational capacity / bed availability directly by phone in urgent emergencies.',
    }


def get_nearby_emergency_services(lat=None, lng=None, category='', district_slug='', limit=12, max_km=100.0, include_road=False):
    """Return VERIFIED geolocated emergency centers (sorted by GPS when provided) plus statutory helplines."""
    qs = EmergencyService.objects.filter(
        verification_status=SafetyVerificationStatus.VERIFIED
    ).select_related('district')

    if category:
        qs = qs.filter(category=category)
    if district_slug:
        qs = qs.filter(Q(district__slug=district_slug) | Q(is_statewide_helpline=True))

    geolocated = []
    statewide = []
    for svc in qs:
        if svc.is_statewide_helpline or svc.latitude is None or svc.longitude is None:
            statewide.append(svc)
        else:
            if lat is not None and lng is not None:
                d_km = calculate_haversine_km(lat, lng, float(svc.latitude), float(svc.longitude))
                if d_km <= max_km:
                    geolocated.append((d_km, svc))
            else:
                geolocated.append((0.0, svc))

    if lat is not None and lng is not None:
        geolocated.sort(key=lambda pair: pair[0])

    out = [
        serialize_emergency_service(svc, ref_lat=lat, ref_lng=lng, include_road=bool(include_road and idx < 4))
        for idx, (_d, svc) in enumerate(geolocated[:limit])
    ]
    if not category or any(s.category == category for s in statewide):
        for s in statewide:
            out.append(serialize_emergency_service(s))
    return out


def search_festivals(district_slug='', month=None, date_str='', category='', cultural_type='', query='', ref_lat=None, ref_lng=None, include_pending=True):
    """Search VERIFIED (+ optionally PENDING unconfirmed-date) Kerala festivals; always hides EXPIRED & REJECTED."""
    allowed = [SafetyVerificationStatus.VERIFIED]
    if include_pending:
        allowed.append(SafetyVerificationStatus.PENDING)

    qs = FestivalEvent.objects.filter(verification_status__in=allowed).select_related('district', 'nearby_destination')
    if district_slug:
        qs = qs.filter(district__slug=district_slug)
    if category:
        qs = qs.filter(category=category)
    if cultural_type:
        qs = qs.filter(cultural_type__icontains=cultural_type)
    if query:
        qs = qs.filter(
            Q(name__icontains=query)
            | Q(location_name__icontains=query)
            | Q(description__icontains=query)
            | Q(district__name__icontains=query)
        )

    import datetime
    target_date = None
    if date_str:
        try:
            target_date = datetime.date.fromisoformat(date_str.strip())
        except ValueError:
            target_date = None

    items = []
    for ev in qs:
        if month is not None:
            m_int = int(month)
            in_dates = bool(
                ev.start_date
                and (ev.start_date.month == m_int or (ev.end_date and ev.start_date.month <= m_int <= ev.end_date.month))
            )
            in_months = m_int in (ev.active_months or [])
            if not (in_dates or in_months):
                continue
        if target_date is not None:
            if not (ev.start_date and ev.dates_confirmed):
                continue
            end_d = ev.end_date or ev.start_date
            if not (ev.start_date <= target_date <= end_d):
                continue

        dist_km = None
        if ref_lat is not None and ref_lng is not None and ev.latitude is not None and ev.longitude is not None:
            dist_km = round(calculate_haversine_km(ref_lat, ref_lng, float(ev.latitude), float(ev.longitude)), 2)

        items.append({
            'id': ev.id,
            'name': ev.name,
            'slug': ev.slug,
            'detail_url': ev.get_absolute_url(),
            'district': ev.district.name,
            'district_slug': ev.district.slug,
            'location_name': ev.location_name,
            'lat': float(ev.latitude) if ev.latitude is not None else None,
            'lng': float(ev.longitude) if ev.longitude is not None else None,
            'distance_km': dist_km,
            'category': ev.category,
            'category_label': ev.get_category_display(),
            'cultural_type': ev.cultural_type,
            'description': ev.description,
            'date_display': ev.date_display,
            'dates_confirmed': ev.dates_confirmed,
            'start_date': ev.start_date.isoformat() if ev.start_date else None,
            'end_date': ev.end_date.isoformat() if ev.end_date else None,
            'schedule_summary': ev.schedule_summary,
            'organizing_authority': ev.organizing_authority,
            'source_name': ev.source_name,
            'official_url': ev.official_url,
            'image_url': ev.image_url or '/static/images/fallbacks/parks-culture-and-entertainment.svg',
            'verification_status': ev.verification_status,
            'last_verified_date': ev.last_verified_date.isoformat() if ev.last_verified_date else None,
        })

    if ref_lat is not None and ref_lng is not None:
        items.sort(key=lambda x: (x['distance_km'] is None, x['distance_km'] or 9999, x['name']))
    return items


def evaluate_trip_weather_and_safety(trip):
    """
    Evaluate weather forecasts, official warnings, closures, and alternative suggestions
    for each planned stop in a SavedTrip without auto-modifying or cancelling the trip.
    """
    stops = list(
        trip.stops.select_related('destination__district', 'destination__category', 'destination__operating_schedule', 'trip_day')
        .order_by('day_number', 'day_stop_order')
    )
    existing_dest_ids = {s.destination_id for s in stops}
    results = []

    for stop in stops:
        dest = stop.destination
        planned_date = stop.trip_day.planned_date if stop.trip_day_id else None
        w_lat = dest.latitude if dest.latitude is not None else getattr(dest.district, 'latitude', None)
        w_lng = dest.longitude if dest.longitude is not None else getattr(dest.district, 'longitude', None)
        weather = (
            get_weather_for_location(
                float(w_lat), float(w_lng),
                location_name=dest.name, district=dest.district, destination=dest,
            )
            if w_lat is not None and w_lng is not None
            else {'available': False, 'message': 'Weather unavailable: destination GPS coordinates are pending verification.'}
        )

        day_forecast = None
        forecast_note = ''
        if weather.get('available'):
            if planned_date:
                d_iso = planned_date.isoformat()
                day_forecast = next((d for d in weather.get('daily', []) if d['date'] == d_iso), None)
                if not day_forecast:
                    forecast_note = (
                        f'Planned date ({planned_date:%d %b %Y}) lies outside the active 7-day Open-Meteo '
                        f'forecast window; showing current/near-term conditions instead.'
                    )
            else:
                day_forecast = weather['daily'][0] if weather.get('daily') else None
                forecast_note = 'No calendar date assigned to this trip day; showing current near-term conditions.'
        else:
            forecast_note = weather.get('message', 'Weather information currently unavailable.')

        safety = get_destination_safety_bundle(dest)
        has_closure = safety['is_temporarily_closed']
        has_warnings = bool(safety['active_alerts'])
        is_heavy_rain = bool(day_forecast and day_forecast.get('is_heavy_rain_or_storm'))

        alternatives = []
        if has_closure or has_warnings or is_heavy_rain:
            alt_qs = (
                Destination.objects.filter(
                    district=dest.district,
                    verification_status='VERIFIED',
                )
                .exclude(id__in=existing_dest_ids)
                .select_related('category', 'operating_schedule')
            )
            scored_alts = []
            for cand in alt_qs:
                cs = getattr(cand, 'operating_schedule', None)
                if cs and cs.is_temporarily_closed:
                    continue
                is_indoor = cand.category.slug in ('historical-places-and-museums', 'temples-and-religious', 'parks-culture-and-entertainment')
                if cand.latitude is None or cand.longitude is None or w_lat is None or w_lng is None:
                    continue
                dist_km = round(
                    calculate_haversine_km(float(w_lat), float(w_lng), float(cand.latitude), float(cand.longitude)), 1
                )
                if dist_km <= 45.0:
                    scored_alts.append((0 if (is_heavy_rain and is_indoor) else 1, dist_km, cand, is_indoor))
            scored_alts.sort(key=lambda x: (x[0], x[1]))
            for _pri, d_km, cand, is_indoor in scored_alts[:3]:
                alternatives.append({
                    'destination_id': cand.id,
                    'name': cand.name,
                    'category': cand.category.name,
                    'distance_km': d_km,
                    'reason': 'Indoor / sheltered attraction suited for rain' if is_indoor else f'Verified open alternative in {dest.district.name}',
                    'detail_url': cand.get_absolute_url(),
                })

        results.append({
            'stop_id': stop.id,
            'day_number': stop.day_number,
            'planned_date': planned_date.isoformat() if planned_date else None,
            'destination_id': dest.id,
            'destination_name': dest.name,
            'district': dest.district.name,
            'weather': weather,
            'day_forecast': day_forecast,
            'forecast_note': forecast_note,
            'is_temporarily_closed': has_closure,
            'closure_notice': safety['closure_notice'],
            'active_alerts': safety['active_alerts'],
            'safety_notices': safety['notices'],
            'alternatives': alternatives,
        })

    return results
