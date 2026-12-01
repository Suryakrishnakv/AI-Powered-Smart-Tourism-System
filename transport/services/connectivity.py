from decimal import Decimal
from django.db.models import Q

from core.models import VerificationStatus
from destinations.models import Destination, District, TransportHub
from destinations.services.itinerary import KERALA_CITY_COORDS
from destinations.services.places import geocode_kerala_location
from destinations.services.routing import calculate_haversine_km, compute_route
from transport.models import (
    DataBasisChoices,
    DestinationTransportConnection,
    TransportMode,
    TransportRoute,
)

LIVE_UNAVAILABLE_MSG = (
    'Live schedule or fare information is currently unavailable. '
    'Please verify with the transport provider.'
)

MAX_ROAD_CHECK_STRAIGHT_KM = 180.0


def get_true_road_metrics(lat1, lng1, lat2, lng2):
    """
    Compute road-network distance and duration via OSRM / Google Routes only.
    Never derives road distance by multiplying straight-line distance by an arbitrary factor.
    Returns (road_km, duration_min, provider) or (None, None, 'unavailable').
    """
    route = compute_route([(lat1, lng1), (lat2, lng2)], profile='driving', optimize=False)
    if route.get('status') == 'success' and not route.get('is_fallback'):
        return route.get('distance_km'), route.get('duration_min'), route.get('provider', 'osrm')
    return None, None, 'unavailable'


def serialize_hub(hub, ref_lat=None, ref_lng=None, include_road=False):
    hlat, hlng = float(hub.latitude), float(hub.longitude)
    straight_km = (
        round(calculate_haversine_km(ref_lat, ref_lng, hlat, hlng), 2)
        if ref_lat is not None and ref_lng is not None
        else None
    )
    road_km = None
    road_min = None
    road_provider = 'not_requested'
    if (
        include_road
        and straight_km is not None
        and straight_km <= MAX_ROAD_CHECK_STRAIGHT_KM
    ):
        road_km, road_min, road_provider = get_true_road_metrics(ref_lat, ref_lng, hlat, hlng)

    return {
        'id': hub.id,
        'name': hub.name,
        'hub_type': hub.hub_type,
        'hub_type_label': hub.get_hub_type_display(),
        'code': hub.code,
        'district': hub.district.name,
        'district_slug': hub.district.slug,
        'locality': hub.locality,
        'address': hub.address,
        'lat': hlat,
        'lng': hlng,
        'contact_info': hub.contact_info,
        'official_website': hub.official_website or hub.source_url,
        'source_name': hub.source_name,
        'source_url': hub.source_url,
        'verification_status': hub.verification_status,
        'last_verified_date': hub.last_verified_date.isoformat() if hub.last_verified_date else None,
        'straight_line_km': straight_km,
        'road_distance_km': road_km,
        'road_duration_min': road_min,
        'road_provider': road_provider,
        'directions_url': (
            f'https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route={hlat:.6f}%2C{hlng:.6f}%3B{ref_lat:.6f}%2C{ref_lng:.6f}'
            if ref_lat is not None and ref_lng is not None
            else f'https://www.openstreetmap.org/?mlat={hlat:.6f}&mlon={hlng:.6f}#map=15/{hlat:.6f}/{hlng:.6f}'
        ),
    }


def find_nearest_hubs_grouped(lat, lng, include_road=False, limit_per_type=3):
    """Return nearest verified hubs grouped cleanly by Airports, Rail, KSRTC, Private Bus, Ferry, and Water Metro."""
    hubs = list(
        TransportHub.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district')
    )
    by_type = {htype: [] for htype, _ in TransportHub.HubType.choices}
    for h in hubs:
        d_km = calculate_haversine_km(lat, lng, float(h.latitude), float(h.longitude))
        by_type.setdefault(h.hub_type, []).append((d_km, h))

    grouped = {}
    for htype, items in by_type.items():
        items.sort(key=lambda pair: pair[0])
        take = items[: (4 if htype == TransportHub.HubType.AIRPORT else limit_per_type)]
        serialized = []
        for idx, (_d_km, h) in enumerate(take):
            # Query road route for top entries when requested so responses remain crisp and cached
            do_road = bool(include_road and idx < 2)
            row = serialize_hub(h, ref_lat=lat, ref_lng=lng, include_road=do_road)
            if htype == TransportHub.HubType.WATER_METRO and row['straight_line_km'] is not None and row['straight_line_km'] > 50:
                continue
            serialized.append(row)
        grouped[htype] = serialized
    return grouped


def resolve_last_mile_guidance(destination, nearest_hubs_grouped=None):
    """
    Build authoritative last-mile access guidance without inventing 4x4/permit restrictions.
    """
    links = list(
        DestinationTransportConnection.objects.filter(
            destination=destination,
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        ).select_related('hub')
    )
    advisories = []
    requires_special = False

    for link in links:
        if link.requires_special_vehicle:
            requires_special = True
        advisories.append({
            'mode': link.get_mode_display(),
            'hub_name': link.hub.name if link.hub else 'Local Approach Point',
            'options': link.last_mile_options,
            'fare_note': link.estimated_last_mile_fare_note,
            'requires_special_vehicle': link.requires_special_vehicle,
            'special_vehicle_note': link.special_vehicle_note,
            'access_warning': link.access_warning,
            'source_name': link.source_name,
            'official_guidance_url': link.official_guidance_url or link.source_url,
            'last_verified_date': link.last_verified_date.isoformat() if link.last_verified_date else None,
        })

    # Also surface audited destination permit notices cleanly if relevant to approach vehicles
    perm_text = (destination.permit_requirements or '').strip()
    if perm_text and not advisories:
        has_confirmed_restriction = any(
            kw in perm_text.lower() for kw in ('4x4', 'barred', 'safari vehicle', 'forest vehicle', 'permit mandatory')
        )
        if has_confirmed_restriction:
            requires_special = True
        advisories.append({
            'mode': 'Verified Destination Access Notice',
            'hub_name': destination.village_locality or destination.district.name,
            'options': 'Check local KSRTC feeder bus, authorized taxi, or auto-rickshaw from nearest gateway hub.',
            'fare_note': '',
            'requires_special_vehicle': has_confirmed_restriction,
            'special_vehicle_note': perm_text if has_confirmed_restriction else '',
            'access_warning': perm_text,
            'source_name': destination.source_name or 'Verified Kerala Tourism Record',
            'official_guidance_url': destination.official_website or destination.source_url,
            'last_verified_date': destination.last_verified_date.isoformat() if destination.last_verified_date else None,
        })

    # Standard local transport fallback guidance (strictly descriptive, no fabricated prices/rules)
    default_options = ['Taxi / Cab', 'Auto-Rickshaw']
    ksrtc_nearest = (nearest_hubs_grouped or {}).get(TransportHub.HubType.KSRTC_BUS, [])
    ferry_nearest = (nearest_hubs_grouped or {}).get(TransportHub.HubType.FERRY_JETTY, [])
    if ksrtc_nearest and (ksrtc_nearest[0].get('straight_line_km') or 999) <= 25:
        default_options.insert(0, f"Local Feeder Bus / KSRTC from {ksrtc_nearest[0]['name']}")
    if ferry_nearest and (ferry_nearest[0].get('straight_line_km') or 999) <= 8:
        default_options.append(f"Backwater Boat / Ferry near {ferry_nearest[0]['name']}")

    return {
        'requires_special_vehicle': requires_special,
        'advisories': advisories,
        'standard_local_options': default_options,
    }


def _serialize_route_result(route_obj, ref_date=None):
    schedules = list(route_obj.schedules.all())
    fares = list(route_obj.fares.all())
    stops = list(route_obj.stops.select_related('hub').order_by('stop_order'))

    sched_list = []
    has_live_or_official_time = False
    for s in schedules:
        if s.departure_time:
            has_live_or_official_time = True
        sched_list.append({
            'label': s.schedule_label,
            'departure_time': s.departure_time.strftime('%H:%M') if s.departure_time else None,
            'arrival_time': s.arrival_time.strftime('%H:%M') if s.arrival_time else None,
            'operating_days': s.operating_days,
            'frequency_note': s.frequency_note,
            'schedule_basis': s.schedule_basis,
            'schedule_basis_label': s.get_schedule_basis_display(),
        })

    fare_list = []
    has_verified_fare = False
    for f in fares:
        if f.amount_inr is not None:
            has_verified_fare = True
        fare_list.append({
            'fare_class': f.fare_class,
            'amount_inr': float(f.amount_inr) if f.amount_inr is not None else None,
            'fare_basis': f.fare_basis,
            'fare_basis_label': f.get_fare_basis_display(),
            'charge_scope': f.charge_scope,
            'charge_scope_label': f.get_charge_scope_display(),
            'notes': f.notes,
        })

    return {
        'id': route_obj.id,
        'code': route_obj.code,
        'name': route_obj.name,
        'mode': route_obj.mode,
        'mode_label': route_obj.get_mode_display(),
        'provider_name': route_obj.provider.name if route_obj.provider else route_obj.source_name,
        'origin_hub': route_obj.origin_hub.name,
        'origin_district': route_obj.origin_hub.district.name,
        'destination_hub': route_obj.destination_hub.name,
        'destination_district': route_obj.destination_hub.district.name,
        'service_type': route_obj.service_type,
        'distance_km': float(route_obj.distance_km) if route_obj.distance_km is not None else None,
        'estimated_duration_min': route_obj.estimated_duration_min,
        'stops': [
            {
                'order': st.stop_order,
                'name': st.stop_name,
                'hub_id': st.hub_id,
                'district': st.district.name if st.district else '',
            }
            for st in stops
        ],
        'schedules': sched_list,
        'fares': fare_list,
        'has_live_or_official_time': has_live_or_official_time,
        'has_verified_fare': has_verified_fare,
        'availability_notice': '' if (has_live_or_official_time and has_verified_fare) else LIVE_UNAVAILABLE_MSG,
        'booking_url': route_obj.booking_url or (route_obj.provider.booking_url if route_obj.provider else route_obj.source_url),
        'source_name': route_obj.source_name,
        'source_url': route_obj.source_url,
        'last_verified_date': route_obj.last_verified_date.isoformat() if route_obj.last_verified_date else None,
    }


def get_destination_connectivity(destination, include_road=True):
    """Complete 'How to Reach This Destination' bundle for destination detail and dedicated view."""
    dlat, dlng = float(destination.latitude), float(destination.longitude)
    grouped = find_nearest_hubs_grouped(dlat, dlng, include_road=include_road, limit_per_type=3)
    nearby_hub_ids = {h['id'] for rows in grouped.values() for h in rows}

    # Find verified TransportRoutes arriving near this destination or inside this district
    matching_routes = (
        TransportRoute.objects.filter(
            is_active=True,
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        )
        .filter(
            Q(destination_hub_id__in=nearby_hub_ids)
            | Q(destination_hub__district=destination.district)
            | Q(stops__hub_id__in=nearby_hub_ids)
        )
        .select_related('provider', 'origin_hub__district', 'destination_hub__district')
        .prefetch_related('schedules', 'fares', 'stops__hub', 'stops__district')
        .distinct()[:8]
    )

    last_mile = resolve_last_mile_guidance(destination, nearest_hubs_grouped=grouped)
    return {
        'destination_id': destination.id,
        'destination_name': destination.name,
        'district': destination.district.name,
        'lat': dlat,
        'lng': dlng,
        'hubs_by_category': grouped,
        'airports': grouped.get(TransportHub.HubType.AIRPORT, []),
        'railways': grouped.get(TransportHub.HubType.RAILWAY, []),
        'ksrtc_buses': grouped.get(TransportHub.HubType.KSRTC_BUS, []),
        'private_buses': grouped.get(TransportHub.HubType.PRIVATE_BUS, []),
        'ferry_jetties': grouped.get(TransportHub.HubType.FERRY_JETTY, []),
        'water_metro': grouped.get(TransportHub.HubType.WATER_METRO, []),
        'routes': [_serialize_route_result(r) for r in matching_routes],
        'last_mile': last_mile,
    }


def resolve_location_point(query_text):
    """Resolve a user-entered location string into verified DB Destination, TransportHub, city, or Nominatim geocode."""
    q = (query_text or '').strip()
    if not q:
        return None

    # 1. Exact/partial TransportHub match
    hub = (
        TransportHub.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        )
        .filter(Q(name__icontains=q) | Q(code__iexact=q) | Q(locality__icontains=q))
        .select_related('district')
        .first()
    )
    if hub:
        return {
            'kind': 'hub',
            'id': hub.id,
            'name': hub.name,
            'district': hub.district.name,
            'lat': float(hub.latitude),
            'lng': float(hub.longitude),
            'source': hub.source_name,
        }

    # 2. Destination match
    dest = (
        Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        )
        .filter(Q(name__icontains=q) | Q(village_locality__icontains=q))
        .select_related('district')
        .first()
    )
    if dest:
        return {
            'kind': 'destination',
            'id': dest.id,
            'name': dest.name,
            'district': dest.district.name,
            'lat': float(dest.latitude),
            'lng': float(dest.longitude),
            'source': dest.source_name or 'Verified Kerala Destination DB',
        }

    # 3. Verified Kerala city coordinates
    q_low = q.lower()
    for label, (clat, clng) in KERALA_CITY_COORDS.items():
        if label in q_low or q_low in label:
            dist = District.objects.filter(name__icontains=label.split('/')[0].strip()).first()
            return {
                'kind': 'city',
                'id': None,
                'name': label.title(),
                'district': dist.name if dist else label.title(),
                'lat': clat,
                'lng': clng,
                'source': 'Kerala District Reference Coordinates',
            }

    # 4. Cached OSM Nominatim Kerala lookup
    geo_hits = geocode_kerala_location(q)
    if geo_hits:
        g = geo_hits[0]
        return {
            'kind': 'geocode',
            'id': None,
            'name': g['label'],
            'district': '',
            'lat': g['lat'],
            'lng': g['lng'],
            'source': g.get('source_label', 'OpenStreetMap Nominatim'),
        }

    return None


def search_transport_to_destination(
    origin_query,
    dest_query,
    preferred_mode='',
    travellers=1,
    travel_date=None,
    include_road=True,
):
    """
    Unified transport search returning verified transit routes + true OSRM road estimates
    with honest missing-schedule notices when live authority APIs are unavailable.
    """
    origin_pt = resolve_location_point(origin_query)
    dest_pt = resolve_location_point(dest_query)

    results = []
    road_metrics = {'distance_km': None, 'duration_min': None, 'provider': 'unavailable'}
    if origin_pt and dest_pt and include_road:
        rk, rm, rp = get_true_road_metrics(
            origin_pt['lat'], origin_pt['lng'], dest_pt['lat'], dest_pt['lng']
        )
        road_metrics = {'distance_km': rk, 'duration_min': rm, 'provider': rp}

    route_qs = TransportRoute.objects.filter(
        is_active=True,
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
    ).select_related('provider', 'origin_hub__district', 'destination_hub__district').prefetch_related(
        'schedules', 'fares', 'stops__hub', 'stops__district'
    )

    if preferred_mode:
        route_qs = route_qs.filter(mode=preferred_mode)

    o_terms = [t for t in (origin_query or '').replace(',', ' ').split() if len(t) >= 3]
    d_terms = [t for t in (dest_query or '').replace(',', ' ').split() if len(t) >= 3]
    if origin_pt and origin_pt.get('district'):
        o_terms.append(origin_pt['district'])
    if dest_pt and dest_pt.get('district'):
        d_terms.append(dest_pt['district'])

    matched_routes = []
    for route in route_qs:
        orig_blob = ' '.join(
            [
                route.name,
                route.origin_hub.name,
                route.origin_hub.locality,
                route.origin_hub.district.name,
                *(s.stop_name for s in route.stops.all()),
            ]
        ).lower()
        dest_blob = ' '.join(
            [
                route.name,
                route.destination_hub.name,
                route.destination_hub.locality,
                route.destination_hub.district.name,
                *(s.stop_name for s in route.stops.all()),
            ]
        ).lower()
        # Treat 'kochi' and 'ernakulam' synonymously for matching Ernakulam hubs
        if 'kochi' in (origin_query or '').lower():
            o_terms.append('ernakulam')
        if 'thekkady' in (dest_query or '').lower():
            d_terms.append('kumily')
        if 'athirappilly' in (dest_query or '').lower():
            d_terms.append('chalakudy')
        if 'wayanad' in (dest_query or '').lower():
            d_terms.append('kalpetta')

        o_ok = not o_terms or any(t.lower() in orig_blob for t in o_terms)
        d_ok = not d_terms or any(t.lower() in dest_blob for t in d_terms)
        if o_ok and d_ok:
            matched_routes.append(_serialize_route_result(route, ref_date=travel_date))

    # Add honest road-capable mode option cards when user searches Cab / Auto / Private / Walking
    road_modes = []
    if origin_pt and dest_pt:
        straight_km = round(
            calculate_haversine_km(origin_pt['lat'], origin_pt['lng'], dest_pt['lat'], dest_pt['lng']),
            2,
        )
        road_modes.append({
            'mode': TransportMode.TAXI,
            'mode_label': 'Taxi / Cab / Private Vehicle',
            'origin': origin_pt['name'],
            'destination': dest_pt['name'],
            'straight_line_km': straight_km,
            'road_distance_km': road_metrics['distance_km'],
            'duration_min': road_metrics['duration_min'],
            'provider_label': 'OSRM Road Geometry' if road_metrics['distance_km'] is not None else 'Road Routing Unavailable',
            'fare_notice': LIVE_UNAVAILABLE_MSG,
        })
        if straight_km <= 5.0:
            road_modes.append({
                'mode': TransportMode.WALKING,
                'mode_label': 'Walking',
                'origin': origin_pt['name'],
                'destination': dest_pt['name'],
                'straight_line_km': straight_km,
                'road_distance_km': road_metrics['distance_km'],
                'duration_min': max(5, round((road_metrics['distance_km'] or straight_km) / 4.2 * 60)),
                'provider_label': 'Short local distance (<= 5 km)',
                'fare_notice': 'Free / Walking route',
            })

    return {
        'origin': origin_pt,
        'destination': dest_pt,
        'preferred_mode': preferred_mode,
        'travellers': max(1, int(travellers or 1)),
        'travel_date': travel_date.isoformat() if travel_date else None,
        'road_metrics': road_metrics,
        'transit_routes': matched_routes,
        'road_options': road_modes,
        'live_unavailable_message': LIVE_UNAVAILABLE_MSG,
    }


def plan_multimodal_journey(origin_query, dest_destination, travellers=1, include_road=True):
    """
    Build structured multi-modal journey options strictly from verified hubs, verified transit routes,
    verified last-mile guidance, and OSRM road legs — never inventing non-existent bus/rail links.
    """
    origin_pt = resolve_location_point(origin_query)
    if not origin_pt or not dest_destination:
        return {
            'origin': origin_pt,
            'destination': dest_destination.name if dest_destination else None,
            'plans': [],
            'note': 'Provide a recognized starting location in Kerala and a valid destination.',
        }

    olat, olng = origin_pt['lat'], origin_pt['lng']
    dlat, dlng = float(dest_destination.latitude), float(dest_destination.longitude)
    origin_hubs = find_nearest_hubs_grouped(olat, olng, include_road=False, limit_per_type=2)
    dest_conn = get_destination_connectivity(dest_destination, include_road=include_road)
    dest_hubs = dest_conn['hubs_by_category']

    # Build verified trunk routes matching origin corridor to destination gateway hub/district
    search_res = search_transport_to_destination(
        origin_query=origin_query,
        dest_query=dest_destination.name,
        travellers=travellers,
        include_road=include_road,
    )

    plans = []
    for route in search_res['transit_routes'][:4]:
        orig_hub_obj = TransportHub.objects.filter(name=route['origin_hub']).first()
        dest_hub_obj = TransportHub.objects.filter(name=route['destination_hub']).first()
        if not orig_hub_obj or not dest_hub_obj:
            continue

        leg1_road_km, leg1_min, leg1_prov = (
            get_true_road_metrics(olat, olng, float(orig_hub_obj.latitude), float(orig_hub_obj.longitude))
            if include_road
            else (None, None, 'not_requested')
        )
        leg3_road_km, leg3_min, leg3_prov = (
            get_true_road_metrics(float(dest_hub_obj.latitude), float(dest_hub_obj.longitude), dlat, dlng)
            if include_road
            else (None, None, 'not_requested')
        )

        last_mile_summary = (
            dest_conn['last_mile']['advisories'][0]['options']
            if dest_conn['last_mile']['advisories']
            else ', '.join(dest_conn['last_mile']['standard_local_options'])
        )

        plans.append({
            'title': f"{route['mode_label']} Corridor via {dest_hub_obj.name}",
            'supported': True,
            'segments': [
                {
                    'step': 1,
                    'start_point': origin_pt['name'],
                    'end_point': orig_hub_obj.name,
                    'mode': 'TAXI' if (leg1_road_km or calculate_haversine_km(olat, olng, float(orig_hub_obj.latitude), float(orig_hub_obj.longitude))) > 2.5 else 'WALKING',
                    'mode_label': 'Feeder Auto / Cab / Local Bus' if (leg1_road_km or 3) > 2.5 else 'Local Walk / Auto',
                    'distance_km': leg1_road_km,
                    'straight_line_km': round(calculate_haversine_km(olat, olng, float(orig_hub_obj.latitude), float(orig_hub_obj.longitude)), 2),
                    'duration_min': leg1_min,
                    'fare_text': 'Fare unavailable (verify local auto/cab rate)',
                    'data_source': f'{orig_hub_obj.source_name} + {leg1_prov.upper()} Road',
                },
                {
                    'step': 2,
                    'start_point': orig_hub_obj.name,
                    'end_point': dest_hub_obj.name,
                    'mode': route['mode'],
                    'mode_label': f"{route['mode_label']} ({route['provider_name']})",
                    'distance_km': route['distance_km'],
                    'straight_line_km': round(calculate_haversine_km(float(orig_hub_obj.latitude), float(orig_hub_obj.longitude), float(dest_hub_obj.latitude), float(dest_hub_obj.longitude)), 2),
                    'duration_min': route['estimated_duration_min'],
                    'fare_text': route['availability_notice'] or 'Verified Tariff',
                    'booking_url': route['booking_url'],
                    'data_source': route['source_name'],
                },
                {
                    'step': 3,
                    'start_point': dest_hub_obj.name,
                    'end_point': dest_destination.name,
                    'mode': 'JEEP' if dest_conn['last_mile']['requires_special_vehicle'] else 'AUTO',
                    'mode_label': f"Last-Mile Transfer: {last_mile_summary}",
                    'distance_km': leg3_road_km,
                    'straight_line_km': round(calculate_haversine_km(float(dest_hub_obj.latitude), float(dest_hub_obj.longitude), dlat, dlng), 2),
                    'duration_min': leg3_min,
                    'fare_text': 'Local fare depends on chosen mode (no invented price)',
                    'data_source': dest_destination.source_name or 'Verified Destination Access Metadata',
                },
            ],
        })

    # Always also provide transparent Direct Road Option (Private Vehicle / Taxi) using real road distance
    direct_km, direct_min, direct_prov = (
        get_true_road_metrics(olat, olng, dlat, dlng)
        if include_road
        else (None, None, 'not_requested')
    )
    plans.append({
        'title': 'Direct Road Transfer (Taxi / Private Vehicle)',
        'supported': True,
        'segments': [
            {
                'step': 1,
                'start_point': origin_pt['name'],
                'end_point': dest_destination.name,
                'mode': TransportMode.PRIVATE_VEHICLE,
                'mode_label': 'Direct Road Journey (Taxi / Private Car)',
                'distance_km': direct_km,
                'straight_line_km': round(calculate_haversine_km(olat, olng, dlat, dlng), 2),
                'duration_min': direct_min,
                'fare_text': 'Manual / fuel / cab estimate in Trip Expense Calculator',
                'data_source': 'OSRM Road Network' if direct_km is not None else 'Straight-line fallback only (OSRM unavailable)',
            }
        ],
    })

    # Helpful nearby origin/destination rail & airport context
    return {
        'origin': origin_pt,
        'destination': {
            'id': dest_destination.id,
            'name': dest_destination.name,
            'district': dest_destination.district.name,
            'url': dest_destination.get_absolute_url(),
        },
        'origin_hubs': origin_hubs,
        'destination_hubs': dest_hubs,
        'last_mile': dest_conn['last_mile'],
        'plans': plans,
        'live_unavailable_message': LIVE_UNAVAILABLE_MSG,
    }
