import hashlib
import json
import urllib.parse
import urllib.request
from django.conf import settings
from django.db.models import Q
from core.models import VerificationStatus
from destinations.models import Destination, MapApiCache, TransportHub
from destinations.services.routing import calculate_haversine_km, compute_route


EXTERNAL_PLACE_TYPE_MAP = {
    'hotels': ('lodging', '["tourism"~"hotel|resort|guest_house"]'),
    'restaurants': ('restaurant', '["amenity"="restaurant"]'),
    'hospitals': ('hospital', '["amenity"~"hospital|clinic"]'),
    'petrol': ('gas_station', '["amenity"="fuel"]'),
    'parking': ('parking', '["amenity"="parking"]'),
    'atms': ('atm', '["amenity"="atm"]'),
    'railway': ('train_station', '["railway"="station"]'),
    'bus_stands': ('bus_station', '["amenity"="bus_station"]'),
}


def get_nearest_transport_hubs(lat, lng, limit=5, include_road=False):
    """
    Returns nearest verified Kerala TransportHub records sorted by distance.
    Clearly labels straight-line vs road distance.
    """
    hubs = TransportHub.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district')

    scored = []
    for h in hubs:
        hlat, hlng = float(h.latitude), float(h.longitude)
        straight = round(calculate_haversine_km(lat, lng, hlat, hlng), 2)
        scored.append((straight, h, hlat, hlng))

    scored.sort(key=lambda item: item[0])
    results = []
    for straight, h, hlat, hlng in scored[:limit]:
        road_km = None
        road_min = None
        distance_mode = 'straight_line'
        if include_road and straight <= 120.0:
            route = compute_route([(lat, lng), (hlat, hlng)], profile='driving', optimize=False)
            if route.get('status') == 'success' and not route.get('is_fallback'):
                road_km = route['distance_km']
                road_min = route['duration_min']
                distance_mode = 'road_network'

        results.append({
            'id': h.id,
            'name': h.name,
            'hub_type': h.hub_type,
            'hub_type_label': h.get_hub_type_display(),
            'code': h.code,
            'district': h.district.name,
            'address': h.address,
            'lat': hlat,
            'lng': hlng,
            'straight_line_km': straight,
            'road_distance_km': road_km,
            'road_duration_min': road_min,
            'distance_mode': distance_mode,
            'source_name': h.source_name,
        })
    return results


def _query_google_places_nearby(lat, lng, included_type, radius_m):
    server_key = getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', '')
    if not server_key:
        return None
    body = {
        'includedTypes': [included_type],
        'maxResultCount': 8,
        'locationRestriction': {
            'circle': {'center': {'latitude': lat, 'longitude': lng}, 'radius': float(min(radius_m, 30000))}
        },
    }
    headers = {
        'Content-Type': 'application/json',
        'X-Goog-Api-Key': server_key,
        'X-Goog-FieldMask': 'places.displayName,places.formattedAddress,places.location,places.primaryType',
    }
    req = urllib.request.Request(
        'https://places.googleapis.com/v1/places:searchNearby',
        data=json.dumps(body).encode('utf-8'),
        headers=headers,
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        if resp.status != 200:
            return None
        data = json.loads(resp.read().decode('utf-8'))
    out = []
    for p in data.get('places', []):
        loc = p.get('location') or {}
        plat, plng = loc.get('latitude'), loc.get('longitude')
        if plat is None or plng is None:
            continue
        out.append({
            'name': (p.get('displayName') or {}).get('text', 'Nearby Place'),
            'address': p.get('formattedAddress', ''),
            'lat': plat,
            'lng': plng,
            'distance_km': round(calculate_haversine_km(lat, lng, plat, plng), 2),
            'source_label': 'Google Places API (External)',
            'is_db_verified': False,
        })
    return out


def _query_overpass_nearby(lat, lng, osm_filter, radius_m):
    overpass_url = getattr(settings, 'OVERPASS_API_URL', 'https://overpass-api.de/api/interpreter')
    radius_m = int(min(radius_m, 15000))
    ql = f'[out:json][timeout:6];(node{osm_filter}(around:{radius_m},{lat:.5f},{lng:.5f}););out body 12;'
    req = urllib.request.Request(
        overpass_url,
        data=urllib.parse.urlencode({'data': ql}).encode('utf-8'),
        headers={'User-Agent': 'KeralaSmartTourism/2.0'},
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        if resp.status != 200:
            return None
        data = json.loads(resp.read().decode('utf-8'))
    out = []
    for el in data.get('elements', [])[:10]:
        tags = el.get('tags') or {}
        name = tags.get('name') or tags.get('brand') or tags.get('amenity') or 'Unnamed OSM Feature'
        plat, plng = el.get('lat'), el.get('lon')
        if plat is None or plng is None:
            continue
        out.append({
            'name': str(name).title(),
            'address': tags.get('addr:city') or tags.get('addr:street') or 'OpenStreetMap Feature',
            'lat': plat,
            'lng': plng,
            'distance_km': round(calculate_haversine_km(lat, lng, plat, plng), 2),
            'source_label': 'OpenStreetMap (External Unverified)',
            'is_db_verified': False,
        })
    out.sort(key=lambda x: x['distance_km'])
    return out


def discover_nearby_places(lat, lng, category_filter='attractions', radius_km=15.0):
    """
    Discovers nearby attractions from verified PostgreSQL records, or cached external
    hospital/hotel/ATM/transport POIs explicitly labelled with their provider source.
    """
    radius_km = max(1.0, min(float(radius_km), 80.0))

    if category_filter == 'attractions':
        qs = Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district', 'category')
        items = []
        for d in qs:
            dist = calculate_haversine_km(lat, lng, float(d.latitude), float(d.longitude))
            if dist <= radius_km and dist > 0.02:
                items.append({
                    'id': d.id,
                    'name': d.name,
                    'category': d.category.name,
                    'district': d.district.name,
                    'address': d.village_locality or d.district.name,
                    'lat': float(d.latitude),
                    'lng': float(d.longitude),
                    'distance_km': round(dist, 2),
                    'image_url': d.display_image_url,
                    'detail_url': d.get_absolute_url(),
                    'source_label': 'Kerala Smart Tourism (Verified DB)',
                    'is_db_verified': True,
                })
        items.sort(key=lambda x: x['distance_km'])
        return {'status': 'success', 'source': 'database', 'results': items[:15]}

    if category_filter in ('railway', 'bus_stands'):
        # First include verified TransportHub entries matching requested hub type
        hub_types = ['RAILWAY'] if category_filter == 'railway' else ['KSRTC_BUS', 'PRIVATE_BUS']
        hubs = TransportHub.objects.filter(
            hub_type__in=hub_types,
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
        ).select_related('district')
        db_hubs = []
        for h in hubs:
            dist = calculate_haversine_km(lat, lng, float(h.latitude), float(h.longitude))
            if dist <= max(radius_km, 45.0):
                db_hubs.append({
                    'name': h.name,
                    'address': f'{h.get_hub_type_display()}, {h.district.name}',
                    'lat': float(h.latitude),
                    'lng': float(h.longitude),
                    'distance_km': round(dist, 2),
                    'source_label': f'Verified Transport Hub ({h.source_name})',
                    'is_db_verified': True,
                })
        db_hubs.sort(key=lambda x: x['distance_km'])
        if db_hubs:
            return {'status': 'success', 'source': 'transport_hubs_db', 'results': db_hubs[:10]}

    spec = EXTERNAL_PLACE_TYPE_MAP.get(category_filter)
    if not spec:
        return {'status': 'error', 'message': 'Unsupported nearby place category.', 'results': []}

    google_type, osm_filter = spec
    raw_key = f'nearby_v1|{category_filter}|{lat:.3f}|{lng:.3f}|{int(radius_km)}'
    cache_key = hashlib.sha256(raw_key.encode('utf-8')).hexdigest()
    cached = MapApiCache.get_cached(cache_key)
    if cached:
        return cached

    results = None
    provider = 'external'
    if getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', ''):
        try:
            results = _query_google_places_nearby(lat, lng, google_type, radius_km * 1000)
            provider = 'google_places'
        except Exception:
            results = None

    if results is None:
        try:
            results = _query_overpass_nearby(lat, lng, osm_filter, radius_km * 1000)
            provider = 'osm_overpass'
        except Exception:
            results = []
            provider = 'unavailable'

    payload = {
        'status': 'success',
        'source': provider,
        'results': results[:12],
        'note': (
            'External provider results are informational only and not stored as verified Kerala tourism records.'
            if provider != 'unavailable'
            else 'External POI lookup temporarily unavailable; verified Kerala attractions remain active.'
        ),
    }
    ttl = getattr(settings, 'PLACES_CACHE_TTL_MINUTES', 720) if provider != 'unavailable' else 5
    MapApiCache.set_cached(cache_key, provider, 'nearby_places', payload, ttl_minutes=ttl)
    return payload


def geocode_india_location(query, state_name=''):
    """
    Search verified Indian Destinations, Cities, States/UTs, and Transport Hubs first;
    optionally fall back to cached Google Geocoding or Nominatim scoped to India.
    """
    from destinations.models import City, Destination, StateOrUT
    q = (query or '').strip()
    if len(q) < 2:
        return []

    out = []
    for c in City.objects.filter(name__icontains=q).select_related('state')[:4]:
        out.append({
            'label': f'{c.name}, {c.state.name}',
            'lat': float(c.latitude),
            'lng': float(c.longitude),
            'kind': 'city',
            'source_label': 'Verified India City Directory',
        })
    for d in Destination.objects.filter(
        Q(name__icontains=q) | Q(village_locality__icontains=q),
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
    ).select_related('district', 'state')[:4]:
        st_lbl = d.state.name if d.state_id else 'Kerala'
        out.append({
            'label': f'{d.name} ({d.district.name}, {st_lbl})',
            'lat': float(d.latitude),
            'lng': float(d.longitude),
            'kind': 'destination',
            'source_label': 'Verified Destination DB',
        })

    hub_hits = TransportHub.objects.filter(
        Q(name__icontains=q) | Q(district__name__icontains=q) | Q(code__iexact=q),
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
    ).select_related('district')[:4]

    for h in hub_hits:
        out.append({
            'label': f'{h.name} ({h.get_hub_type_display()}, {h.district.name})',
            'lat': float(h.latitude),
            'lng': float(h.longitude),
            'kind': 'transport_hub',
            'source_label': 'Verified Transport Hub',
        })

    scope_suffix = f'{state_name}, India' if state_name else 'India'
    cache_key = hashlib.sha256(f'geo_in_v2|{scope_suffix.lower()}|{q.lower()}'.encode('utf-8')).hexdigest()
    cached = MapApiCache.get_cached(cache_key)
    if cached and isinstance(cached.get('results'), list):
        return out + cached['results']

    ext = []
    server_key = getattr(settings, 'GOOGLE_MAPS_SERVER_KEY', '')
    if server_key:
        try:
            url = (
                'https://maps.googleapis.com/maps/api/geocode/json?'
                + urllib.parse.urlencode({'address': f'{q}, {scope_suffix}', 'key': server_key})
            )
            with urllib.request.urlopen(urllib.request.Request(url), timeout=4.0) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            for r in (data.get('results') or [])[:3]:
                loc = (r.get('geometry') or {}).get('location') or {}
                if 'lat' in loc and 'lng' in loc:
                    ext.append({
                        'label': r.get('formatted_address', q),
                        'lat': loc['lat'],
                        'lng': loc['lng'],
                        'kind': 'external_geocode',
                        'source_label': 'Google Geocoding',
                    })
        except Exception:
            pass
    else:
        try:
            nom_base = getattr(settings, 'NOMINATIM_BASE_URL', 'https://nominatim.openstreetmap.org')
            url = (
                f'{nom_base}/search?'
                + urllib.parse.urlencode({'q': f'{q}, {scope_suffix}', 'countrycodes': 'in', 'format': 'json', 'limit': 3})
            )
            req = urllib.request.Request(url, headers={'User-Agent': 'IndiaSmartTourism/3.0'})
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                rows = json.loads(resp.read().decode('utf-8'))
            for r in rows[:3]:
                ext.append({
                    'label': r.get('display_name', q),
                    'lat': float(r['lat']),
                    'lng': float(r['lon']),
                    'kind': 'external_geocode',
                    'source_label': 'OpenStreetMap Nominatim (External)',
                })
        except Exception:
            pass

    if ext:
        MapApiCache.set_cached(cache_key, 'geocode', 'geocode', {'results': ext}, ttl_minutes=720)
    return out + ext


def geocode_kerala_location(query):
    """Backwards-compatible alias delegating to India-aware location geocoding."""
    return geocode_india_location(query)
