import hashlib
import json
import math
import urllib.error
import urllib.request
from django.conf import settings
from core.models import INDIA_MAX_LAT, INDIA_MAX_LNG, INDIA_MIN_LAT, INDIA_MIN_LNG
from destinations.models import MapApiCache

# All-India bounding box (Indira Point / Andaman & Nicobar to Ladakh & Arunachal Pradesh)
KERALA_MIN_LAT, KERALA_MAX_LAT = INDIA_MIN_LAT, INDIA_MAX_LAT
KERALA_MIN_LNG, KERALA_MAX_LNG = INDIA_MIN_LNG, INDIA_MAX_LNG


def get_map_provider_config():
    """Return active interactive map provider settings without exposing server keys."""
    browser_key = getattr(settings, 'GOOGLE_MAPS_BROWSER_KEY', '').strip()
    server_key = getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', '').strip()
    pref = getattr(settings, 'MAP_PREFERRED_PROVIDER', 'auto').strip().lower()
    if pref == 'leaflet':
        active_provider = 'leaflet'
    elif pref == 'google' and browser_key:
        active_provider = 'google'
    elif browser_key:
        active_provider = 'google'
    else:
        active_provider = 'leaflet'
    return {
        'active_provider': active_provider,
        'google_browser_configured': bool(browser_key),
        'google_server_configured': bool(server_key),
        'supports_live_traffic': active_provider == 'google',
        'supports_places_api': bool(server_key),
        'supports_routes_api': bool(server_key),
    }


def calculate_haversine_km(lat1, lng1, lat2, lng2):
    """Great-circle WGS-84 distance in kilometers."""
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_km * c


def validate_coordinate_pair(lat, lng):
    """Validate numeric WGS-84 bounds and Kerala-region sanity range."""
    try:
        flat = float(lat)
        flng = float(lng)
    except (TypeError, ValueError):
        return False, None, 'Coordinates must be valid numeric latitude and longitude values.'

    if math.isnan(flat) or math.isnan(flng) or math.isinf(flat) or math.isinf(flng):
        return False, None, 'Coordinates cannot be NaN or infinite.'
    if not (-90.0 <= flat <= 90.0 and -180.0 <= flng <= 180.0):
        return False, None, 'Coordinates outside valid global WGS-84 bounds.'
    if not (INDIA_MIN_LAT <= flat <= INDIA_MAX_LAT and INDIA_MIN_LNG <= flng <= INDIA_MAX_LNG):
        return False, None, 'Coordinates fall outside the supported India travel region.'
    return True, (flat, flng), ''


def decode_encoded_polyline(encoded):
    """Decode a Google Maps encoded polyline into [[lng, lat], ...] GeoJSON coordinates."""
    coords = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded or '')
    while index < length:
        for is_lng in (False, True):
            shift = 0
            result = 0
            while index < length:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        coords.append([round(lng / 1e5, 6), round(lat / 1e5, 6)])
    return coords


def local_nearest_two_opt(points):
    """
    Reorders points[1:] relative to fixed start points[0] using nearest-neighbor + 2-opt
    so stop order is deterministic even offline or for >10 OSRM waypoints.
    Returns list of original indices [0, ...].
    """
    n = len(points)
    if n <= 2:
        return list(range(n))

    remaining = set(range(1, n))
    order = [0]
    while remaining:
        last_pt = points[order[-1]]
        nxt = min(
            remaining,
            key=lambda idx: calculate_haversine_km(last_pt[0], last_pt[1], points[idx][0], points[idx][1]),
        )
        order.append(nxt)
        remaining.remove(nxt)

    def path_cost(seq):
        return sum(
            calculate_haversine_km(points[seq[i]][0], points[seq[i]][1], points[seq[i + 1]][0], points[seq[i + 1]][1])
            for i in range(len(seq) - 1)
        )

    improved = True
    while improved and len(order) > 3:
        improved = False
        best_cost = path_cost(order)
        for i in range(1, len(order) - 1):
            for j in range(i + 1, len(order)):
                candidate = order[:i] + list(reversed(order[i:j + 1])) + order[j + 1:]
                cand_cost = path_cost(candidate)
                if cand_cost + 1e-4 < best_cost:
                    order = candidate
                    best_cost = cand_cost
                    improved = True
                    break
            if improved:
                break
    return order


def _make_cache_key(prefix, points, profile, optimize, extra=''):
    rounded = ';'.join(f'{lat:.5f},{lng:.5f}' for lat, lng in points)
    raw = f'{prefix}|{profile}|{int(optimize)}|{extra}|{rounded}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _call_google_routes(points, profile, optimize):
    server_key = getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', '')
    if not server_key or len(points) < 2:
        return None

    mode_map = {
        'driving': 'DRIVE',
        'walking': 'WALK',
        'cycling': 'BICYCLE',
        'transit': 'TRANSIT',
    }
    travel_mode = mode_map.get(profile, 'DRIVE')
    intermediates = [
        {'location': {'latLng': {'latitude': lat, 'longitude': lng}}}
        for lat, lng in points[1:-1]
    ]
    if travel_mode == 'TRANSIT' and intermediates:
        # Google Routes TRANSIT does not support intermediate waypoints cleanly; skip to fallback
        return None

    body = {
        'origin': {'location': {'latLng': {'latitude': points[0][0], 'longitude': points[0][1]}}},
        'destination': {'location': {'latLng': {'latitude': points[-1][0], 'longitude': points[-1][1]}}},
        'intermediates': intermediates,
        'travelMode': travel_mode,
        'computeAlternativeRoutes': len(points) == 2 and travel_mode in ('DRIVE', 'WALK'),
        'optimizeWaypointOrder': bool(optimize and len(intermediates) >= 2 and travel_mode in ('DRIVE', 'BICYCLE')),
    }
    if travel_mode == 'DRIVE':
        body['routingPreference'] = 'TRAFFIC_AWARE'

    headers = {
        'Content-Type': 'application/json',
        'X-Goog-Api-Key': server_key,
        'X-Goog-FieldMask': (
            'routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,'
            'routes.optimizedIntermediateWaypointIndex,routes.legs.distanceMeters,'
            'routes.legs.duration,routes.legs.steps.navigationInstruction,routes.legs.steps.distanceMeters'
        ),
    }
    req = urllib.request.Request(
        'https://routes.googleapis.com/directions/v2:computeRoutes',
        data=json.dumps(body).encode('utf-8'),
        headers=headers,
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=6.0) as resp:
        if resp.status != 200:
            return None
        data = json.loads(resp.read().decode('utf-8'))

    routes = data.get('routes') or []
    if not routes:
        return None

    primary = routes[0]
    dur_str = str(primary.get('duration', '0s')).rstrip('s')
    duration_min = max(1, round(float(dur_str or 0) / 60.0))
    distance_km = round(float(primary.get('distanceMeters', 0)) / 1000.0, 2)
    poly_encoded = (primary.get('polyline') or {}).get('encodedPolyline', '')
    coords = decode_encoded_polyline(poly_encoded) if poly_encoded else [[lng, lat] for lat, lng in points]

    steps = []
    legs_summary = []
    for leg in primary.get('legs', []):
        leg_km = round(float(leg.get('distanceMeters', 0)) / 1000.0, 2)
        leg_min = max(1, round(float(str(leg.get('duration', '0s')).rstrip('s') or 0) / 60.0))
        legs_summary.append({'distance_km': leg_km, 'duration_min': leg_min})
        for st in leg.get('steps', []):
            nav = st.get('navigationInstruction') or {}
            inst = nav.get('instructions') or ''
            if inst:
                steps.append({
                    'instruction': inst,
                    'distance_m': st.get('distanceMeters', 0),
                })

    alternatives = []
    for alt in routes[1:3]:
        alt_dur = max(1, round(float(str(alt.get('duration', '0s')).rstrip('s') or 0) / 60.0))
        alt_km = round(float(alt.get('distanceMeters', 0)) / 1000.0, 2)
        alt_poly = (alt.get('polyline') or {}).get('encodedPolyline', '')
        alternatives.append({
            'distance_km': alt_km,
            'duration_min': alt_dur,
            'geometry': {
                'type': 'LineString',
                'coordinates': decode_encoded_polyline(alt_poly) if alt_poly else coords,
            },
        })

    opt_order = list(range(len(points)))
    inter_idx = primary.get('optimizedIntermediateWaypointIndex') or []
    if inter_idx and len(inter_idx) == len(intermediates):
        opt_order = [0] + [i + 1 for i in inter_idx] + [len(points) - 1]

    return {
        'status': 'success',
        'provider': 'google_routes',
        'is_fallback': False,
        'traffic_aware': travel_mode == 'DRIVE',
        'profile': profile,
        'distance_km': distance_km,
        'duration_min': duration_min,
        'geometry': {'type': 'LineString', 'coordinates': coords},
        'legs': legs_summary,
        'steps': steps[:40],
        'alternatives': alternatives,
        'optimized_order': opt_order,
        'note': (
            'Google Routes traffic-aware travel estimate.'
            if travel_mode == 'DRIVE'
            else f'Google Routes {profile} estimate.'
        ),
    }


def _call_osrm_route(points, profile, optimize):
    if profile == 'transit':
        return None
    osrm_profile = {'driving': 'driving', 'walking': 'foot', 'cycling': 'bicycle'}.get(profile, 'driving')

    # Keep first stop fixed when optimizing via local 2-opt or OSRM trip API
    order = local_nearest_two_opt(points) if (optimize and len(points) >= 3) else list(range(len(points)))
    ordered_points = [points[i] for i in order]
    coords_str = ';'.join(f'{lng:.6f},{lat:.6f}' for lat, lng in ordered_points)

    base = getattr(settings, 'OSRM_BASE_URL', 'https://router.project-osrm.org')
    osrm_url = f'{base}/route/v1/{osrm_profile}/{coords_str}?overview=full&geometries=geojson&steps=true'
    if len(ordered_points) == 2 and profile == 'driving':
        osrm_url += '&alternatives=true'

    req = urllib.request.Request(osrm_url, headers={'User-Agent': 'KeralaSmartTourism/2.0'})
    with urllib.request.urlopen(req, timeout=5.0) as response:
        if response.status != 200:
            return None
        data = json.loads(response.read().decode('utf-8'))

    if data.get('code') != 'Ok' or not data.get('routes'):
        return None

    route = data['routes'][0]
    distance_km = round(route['distance'] / 1000.0, 2)
    duration_min = max(1, round(route['duration'] / 60.0))

    steps = []
    legs_summary = []
    for leg in route.get('legs', []):
        legs_summary.append({
            'distance_km': round(leg.get('distance', 0) / 1000.0, 2),
            'duration_min': max(1, round(leg.get('duration', 0) / 60.0)),
        })
        for st in leg.get('steps', []):
            man = st.get('maneuver') or {}
            mtype = man.get('type', 'continue').replace('_', ' ').title()
            mod = man.get('modifier', '')
            road = st.get('name') or 'Kerala road'
            text = f'{mtype} {mod} onto {road}'.strip() if mod else f'{mtype} on {road}'
            steps.append({'instruction': text, 'distance_m': round(st.get('distance', 0))})

    alternatives = []
    for alt in data['routes'][1:3]:
        alternatives.append({
            'distance_km': round(alt['distance'] / 1000.0, 2),
            'duration_min': max(1, round(alt['duration'] / 60.0)),
            'geometry': alt['geometry'],
        })

    return {
        'status': 'success',
        'provider': 'osrm',
        'is_fallback': False,
        'traffic_aware': False,
        'profile': profile,
        'distance_km': distance_km,
        'duration_min': duration_min,
        'geometry': route['geometry'],
        'legs': legs_summary,
        'steps': steps[:40],
        'alternatives': alternatives,
        'optimized_order': order,
        'note': (
            'OSRM road-network estimate (not live traffic; actual journey time varies with '
            'traffic, weather, and ghat road conditions).'
        ),
    }


def _haversine_fallback_route(points, profile, optimize, reason=''):
    order = local_nearest_two_opt(points) if (optimize and len(points) >= 3) else list(range(len(points)))
    ordered = [points[i] for i in order]
    road_factor = 1.35
    speed_kmh = {'driving': 38.0, 'cycling': 14.0, 'walking': 4.5, 'transit': 28.0}.get(profile, 38.0)

    total_km = 0.0
    legs_summary = []
    for i in range(len(ordered) - 1):
        leg_km = round(
            calculate_haversine_km(ordered[i][0], ordered[i][1], ordered[i + 1][0], ordered[i + 1][1]) * road_factor,
            2,
        )
        leg_min = max(1, round((leg_km / speed_kmh) * 60.0))
        total_km += leg_km
        legs_summary.append({'distance_km': leg_km, 'duration_min': leg_min})

    total_km = round(total_km, 2)
    total_min = max(1, sum(leg['duration_min'] for leg in legs_summary))
    note = 'Routing service unavailable; showing fallback straight-line-adjusted Kerala estimate (not live traffic).'
    if reason:
        note = f'{note} ({reason})'

    return {
        'status': 'success',
        'provider': 'fallback_haversine',
        'is_fallback': True,
        'traffic_aware': False,
        'profile': profile,
        'distance_km': total_km,
        'duration_min': total_min,
        'geometry': {'type': 'LineString', 'coordinates': [[lng, lat] for lat, lng in ordered]},
        'legs': legs_summary,
        'steps': [],
        'alternatives': [],
        'optimized_order': order,
        'note': note,
    }


def compute_route(points, profile='driving', optimize=False, use_cache=True):
    """
    Validate coordinates, consult persistent MapApiCache, invoke Google Routes API v2
    (when server key configured) or OSRM, and fall back gracefully on timeouts/outages.
    """
    if not points or len(points) < 2:
        return {'status': 'error', 'message': 'At least two valid locations are required to calculate a route.'}

    validated = []
    for pair in points:
        ok, norm, err = validate_coordinate_pair(pair[0], pair[1])
        if not ok:
            return {'status': 'error', 'message': err}
        validated.append(norm)

    allowed_profiles = {'driving', 'walking', 'cycling', 'transit'}
    if profile not in allowed_profiles:
        profile = 'driving'

    provider_pref = 'google_routes' if getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', '') else 'osrm'
    cache_key = _make_cache_key('route_v2', validated, profile, optimize, extra=provider_pref)
    if use_cache:
        cached = MapApiCache.get_cached(cache_key)
        if cached:
            cached_copy = dict(cached)
            cached_copy['cached'] = True
            return cached_copy

    result = None
    last_err = ''
    if getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', ''):
        try:
            result = _call_google_routes(validated, profile, optimize)
        except Exception as exc:
            last_err = f'Google Routes error: {type(exc).__name__}'

    if result is None:
        try:
            result = _call_osrm_route(validated, profile, optimize)
        except Exception as exc:
            last_err = f'OSRM unavailable: {type(exc).__name__}'

    if result is None:
        result = _haversine_fallback_route(validated, profile, optimize, reason=last_err)

    result['cached'] = False
    ttl = getattr(settings, 'ROUTES_CACHE_TTL_MINUTES', 360)
    # Cache real responses longer; cache fallback briefly (10 mins) so recovery happens quickly
    cache_ttl = ttl if not result.get('is_fallback') else 10
    MapApiCache.set_cached(cache_key, result.get('provider', 'osrm'), 'route', result, ttl_minutes=cache_ttl)
    return result
