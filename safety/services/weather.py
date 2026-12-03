import datetime
from decimal import Decimal
import json
import urllib.parse
import urllib.request

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from destinations.models import Destination, District, StateOrUT
from destinations.services.itinerary import INDIA_CITY_COORDS, KERALA_CITY_COORDS
from destinations.services.places import geocode_india_location, geocode_kerala_location
from safety.models import WeatherForecastCache, WeatherObservation


WEATHER_UNAVAILABLE_MSG = 'Weather information currently unavailable.'
FORECAST_DISCLAIMER = (
    'Weather data is sourced from Open-Meteo forecast models and is not a guarantee of actual conditions.'
)

# WMO Weather Interpretation Codes (Open-Meteo standard)
WMO_WEATHER_MAP = {
    0: ('Clear Sky', 'bi-sun-fill', False, True),
    1: ('Mainly Clear', 'bi-sun', False, True),
    2: ('Partly Cloudy', 'bi-cloud-sun-fill', False, True),
    3: ('Overcast', 'bi-clouds-fill', False, True),
    45: ('Fog / Mist', 'bi-cloud-fog2-fill', False, False),
    48: ('Depositing Rime Fog', 'bi-cloud-fog2', False, False),
    51: ('Light Drizzle', 'bi-cloud-drizzle', False, True),
    53: ('Moderate Drizzle', 'bi-cloud-drizzle-fill', False, False),
    55: ('Dense Drizzle', 'bi-cloud-drizzle-fill', True, False),
    61: ('Slight Rain', 'bi-cloud-rain', False, False),
    63: ('Moderate Rain', 'bi-cloud-rain-fill', True, False),
    65: ('Heavy Rain', 'bi-cloud-rain-heavy-fill', True, False),
    71: ('Light Snow', 'bi-snow', False, False),
    80: ('Slight Rain Showers', 'bi-cloud-rain', False, True),
    81: ('Moderate Rain Showers', 'bi-cloud-rain-fill', True, False),
    82: ('Violent Rain Showers', 'bi-cloud-rain-heavy-fill', True, False),
    95: ('Thunderstorm', 'bi-cloud-lightning-rain-fill', True, False),
    96: ('Thunderstorm with Slight Hail', 'bi-cloud-lightning-rain-fill', True, False),
    99: ('Thunderstorm with Heavy Hail', 'bi-cloud-lightning-rain-fill', True, False),
}


def decode_wmo_code(code):
    if code is None:
        return ('Condition Not Available', 'bi-cloud', False, False)
    return WMO_WEATHER_MAP.get(int(code), (f'Weather Code {code}', 'bi-cloud', False, True))


def resolve_weather_location(district_slug='', destination_id=None, lat=None, lng=None, query_text=''):
    """Resolve coordinates and metadata cleanly across Destination, District, GPS, city, or Nominatim."""
    if destination_id and str(destination_id).isdigit():
        dest = Destination.objects.filter(id=int(destination_id)).select_related('district').first()
        if dest:
            return {
                'lat': float(dest.latitude),
                'lng': float(dest.longitude),
                'location_name': f'{dest.name} ({dest.district.name})',
                'district': dest.district,
                'destination': dest,
            }

    if lat is not None and lng is not None:
        return {
            'lat': float(lat),
            'lng': float(lng),
            'location_name': f'Selected GPS ({float(lat):.4f}, {float(lng):.4f})',
            'district': None,
            'destination': None,
        }

    if district_slug:
        dist = District.objects.filter(slug=district_slug).first()
        if dist:
            return {
                'lat': float(dist.latitude),
                'lng': float(dist.longitude),
                'location_name': f'{dist.name} District',
                'district': dist,
                'destination': None,
            }

    q = (query_text or '').strip()
    if q:
        q_low = q.lower()
        dest_m = Destination.objects.filter(
            Q(name__icontains=q) | Q(village_locality__icontains=q)
        ).select_related('district').first()
        if dest_m:
            return {
                'lat': float(dest_m.latitude),
                'lng': float(dest_m.longitude),
                'location_name': f'{dest_m.name} ({dest_m.district.name})',
                'district': dest_m.district,
                'destination': dest_m,
            }
        if q_low in INDIA_CITY_COORDS:
            c = INDIA_CITY_COORDS[q_low]
            return {'lat': c[0], 'lng': c[1], 'location_name': q, 'district': None, 'destination': None}
        st_m = StateOrUT.objects.filter(Q(name__icontains=q) | Q(code__iexact=q)).first()
        if st_m and st_m.latitude is not None:
            return {'lat': float(st_m.latitude), 'lng': float(st_m.longitude), 'location_name': f'{st_m.name} ({st_m.capital})', 'district': None, 'destination': None}
        geo = geocode_india_location(q)
        if isinstance(geo, list) and geo:
            first_hit = geo[0]
            return {
                'lat': first_hit['lat'],
                'lng': first_hit['lng'],
                'location_name': first_hit.get('label', q),
                'district': None,
                'destination': None,
            }
        elif isinstance(geo, dict) and 'lat' in geo:
            return {
                'lat': geo['lat'],
                'lng': geo['lng'],
                'location_name': geo.get('label', q),
                'district': None,
                'destination': None,
            }

    ekm = District.objects.filter(slug='ernakulam').first()
    return {
        'lat': 9.9312,
        'lng': 76.2673,
        'location_name': 'Kochi (Ernakulam)',
        'district': ekm,
        'destination': None,
    }


def _fetch_open_meteo_json(lat, lng):
    base_url = getattr(settings, 'OPEN_METEO_BASE_URL', 'https://api.open-meteo.com/v1/forecast')
    params = urllib.parse.urlencode({
        'latitude': f'{lat:.4f}',
        'longitude': f'{lng:.4f}',
        'current': (
            'temperature_2m,apparent_temperature,relative_humidity_2m,'
            'precipitation,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m'
        ),
        'hourly': 'temperature_2m,precipitation_probability,precipitation,weather_code',
        'daily': (
            'weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,'
            'precipitation_sum,precipitation_probability_max'
        ),
        'forecast_days': 7,
        'timezone': 'Asia/Kolkata',
    })
    url = f'{base_url}?{params}'
    req = urllib.request.Request(url, headers={'User-Agent': 'KeralaSmartTourism/1.0'})
    with urllib.request.urlopen(req, timeout=6.0) as resp:
        if resp.status != 200:
            raise RuntimeError(f'Open-Meteo HTTP {resp.status}')
        return json.loads(resp.read().decode('utf-8'))


def _serialize_cache_entry(cache_obj, is_stale=False, stale_notice=''):
    payload = cache_obj.forecast_payload or {}
    label, icon, is_heavy, is_favourable = decode_wmo_code(cache_obj.weather_code)
    return {
        'available': True,
        'is_stale': is_stale,
        'stale_notice': stale_notice,
        'disclaimer': FORECAST_DISCLAIMER,
        'location_name': cache_obj.location_name,
        'latitude': float(cache_obj.latitude),
        'longitude': float(cache_obj.longitude),
        'current_temp_c': float(cache_obj.current_temp_c) if cache_obj.current_temp_c is not None else None,
        'apparent_temp_c': float(cache_obj.apparent_temp_c) if cache_obj.apparent_temp_c is not None else None,
        'humidity_pct': cache_obj.humidity_pct,
        'cloud_cover_pct': cache_obj.cloud_cover_pct,
        'wind_speed_kmh': float(cache_obj.wind_speed_kmh) if cache_obj.wind_speed_kmh is not None else None,
        'wind_direction_deg': cache_obj.wind_direction_deg,
        'precipitation_mm': float(cache_obj.precipitation_mm) if cache_obj.precipitation_mm is not None else None,
        'precipitation_prob_pct': cache_obj.precipitation_prob_pct,
        'weather_code': cache_obj.weather_code,
        'weather_label': cache_obj.weather_label or label,
        'weather_icon': icon,
        'is_heavy_rain_or_storm': is_heavy,
        'is_outdoor_favourable': is_favourable,
        'sunrise': cache_obj.sunrise_str,
        'sunset': cache_obj.sunset_str,
        'hourly': payload.get('hourly', []),
        'daily': payload.get('daily', []),
        'source_name': cache_obj.source_name,
        'source_url': cache_obj.source_url,
        'issued_at': cache_obj.issued_at.isoformat() if cache_obj.issued_at else None,
        'last_updated_at': cache_obj.fetched_at.isoformat() if cache_obj.fetched_at else None,
        'expires_at': cache_obj.expires_at.isoformat() if cache_obj.expires_at else None,
    }


def get_weather_for_location(lat, lng, location_name='Kerala', district=None, destination=None, force_refresh=False):
    """
    Fetch normalized live Open-Meteo weather with persistent cache + graceful stale/unavailable fallback.
    """
    loc_key = f'{float(lat):.2f},{float(lng):.2f}'
    now = timezone.now()
    cached = WeatherForecastCache.objects.filter(location_key=loc_key).first()

    if cached and not force_refresh and not cached.is_expired:
        return _serialize_cache_entry(cached, is_stale=False)

    try:
        raw = _fetch_open_meteo_json(float(lat), float(lng))
        curr = raw.get('current') or {}
        hourly_raw = raw.get('hourly') or {}
        daily_raw = raw.get('daily') or {}

        wcode = curr.get('weather_code')
        wlabel, _icon, _heavy, _fav = decode_wmo_code(wcode)

        # Build compact normalized hourly (next 24 entries) and daily (7 days)
        h_times = hourly_raw.get('time') or []
        hourly_list = []
        for idx, t in enumerate(h_times[:24]):
            hc = (hourly_raw.get('weather_code') or [None] * len(h_times))[idx]
            hl, hi, _, _ = decode_wmo_code(hc)
            hourly_list.append({
                'time': t,
                'temp_c': (hourly_raw.get('temperature_2m') or [None] * len(h_times))[idx],
                'precip_prob': (hourly_raw.get('precipitation_probability') or [None] * len(h_times))[idx],
                'precip_mm': (hourly_raw.get('precipitation') or [None] * len(h_times))[idx],
                'weather_label': hl,
                'weather_icon': hi,
            })

        d_times = daily_raw.get('time') or []
        daily_list = []
        for idx, d_str in enumerate(d_times[:7]):
            dc = (daily_raw.get('weather_code') or [None] * len(d_times))[idx]
            dl, di, dh, dfav = decode_wmo_code(dc)
            sr = (daily_raw.get('sunrise') or [''] * len(d_times))[idx]
            ss = (daily_raw.get('sunset') or [''] * len(d_times))[idx]
            daily_list.append({
                'date': d_str,
                'temp_max': (daily_raw.get('temperature_2m_max') or [None] * len(d_times))[idx],
                'temp_min': (daily_raw.get('temperature_2m_min') or [None] * len(d_times))[idx],
                'precip_sum': (daily_raw.get('precipitation_sum') or [None] * len(d_times))[idx],
                'precip_prob_max': (daily_raw.get('precipitation_probability_max') or [None] * len(d_times))[idx],
                'sunrise': sr.split('T')[-1] if 'T' in sr else sr,
                'sunset': ss.split('T')[-1] if 'T' in ss else ss,
                'weather_code': dc,
                'weather_label': dl,
                'weather_icon': di,
                'is_heavy_rain_or_storm': dh,
                'is_outdoor_favourable': dfav,
            })

        issued_dt = now
        if curr.get('time'):
            try:
                parsed = datetime.datetime.fromisoformat(str(curr['time']))
                if timezone.is_naive(parsed):
                    parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
                issued_dt = parsed
            except ValueError:
                issued_dt = now

        today_sr = daily_list[0]['sunrise'] if daily_list else ''
        today_ss = daily_list[0]['sunset'] if daily_list else ''
        today_prob = daily_list[0]['precip_prob_max'] if daily_list else None
        if hourly_list and hourly_list[0].get('precip_prob') is not None:
            today_prob = hourly_list[0]['precip_prob']

        ttl = int(getattr(settings, 'WEATHER_CACHE_TTL_MINUTES', 30))
        cache_obj, _ = WeatherForecastCache.objects.update_or_create(
            location_key=loc_key,
            defaults={
                'location_name': location_name[:200],
                'district': district,
                'destination': destination,
                'latitude': Decimal(f'{float(lat):.6f}'),
                'longitude': Decimal(f'{float(lng):.6f}'),
                'current_temp_c': Decimal(str(curr['temperature_2m'])) if curr.get('temperature_2m') is not None else None,
                'apparent_temp_c': Decimal(str(curr['apparent_temperature'])) if curr.get('apparent_temperature') is not None else None,
                'humidity_pct': int(curr['relative_humidity_2m']) if curr.get('relative_humidity_2m') is not None else None,
                'cloud_cover_pct': int(curr['cloud_cover']) if curr.get('cloud_cover') is not None else None,
                'wind_speed_kmh': Decimal(str(curr['wind_speed_10m'])) if curr.get('wind_speed_10m') is not None else None,
                'wind_direction_deg': int(curr['wind_direction_10m']) if curr.get('wind_direction_10m') is not None else None,
                'precipitation_mm': Decimal(str(curr['precipitation'])) if curr.get('precipitation') is not None else None,
                'precipitation_prob_pct': int(today_prob) if today_prob is not None else None,
                'weather_code': int(wcode) if wcode is not None else None,
                'weather_label': wlabel,
                'sunrise_str': today_sr,
                'sunset_str': today_ss,
                'forecast_payload': {'hourly': hourly_list, 'daily': daily_list},
                'issued_at': issued_dt,
                'fetched_at': now,
                'expires_at': now + datetime.timedelta(minutes=ttl),
                'last_error': '',
            },
        )
        WeatherObservation.objects.create(
            location_name=location_name[:200],
            district=district,
            destination=destination,
            latitude=Decimal(f'{float(lat):.6f}'),
            longitude=Decimal(f'{float(lng):.6f}'),
            temperature_c=cache_obj.current_temp_c,
            apparent_temp_c=cache_obj.apparent_temp_c,
            weather_code=cache_obj.weather_code,
            weather_label=wlabel,
            precipitation_mm=cache_obj.precipitation_mm,
            humidity_pct=cache_obj.humidity_pct,
            wind_speed_kmh=cache_obj.wind_speed_kmh,
            forecast_issued_at=issued_dt,
        )
        return _serialize_cache_entry(cache_obj, is_stale=False)

    except Exception as exc:
        if cached:
            cached.last_error = str(exc)[:250]
            cached.save(update_fields=['last_error'])
            return _serialize_cache_entry(
                cached,
                is_stale=True,
                stale_notice=(
                    f'Live weather API temporarily unreachable; showing last recorded forecast '
                    f'from {cached.fetched_at:%d %b %Y %H:%M}.'
                ),
            )
        return {
            'available': False,
            'is_stale': False,
            'message': WEATHER_UNAVAILABLE_MSG,
            'disclaimer': FORECAST_DISCLAIMER,
            'location_name': location_name,
            'latitude': float(lat),
            'longitude': float(lng),
            'error_detail': str(exc)[:180],
            'hourly': [],
            'daily': [],
        }


def check_weather_api_health():
    """Live diagnostic ping for the Admin Alert & Weather Dashboard."""
    try:
        res = _fetch_open_meteo_json(9.9312, 76.2673)
        ok = bool(res.get('current'))
        return {'status': 'Operational' if ok else 'Degraded', 'ok': ok, 'endpoint': getattr(settings, 'OPEN_METEO_BASE_URL', '')}
    except Exception as exc:
        return {'status': f'Unavailable ({type(exc).__name__})', 'ok': False, 'endpoint': getattr(settings, 'OPEN_METEO_BASE_URL', '')}
