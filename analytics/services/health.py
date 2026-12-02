import time
import django
from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from accommodations.models import Accommodation
from analytics.models import AdminAuditLog, SystemErrorSummary
from core.models import VerificationStatus
from destinations.models import Destination, MapApiCache, TransportHub
from safety.models import EmergencyService, FestivalEvent, TravelAlert, WeatherForecastCache


def get_system_health_status():
    """
    Collect safe database, cache, API freshness, and sanitized error summary metrics.
    Never exposes secret keys, passwords, API tokens, or environment variable secrets.
    """
    db_ok = False
    db_latency_ms = None
    db_engine = 'PostgreSQL'
    db_version_short = ''
    t0 = time.monotonic()
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
            db_latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
            db_ok = True
            cursor.execute('SELECT version()')
            raw_ver = cursor.fetchone()[0]
            db_version_short = str(raw_ver).split(' on ')[0][:60]
    except Exception:
        db_ok = False

    cache_ok = False
    try:
        cache.set('phase7_health_probe', 'ok', 15)
        cache_ok = cache.get('phase7_health_probe') == 'ok'
    except Exception:
        cache_ok = False

    latest_weather = WeatherForecastCache.objects.order_by('-fetched_at').first()
    latest_map_api = MapApiCache.objects.order_by('-created_at').first()
    latest_dest_ver = Destination.objects.filter(last_verified_date__isnull=False).order_by('-last_verified_date').first()
    latest_stay_ver = Accommodation.objects.filter(last_verified_date__isnull=False).order_by('-last_verified_date').first()
    latest_hub_ver = TransportHub.objects.filter(last_verified_date__isnull=False).order_by('-last_verified_date').first()

    now = timezone.now()
    freshness = [
        {
            'dataset': 'Tourist Destinations (PostgreSQL)',
            'records': Destination.objects.count(),
            'verified_count': Destination.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count(),
            'latest_verified': latest_dest_ver.last_verified_date.isoformat() if latest_dest_ver else 'Pending',
        },
        {
            'dataset': 'Kerala Accommodations',
            'records': Accommodation.objects.count(),
            'verified_count': Accommodation.objects.filter(verification_status='VERIFIED').count(),
            'latest_verified': latest_stay_ver.last_verified_date.isoformat() if latest_stay_ver else 'Pending',
        },
        {
            'dataset': 'Transport Hubs',
            'records': TransportHub.objects.count(),
            'verified_count': TransportHub.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count(),
            'latest_verified': latest_hub_ver.last_verified_date.isoformat() if latest_hub_ver else 'Pending',
        },
        {
            'dataset': 'Emergency Directory & Alerts',
            'records': EmergencyService.objects.count() + TravelAlert.objects.count() + FestivalEvent.objects.count(),
            'verified_count': EmergencyService.objects.filter(verification_status='VERIFIED').count(),
            'latest_verified': now.date().isoformat(),
        },
    ]

    api_integrations = [
        {
            'name': 'Open-Meteo Weather API',
            'status': 'Cached Fresh' if (latest_weather and latest_weather.expires_at > now) else ('Stale Cache' if latest_weather else 'Awaiting First Query'),
            'last_sync': latest_weather.fetched_at.strftime('%Y-%m-%d %H:%M') if latest_weather else 'Never',
            'notes': f'{WeatherForecastCache.objects.count()} location forecast cache entry(ies)',
        },
        {
            'name': 'OSRM Routing & Geocoding Cache',
            'status': 'Active Cache' if MapApiCache.objects.filter(expires_at__gt=now).exists() else 'Ready (On-Demand)',
            'last_sync': latest_map_api.created_at.strftime('%Y-%m-%d %H:%M') if latest_map_api else 'On-Demand',
            'notes': f'{MapApiCache.objects.count()} cached route/place entries',
        },
        {
            'name': 'PWA Offline Sync Engine',
            'status': 'Operational',
            'last_sync': now.strftime('%Y-%m-%d %H:%M'),
            'notes': 'Client IndexedDB + Server SavedTrip Sync API (/destinations/api/trip/sync/)',
        },
    ]

    return {
        'database': {
            'connected': db_ok,
            'engine': db_engine,
            'version': db_version_short,
            'latency_ms': db_latency_ms,
        },
        'application': {
            'status': 'Operational',
            'django_version': django.get_version(),
            'checked_at': now.strftime('%Y-%m-%d %H:%M:%S %Z'),
            'cache_ok': cache_ok,
        },
        'api_integrations': api_integrations,
        'freshness': freshness,
        'error_summaries': list(SystemErrorSummary.objects.all()[:15]),
        'recent_audits': list(AdminAuditLog.objects.select_related('actor')[:15]),
    }
