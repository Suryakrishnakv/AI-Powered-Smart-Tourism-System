from django.db.models import Q
from django.utils import timezone
from .models import PortalAnnouncement, PortalSettings


def portal_context(request):
    """Provide portal settings, active ticker notices, and accessible language metadata to all templates."""
    settings_obj = PortalSettings.get_active()
    now = timezone.now()
    active_notices = list(
        PortalAnnouncement.objects.filter(
            is_active=True,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))
        .order_by('priority_order', '-published_at')[:10]
    )
    ticker_notices = [n for n in active_notices if n.show_in_ticker]
    panel_notices = [n for n in active_notices if n.show_in_notices_panel]

    return {
        'portal_settings': settings_obj,
        'portal_ticker_notices': ticker_notices,
        'portal_panel_notices': panel_notices,
        'portal_languages': [
            {'code': 'en', 'label': 'English', 'status': 'active'},
            {'code': 'hi', 'label': 'Hindi (हिन्दी)', 'status': 'planned'},
            {'code': 'ml', 'label': 'Malayalam (മലയാളം)', 'status': 'planned'},
            {'code': 'ta', 'label': 'Tamil (தமிழ்)', 'status': 'planned'},
            {'code': 'kn', 'label': 'Kannada (ಕನ್ನಡ)', 'status': 'planned'},
            {'code': 'te', 'label': 'Telugu (తెలుగు)', 'status': 'planned'},
            {'code': 'bn', 'label': 'Bengali (বাংলা)', 'status': 'planned'},
        ],
    }
