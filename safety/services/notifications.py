from django.conf import settings
from django.core.mail import send_mail

from safety.models import (
    FestivalEvent,
    SafetyVerificationStatus,
    TourismNotification,
    TouristNotificationPreference,
)
from safety.services.safety_engine import get_active_alerts


def get_or_create_notification_prefs(user):
    pref, _ = TouristNotificationPreference.objects.get_or_create(user=user)
    return pref


def dispatch_notification(user, category, title, message, action_url='', dedup_key=''):
    """Create a deduplicated in-app notification honoring user toggles; sends email only if configured."""
    if not user or not getattr(user, 'is_authenticated', False):
        return None

    pref = get_or_create_notification_prefs(user)
    if not pref.in_app_enabled:
        return None

    toggle_map = {
        TourismNotification.Category.WEATHER_WARNING: pref.notify_weather_warnings,
        TourismNotification.Category.TRAVEL_ADVISORY: pref.notify_travel_advisories,
        TourismNotification.Category.FESTIVAL: pref.notify_festivals,
        TourismNotification.Category.CLOSURE: pref.notify_closures,
        TourismNotification.Category.SCHEDULE_CHANGE: pref.notify_closures,
        TourismNotification.Category.TRIP_SAFETY: pref.notify_trip_safety,
    }
    if not toggle_map.get(category, True):
        return None

    if dedup_key and TourismNotification.objects.filter(user=user, dedup_key=dedup_key).exists():
        return None

    email_sent = False
    if pref.email_enabled and user.email and getattr(settings, 'EMAIL_HOST', ''):
        try:
            send_mail(
                subject=f'[Kerala Smart Tourism] {title}',
                message=message,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@keralatourism.local'),
                recipient_list=[user.email],
                fail_silently=True,
            )
            email_sent = True
        except Exception:
            email_sent = False

    return TourismNotification.objects.create(
        user=user,
        category=category,
        title=title[:200],
        message=message,
        action_url=action_url[:300],
        dedup_key=dedup_key[:160],
        email_sent=email_sent,
    )


def sync_user_smart_notifications(user):
    """Populate relevant deduplicated weather/travel alerts & verified upcoming festivals for an authenticated tourist."""
    if not user or not getattr(user, 'is_authenticated', False):
        return []

    created = []
    # 1. Active verified official alerts (non-promotional safety/travel only)
    for alert in get_active_alerts()[:5]:
        cat = (
            TourismNotification.Category.CLOSURE
            if alert.category in ('ROAD_CLOSURE', 'DESTINATION_CLOSURE')
            else TourismNotification.Category.WEATHER_WARNING
            if alert.category in ('HEAVY_RAIN', 'THUNDERSTORM', 'FLOOD', 'LANDSLIDE', 'CYCLONE', 'STRONG_WIND', 'COASTAL')
            else TourismNotification.Category.TRAVEL_ADVISORY
        )
        n = dispatch_notification(
            user=user,
            category=cat,
            title=alert.title,
            message=f'{alert.description} (Source: {alert.source_name})',
            action_url='/safety/alerts/',
            dedup_key=f'alert-{alert.id}',
        )
        if n:
            created.append(n)

    # 2. Confirmed active/upcoming festivals in current month
    from django.utils import timezone
    cur_month = timezone.now().month
    for fest in FestivalEvent.objects.filter(
        verification_status=SafetyVerificationStatus.VERIFIED, dates_confirmed=True
    )[:6]:
        if cur_month in (fest.active_months or []) or (fest.start_date and fest.start_date.month == cur_month):
            n = dispatch_notification(
                user=user,
                category=TourismNotification.Category.FESTIVAL,
                title=f'Festival Highlight: {fest.name}',
                message=f'{fest.district.name} — {fest.date_display}',
                action_url=fest.get_absolute_url(),
                dedup_key=f'fest-{fest.id}-{timezone.now().year}-{cur_month}',
            )
            if n:
                created.append(n)

    return created
