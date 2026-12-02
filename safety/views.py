import datetime
from decimal import Decimal, InvalidOperation
import json

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_http_methods

from accommodations.services.search import find_nearby_accommodations
from core.models import VerificationStatus
from destinations.models import Destination, District
from destinations.services.routing import calculate_haversine_km
from recommendations.models import MONTH_CHOICES
from safety.models import (
    DestinationSafetyNotice,
    EmergencyContact,
    EmergencyService,
    FestivalEvent,
    SOSAlert,
    SafetyVerificationHistory,
    SafetyVerificationStatus,
    TourismNotification,
    TravelAlert,
)
from safety.services.notifications import get_or_create_notification_prefs, sync_user_smart_notifications
from safety.services.safety_engine import (
    get_active_alerts,
    get_destination_safety_bundle,
    get_nearby_emergency_services,
    search_festivals,
    serialize_emergency_service,
)
from safety.services.weather import (
    check_weather_api_health,
    get_weather_for_location,
    resolve_weather_location,
)
from transport.services.connectivity import find_nearest_hubs_grouped


def _safe_float(val):
    try:
        return float(val) if str(val or '').strip() else None
    except (TypeError, ValueError):
        return None


def weather_dashboard_view(request):
    """Live Open-Meteo Kerala Weather Dashboard by GPS, District, Destination, or manual location."""
    dest_id = request.GET.get('destination_id', '').strip()
    district_slug = request.GET.get('district', '').strip()
    lat_val = _safe_float(request.GET.get('lat'))
    lng_val = _safe_float(request.GET.get('lng'))
    q = request.GET.get('q', '').strip()
    force_refresh = request.GET.get('refresh') == '1'

    loc = resolve_weather_location(
        district_slug=district_slug,
        destination_id=dest_id or None,
        lat=lat_val,
        lng=lng_val,
        query_text=q,
    )
    weather = get_weather_for_location(
        loc['lat'], loc['lng'],
        location_name=loc['location_name'],
        district=loc['district'],
        destination=loc['destination'],
        force_refresh=force_refresh,
    )
    alerts = get_active_alerts(district=loc['district'], destination=loc['destination'])

    return render(request, 'safety/weather_dashboard.html', {
        'weather': weather,
        'alerts': alerts,
        'districts': District.objects.all().order_by('name'),
        'destinations': Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district').order_by('district__name', 'name'),
        'selected_district': district_slug,
        'selected_dest_id': dest_id,
        'query': q,
    })


def travel_alerts_view(request):
    """Kerala Travel Alerts — active verified weather, coastal, forest, and closure alerts."""
    district_slug = request.GET.get('district', '').strip()
    category = request.GET.get('category', '').strip()
    severity = request.GET.get('severity', '').strip()

    alerts = get_active_alerts(district_slug=district_slug, category=category, severity=severity)
    return render(request, 'safety/travel_alerts.html', {
        'alerts': alerts,
        'districts': District.objects.all().order_by('name'),
        'category_choices': TravelAlert.AlertCategory.choices,
        'severity_choices': TravelAlert.Severity.choices,
        'selected_district': district_slug,
        'selected_category': category,
        'selected_severity': severity,
    })


def festivals_calendar_view(request):
    """Explore Kerala Festivals by district, month, date, category, cultural type, or nearby spot."""
    district_slug = request.GET.get('district', '').strip()
    month_raw = request.GET.get('month', '').strip()
    date_str = request.GET.get('date', '').strip()
    category = request.GET.get('category', '').strip()
    cultural_type = request.GET.get('cultural_type', '').strip()
    q = request.GET.get('q', '').strip()
    dest_id = request.GET.get('destination_id', '').strip()

    ref_lat, ref_lng = None, None
    if dest_id.isdigit():
        d_obj = Destination.objects.filter(id=int(dest_id)).first()
        if d_obj:
            ref_lat, ref_lng = float(d_obj.latitude), float(d_obj.longitude)

    month_int = int(month_raw) if month_raw.isdigit() and 1 <= int(month_raw) <= 12 else None
    festivals = search_festivals(
        district_slug=district_slug,
        month=month_int,
        date_str=date_str,
        category=category,
        cultural_type=cultural_type,
        query=q,
        ref_lat=ref_lat,
        ref_lng=ref_lng,
        include_pending=True,
    )

    return render(request, 'safety/festivals.html', {
        'festivals': festivals,
        'districts': District.objects.all().order_by('name'),
        'category_choices': FestivalEvent.EventCategory.choices,
        'month_choices': [m for m in MONTH_CHOICES if m[0] > 0],
        'destinations': Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district').order_by('district__name', 'name'),
        'filters': {
            'district': district_slug,
            'month': month_int,
            'date': date_str,
            'category': category,
            'cultural_type': cultural_type,
            'q': q,
            'destination_id': dest_id,
        },
    })


def festival_detail_view(request, slug):
    """Detailed verified festival view integrated with nearby attractions, stays, and transport hubs."""
    qs = FestivalEvent.objects.select_related('district', 'nearby_destination')
    if request.user.is_staff:
        event = get_object_or_404(qs, slug=slug)
    else:
        event = get_object_or_404(
            qs,
            slug=slug,
            verification_status__in=[SafetyVerificationStatus.VERIFIED, SafetyVerificationStatus.PENDING],
        )

    lat = float(event.latitude) if event.latitude is not None else float(event.district.latitude)
    lng = float(event.longitude) if event.longitude is not None else float(event.district.longitude)

    nearby_attractions = []
    for d in Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district', 'category'):
        dist_km = round(calculate_haversine_km(lat, lng, float(d.latitude), float(d.longitude)), 2)
        if dist_km <= 35.0:
            nearby_attractions.append({'name': d.name, 'category': d.category.name, 'distance_km': dist_km, 'detail_url': d.get_absolute_url()})
    nearby_attractions.sort(key=lambda x: x['distance_km'])

    nearby_stays = find_nearby_accommodations(lat, lng, limit=4, max_km=40.0, include_road=False)
    nearby_hubs = find_nearest_hubs_grouped(lat, lng, include_road=False, limit_per_type=2)

    return render(request, 'safety/festival_detail.html', {
        'event': event,
        'lat': lat,
        'lng': lng,
        'nearby_attractions': nearby_attractions[:6],
        'nearby_stays': nearby_stays,
        'nearby_hubs': nearby_hubs,
    })


def emergency_directory_view(request):
    """Kerala Verified Emergency Contact Directory & Nearby Emergency Services."""
    category = request.GET.get('category', '').strip()
    district_slug = request.GET.get('district', '').strip()
    dest_id = request.GET.get('destination_id', '').strip()
    lat_val = _safe_float(request.GET.get('lat'))
    lng_val = _safe_float(request.GET.get('lng'))

    ref_label = ''
    if dest_id.isdigit():
        d_obj = Destination.objects.filter(id=int(dest_id)).select_related('district').first()
        if d_obj:
            lat_val, lng_val = float(d_obj.latitude), float(d_obj.longitude)
            ref_label = f'{d_obj.name} ({d_obj.district.name})'
    elif lat_val is not None and lng_val is not None:
        ref_label = f'Selected GPS ({lat_val:.4f}, {lng_val:.4f})'

    services = get_nearby_emergency_services(
        lat=lat_val,
        lng=lng_val,
        category=category,
        district_slug=district_slug,
        limit=24,
        max_km=120.0,
        include_road=False,
    )

    return render(request, 'safety/emergency_directory.html', {
        'services': services,
        'districts': District.objects.all().order_by('name'),
        'category_choices': EmergencyService.ServiceCategory.choices,
        'destinations': Destination.objects.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        ).select_related('district').order_by('district__name', 'name'),
        'selected_category': category,
        'selected_district': district_slug,
        'selected_dest_id': dest_id,
        'ref_lat': lat_val,
        'ref_lng': lng_val,
        'ref_label': ref_label,
    })


def sos_assistance_view(request):
    """
    Emergency Assistance & SOS Assistant:
    - Captures GPS with explicit consent OR manual location fallback
    - Lets user pick verified Kerala helpline or personal EmergencyContact
    - Never sends/claims automatic external emergency dispatch
    """
    if request.method == 'POST' and request.POST.get('action') == 'add_contact':
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        EmergencyContact.objects.create(
            user=request.user,
            contact_name=request.POST.get('contact_name', '').strip(),
            relationship=request.POST.get('relationship', '').strip(),
            phone_number=request.POST.get('phone_number', '').strip(),
            is_primary=request.POST.get('is_primary') == 'on',
        )
        messages.success(request, 'Personal emergency contact saved securely to your profile.')
        return redirect('safety:sos')

    lat_val = _safe_float(request.GET.get('lat'))
    lng_val = _safe_float(request.GET.get('lng'))
    services = get_nearby_emergency_services(lat=lat_val, lng=lng_val, limit=8, max_km=80.0)
    personal_contacts = (
        list(EmergencyContact.objects.filter(user=request.user))
        if request.user.is_authenticated
        else []
    )
    my_sos_logs = (
        list(SOSAlert.objects.filter(user=request.user)[:10])
        if request.user.is_authenticated
        else []
    )

    return render(request, 'safety/sos.html', {
        'services': services,
        'personal_contacts': personal_contacts,
        'my_sos_logs': my_sos_logs,
        'districts': District.objects.all().order_by('name'),
        'prefill_lat': lat_val,
        'prefill_lng': lng_val,
    })


def destination_safety_view(request, destination_id):
    """Dedicated Destination Safety, Weather & Nearest Emergency Page."""
    dest = get_object_or_404(
        Destination.objects.select_related('district', 'category', 'operating_schedule', 'permit_detail'),
        id=destination_id,
    )
    bundle = get_destination_safety_bundle(dest)
    weather = get_weather_for_location(
        float(dest.latitude), float(dest.longitude),
        location_name=dest.name, district=dest.district, destination=dest,
    )
    return render(request, 'safety/destination_safety.html', {
        'destination': dest,
        'safety': bundle,
        'weather': weather,
    })


@login_required(login_url='accounts:login')
def notifications_view(request):
    """Smart Notifications inbox + configurable notification preference settings."""
    pref = get_or_create_notification_prefs(request.user)
    if request.method == 'POST':
        act = request.POST.get('action', '')
        if act == 'save_prefs':
            pref.notify_weather_warnings = request.POST.get('notify_weather_warnings') == 'on'
            pref.notify_travel_advisories = request.POST.get('notify_travel_advisories') == 'on'
            pref.notify_festivals = request.POST.get('notify_festivals') == 'on'
            pref.notify_closures = request.POST.get('notify_closures') == 'on'
            pref.notify_trip_safety = request.POST.get('notify_trip_safety') == 'on'
            pref.in_app_enabled = request.POST.get('in_app_enabled') == 'on'
            pref.email_enabled = request.POST.get('email_enabled') == 'on'
            pref.save()
            messages.success(request, 'Notification preferences updated.')
            return redirect('safety:notifications')
        if act == 'mark_all_read':
            TourismNotification.objects.filter(user=request.user, is_read=False).update(is_read=True)
            messages.info(request, 'Marked all notifications as read.')
            return redirect('safety:notifications')

    sync_user_smart_notifications(request.user)
    items = TourismNotification.objects.filter(user=request.user)[:30]
    return render(request, 'safety/notifications.html', {
        'pref': pref,
        'notifications': items,
        'unread_count': TourismNotification.objects.filter(user=request.user, is_read=False).count(),
    })


# ---------------- SECURE JSON API ENDPOINTS ----------------

@require_GET
def api_weather_current(request):
    loc = resolve_weather_location(
        district_slug=request.GET.get('district', '').strip(),
        destination_id=request.GET.get('destination_id') or None,
        lat=_safe_float(request.GET.get('lat')),
        lng=_safe_float(request.GET.get('lng')),
        query_text=request.GET.get('q', '').strip(),
    )
    data = get_weather_for_location(
        loc['lat'], loc['lng'], location_name=loc['location_name'],
        district=loc['district'], destination=loc['destination'],
        force_refresh=request.GET.get('refresh') == '1',
    )
    return JsonResponse({'status': 'success', 'weather': data})


@require_GET
def api_weather_destination(request, destination_id):
    dest = get_object_or_404(Destination.objects.select_related('district'), id=destination_id)
    data = get_weather_for_location(
        float(dest.latitude), float(dest.longitude),
        location_name=dest.name, district=dest.district, destination=dest,
    )
    return JsonResponse({'status': 'success', 'destination_id': dest.id, 'weather': data})


@require_GET
def api_weather_district(request, district_slug):
    dist = get_object_or_404(District, slug=district_slug)
    data = get_weather_for_location(
        float(dist.latitude), float(dist.longitude),
        location_name=f'{dist.name} District', district=dist,
    )
    return JsonResponse({'status': 'success', 'district': dist.name, 'weather': data})


@require_GET
def api_weather_forecast(request):
    return api_weather_current(request)


@require_GET
def api_travel_alerts(request):
    alerts = get_active_alerts(
        district_slug=request.GET.get('district', '').strip(),
        category=request.GET.get('category', '').strip(),
        severity=request.GET.get('severity', '').strip(),
    )
    return JsonResponse({
        'status': 'success',
        'count': len(alerts),
        'alerts': [
            {
                'id': a.id,
                'title': a.title,
                'category': a.category,
                'category_label': a.get_category_display(),
                'severity': a.severity,
                'severity_label': a.get_severity_display(),
                'district': a.affected_district.name if a.affected_district else 'Statewide / Multi-District',
                'area_description': a.area_description,
                'description': a.description,
                'issued_at': a.issued_at.isoformat(),
                'valid_until': a.valid_until.isoformat() if a.valid_until else None,
                'source_name': a.source_name,
                'source_url': a.source_url,
                'is_live_source_feed': a.is_live_source_feed,
            }
            for a in alerts
        ],
    })


@require_GET
def api_festivals_search(request):
    month_raw = request.GET.get('month', '').strip()
    month_int = int(month_raw) if month_raw.isdigit() and 1 <= int(month_raw) <= 12 else None
    include_pending = request.GET.get('include_pending', '1').lower() in ('1', 'true')
    items = search_festivals(
        district_slug=request.GET.get('district', '').strip(),
        month=month_int,
        date_str=request.GET.get('date', '').strip(),
        category=request.GET.get('category', '').strip(),
        cultural_type=request.GET.get('cultural_type', '').strip(),
        query=request.GET.get('q', '').strip(),
        ref_lat=_safe_float(request.GET.get('lat')),
        ref_lng=_safe_float(request.GET.get('lng')),
        include_pending=include_pending,
    )
    return JsonResponse({'status': 'success', 'count': len(items), 'festivals': items})


@require_GET
def api_festival_detail(request, slug):
    ev = get_object_or_404(
        FestivalEvent.objects.select_related('district'),
        slug=slug,
        verification_status__in=[SafetyVerificationStatus.VERIFIED, SafetyVerificationStatus.PENDING],
    )
    return JsonResponse({
        'status': 'success',
        'festival': {
            'id': ev.id,
            'name': ev.name,
            'district': ev.district.name,
            'location_name': ev.location_name,
            'category': ev.get_category_display(),
            'description': ev.description,
            'date_display': ev.date_display,
            'dates_confirmed': ev.dates_confirmed,
            'organizing_authority': ev.organizing_authority,
            'source_name': ev.source_name,
            'official_url': ev.official_url,
            'verification_status': ev.verification_status,
        },
    })


@require_GET
def api_emergency_nearby(request):
    dest_id = request.GET.get('destination_id', '').strip()
    include_road = request.GET.get('road', '').lower() in ('1', 'true')
    lat_val = _safe_float(request.GET.get('lat'))
    lng_val = _safe_float(request.GET.get('lng'))
    if dest_id.isdigit():
        dest = Destination.objects.filter(id=int(dest_id)).first()
        if not dest:
            return JsonResponse({'status': 'error', 'message': 'Destination not found.'}, status=404)
        lat_val, lng_val = float(dest.latitude), float(dest.longitude)
    if lat_val is None or lng_val is None:
        return JsonResponse({'status': 'error', 'message': 'Valid lat/lng or destination_id required.'}, status=400)

    services = get_nearby_emergency_services(
        lat=lat_val, lng=lng_val,
        category=request.GET.get('category', '').strip(),
        limit=12, max_km=100.0, include_road=include_road,
    )
    return JsonResponse({'status': 'success', 'count': len(services), 'services': services})


@require_GET
def api_emergency_directory(request):
    services = get_nearby_emergency_services(
        category=request.GET.get('category', '').strip(),
        district_slug=request.GET.get('district', '').strip(),
        limit=50,
    )
    return JsonResponse({'status': 'success', 'count': len(services), 'services': services})


@require_http_methods(['GET', 'POST'])
def api_sos_submit(request):
    """
    Authenticated owner-only SOS logger with simple rate limiting.
    Requires explicit user confirmation and NEVER claims automatic external emergency dispatch.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required to record private SOS events.'}, status=401)

    if request.method == 'GET':
        logs = [
            {
                'id': s.id,
                'location_source': s.location_source,
                'location_label': s.location_label,
                'location_link': s.location_link,
                'recipient_label': s.recipient_label,
                'emergency_message': s.emergency_message,
                'external_dispatch_claimed': s.external_dispatch_claimed,
                'created_at': s.created_at.isoformat(),
            }
            for s in SOSAlert.objects.filter(user=request.user)[:10]
        ]
        return JsonResponse({'status': 'success', 'sos_logs': logs})

    # Rate limit SOS logs cleanly (max 10 per 10 mins per user)
    rl_key = f'sos_rl_{request.user.id}'
    hits = cache.get(rl_key, 0)
    if hits >= 10:
        return JsonResponse({'status': 'error', 'message': 'Rate limit exceeded for SOS test logs.'}, status=429)
    cache.set(rl_key, hits + 1, 600)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    if not payload.get('user_confirmed'):
        return JsonResponse({'status': 'error', 'message': 'Explicit user confirmation is required before recording SOS.'}, status=400)

    lat_val = _safe_float(payload.get('latitude'))
    lng_val = _safe_float(payload.get('longitude'))
    consent = bool(payload.get('gps_consent_granted'))
    loc_label = str(payload.get('location_label', '')).strip()[:255]
    if not consent:
        lat_val = None
        lng_val = None
        loc_src = 'MANUAL'
        loc_link = ''
    elif lat_val is not None and lng_val is not None:
        loc_src = 'GPS'
        loc_link = f'https://www.openstreetmap.org/?mlat={lat_val:.6f}&mlon={lng_val:.6f}#map=16/{lat_val:.6f}/{lng_val:.6f}'
    else:
        loc_src = 'MANUAL'
        loc_link = ''

    if loc_src == 'MANUAL' and not loc_label:
        return JsonResponse({'status': 'error', 'message': 'Manual location description required when GPS is not provided.'}, status=400)

    recipient_label = str(payload.get('recipient_label', 'Emergency Helpline 112')).strip()[:200]
    recipient_phone = str(payload.get('recipient_phone', '112')).strip()[:80]
    custom_note = str(payload.get('emergency_message', '')).strip()
    tourist_name = request.user.get_full_name() or request.user.username
    loc_str = f'{lat_val:.6f}, {lng_val:.6f} ({loc_link})' if loc_src == 'GPS' else loc_label
    generated_msg = (
        f'EMERGENCY ASSISTANCE NEEDED — {tourist_name}. '
        f'Location ({loc_src}): {loc_str}. '
        f'Note: {custom_note or "Please contact immediately."} '
        f'Recorded at {timezone.now():%Y-%m-%d %H:%M %Z}.'
    )

    sos = SOSAlert.objects.create(
        user=request.user,
        latitude=Decimal(f'{lat_val:.6f}') if lat_val is not None else None,
        longitude=Decimal(f'{lng_val:.6f}') if lng_val is not None else None,
        location_source=loc_src,
        location_label=loc_label or (f'{lat_val:.6f}, {lng_val:.6f}' if lat_val is not None else ''),
        location_link=loc_link,
        gps_consent_granted=consent,
        recipient_label=recipient_label,
        recipient_phone=recipient_phone,
        emergency_message=generated_msg,
        user_confirmed=True,
        external_dispatch_claimed=False,
    )
    return JsonResponse({
        'status': 'success',
        'sos_id': sos.id,
        'generated_message': generated_msg,
        'location_link': loc_link,
        'external_dispatch_claimed': False,
        'notice': 'SOS event recorded locally for your sharing/reference. Direct emergency responders were NOT automatically contacted; call 112 / 100 / 108 in immediate danger.',
    })


@require_GET
def api_destination_safety(request, destination_id):
    dest = get_object_or_404(Destination, id=destination_id)
    bundle = get_destination_safety_bundle(dest)
    return JsonResponse({
        'status': 'success',
        'destination_id': dest.id,
        'is_temporarily_closed': bundle['is_temporarily_closed'],
        'closure_notice': bundle['closure_notice'],
        'safety_instructions': bundle['safety_instructions'],
        'active_alerts_count': len(bundle['active_alerts']),
        'notices': [
            {
                'title': n.title,
                'terrain': n.get_terrain_type_display(),
                'instructions': n.safety_instructions,
                'requires_guide': n.requires_authorized_guide,
                'source_name': n.source_name,
            }
            for n in bundle['notices']
        ],
        'nearest_emergency': bundle['nearest_emergency'],
    })


@require_http_methods(['GET', 'POST'])
def api_notifications(request):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    if request.method == 'POST':
        TourismNotification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return JsonResponse({'status': 'success', 'unread_count': 0})

    sync_user_smart_notifications(request.user)
    items = [
        {
            'id': n.id,
            'category': n.get_category_display(),
            'title': n.title,
            'message': n.message,
            'action_url': n.action_url,
            'is_read': n.is_read,
            'created_at': n.created_at.isoformat(),
        }
        for n in TourismNotification.objects.filter(user=request.user)[:20]
    ]
    return JsonResponse({'status': 'success', 'count': len(items), 'notifications': items})


# ---------------- ADMIN ALERT, FESTIVAL, EMERGENCY & SAFETY CONSOLE ----------------

@staff_member_required
def admin_safety_manager_view(request):
    """Staff-only Weather Monitor, Travel Alerts, Festival Calendar, Emergency Directory & Safety Notices console."""
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()

        if action == 'create_alert':
            dist_id = request.POST.get('district_id', '').strip()
            days_valid = int(request.POST.get('valid_days', 7) or 7)
            al = TravelAlert.objects.create(
                title=request.POST.get('title', '').strip(),
                category=request.POST.get('category', TravelAlert.AlertCategory.HEAVY_RAIN),
                severity=request.POST.get('severity', TravelAlert.Severity.ADVISORY),
                affected_district_id=int(dist_id) if dist_id.isdigit() else None,
                area_description=request.POST.get('area_description', '').strip(),
                description=request.POST.get('description', '').strip(),
                valid_until=timezone.now() + datetime.timedelta(days=max(1, days_valid)),
                source_name=request.POST.get('source_name', 'IMD / KSDMA Official').strip(),
                source_url=request.POST.get('source_url', '').strip(),
                verification_status=request.POST.get('verification_status', SafetyVerificationStatus.VERIFIED),
                verified_by=request.user,
            )
            SafetyVerificationHistory.objects.create(
                entity_type='ALERT', entity_id=al.id, entity_label=al.title,
                changed_by=request.user, old_status='', new_status=al.verification_status,
                change_summary=f'Published alert ({al.severity})', source_reference=al.source_url or al.source_name,
            )
            messages.success(request, f'Added TravelAlert "{al.title}".')
            return redirect('safety:admin_manager')

        if action == 'expire_alert':
            al = get_object_or_404(TravelAlert, id=request.POST.get('alert_id'))
            old = al.verification_status
            al.verification_status = SafetyVerificationStatus.EXPIRED
            al.is_active = False
            al.save(update_fields=['verification_status', 'is_active', 'updated_at'])
            SafetyVerificationHistory.objects.create(
                entity_type='ALERT', entity_id=al.id, entity_label=al.title,
                changed_by=request.user, old_status=old, new_status=al.verification_status,
                change_summary='Marked travel alert expired', source_reference=al.source_name,
            )
            messages.info(request, f'Expired alert "{al.title}".')
            return redirect('safety:admin_manager')

        if action == 'create_festival':
            dist = get_object_or_404(District, id=request.POST.get('district_id'))
            name = request.POST.get('name', '').strip()
            s_raw = request.POST.get('start_date', '').strip()
            e_raw = request.POST.get('end_date', '').strip()
            s_date = datetime.date.fromisoformat(s_raw) if s_raw else None
            e_date = datetime.date.fromisoformat(e_raw) if e_raw else None
            ev, _ = FestivalEvent.objects.update_or_create(
                name=name, district=dist,
                defaults={
                    'slug': slugify(f'{name}-{dist.slug}')[:220],
                    'location_name': request.POST.get('location_name', dist.name).strip(),
                    'category': request.POST.get('category', FestivalEvent.EventCategory.CULTURAL if hasattr(FestivalEvent.EventCategory, 'CULTURAL') else FestivalEvent.EventCategory.HARVEST_CULTURAL),
                    'description': request.POST.get('description', '').strip() or f'Verified event in {dist.name}.',
                    'start_date': s_date,
                    'end_date': e_date,
                    'dates_confirmed': bool(s_date and request.POST.get('dates_confirmed') == 'on'),
                    'organizing_authority': request.POST.get('organizing_authority', 'Kerala Tourism / Organizer').strip(),
                    'source_name': request.POST.get('source_name', 'Kerala Tourism Official').strip(),
                    'official_url': request.POST.get('official_url', '').strip(),
                    'verification_status': request.POST.get('verification_status', SafetyVerificationStatus.PENDING),
                    'last_verified_date': timezone.now().date(),
                    'verified_by': request.user,
                },
            )
            SafetyVerificationHistory.objects.create(
                entity_type='FESTIVAL', entity_id=ev.id, entity_label=ev.name,
                changed_by=request.user, old_status='', new_status=ev.verification_status,
                change_summary='Added/updated festival schedule', source_reference=ev.official_url or ev.source_name,
            )
            messages.success(request, f'Saved festival "{ev.name}".')
            return redirect('safety:admin_manager')

        if action == 'update_emergency':
            svc = get_object_or_404(EmergencyService, id=request.POST.get('service_id'))
            old = svc.verification_status
            svc.phone_number = request.POST.get('phone_number', svc.phone_number).strip()
            svc.verification_status = request.POST.get('verification_status', svc.verification_status)
            svc.source_name = request.POST.get('source_name', svc.source_name).strip()
            svc.last_verified_date = timezone.now().date()
            svc.verified_by = request.user
            svc.save()
            SafetyVerificationHistory.objects.create(
                entity_type='EMERGENCY', entity_id=svc.id, entity_label=svc.organization_name,
                changed_by=request.user, old_status=old, new_status=svc.verification_status,
                change_summary=f'Updated emergency phone ({svc.phone_number}) / status', source_reference=svc.source_url or svc.source_name,
            )
            messages.success(request, f'Updated emergency facility "{svc.organization_name}".')
            return redirect('safety:admin_manager')

        if action == 'create_safety_notice':
            dest_id = request.POST.get('destination_id', '').strip()
            n = DestinationSafetyNotice.objects.create(
                destination_id=int(dest_id) if dest_id.isdigit() else None,
                terrain_type=request.POST.get('terrain_type', DestinationSafetyNotice.TerrainType.GENERAL if hasattr(DestinationSafetyNotice.TerrainType, 'GENERAL') else DestinationSafetyNotice.TerrainType.HILL_STATION),
                title=request.POST.get('title', '').strip(),
                safety_instructions=request.POST.get('safety_instructions', '').strip(),
                requires_authorized_guide=request.POST.get('requires_guide') == 'on',
                authority_name=request.POST.get('authority_name', 'Kerala Forest / DTPC').strip(),
                source_name=request.POST.get('source_name', 'Official Authority').strip(),
                source_url=request.POST.get('source_url', '').strip(),
                verification_status=request.POST.get('verification_status', SafetyVerificationStatus.VERIFIED),
                last_verified_date=timezone.now().date(),
                verified_by=request.user,
            )
            SafetyVerificationHistory.objects.create(
                entity_type='SAFETY_NOTICE', entity_id=n.id, entity_label=n.title,
                changed_by=request.user, old_status='', new_status=n.verification_status,
                change_summary='Published safety notice', source_reference=n.source_url or n.source_name,
            )
            messages.success(request, f'Saved safety notice "{n.title}".')
            return redirect('safety:admin_manager')

    weather_health = check_weather_api_health() if request.GET.get('ping_weather') == '1' else {'status': 'Click Ping API to test Open-Meteo live', 'ok': True}
    return render(request, 'safety/admin_manager.html', {
        'weather_health': weather_health,
        'alerts': TravelAlert.objects.select_related('affected_district').all()[:30],
        'festivals': FestivalEvent.objects.select_related('district').all()[:30],
        'emergency_services': EmergencyService.objects.select_related('district').all()[:35],
        'safety_notices': DestinationSafetyNotice.objects.select_related('destination').all()[:25],
        'audit_logs': SafetyVerificationHistory.objects.select_related('changed_by')[:25],
        'districts': District.objects.all().order_by('name'),
        'destinations': Destination.objects.filter(verification_status=VerificationStatus.VERIFIED).order_by('name'),
        'alert_categories': TravelAlert.AlertCategory.choices,
        'alert_severities': TravelAlert.Severity.choices,
        'festival_categories': FestivalEvent.EventCategory.choices,
        'terrain_choices': DestinationSafetyNotice.TerrainType.choices,
        'status_choices': SafetyVerificationStatus.choices,
    })
