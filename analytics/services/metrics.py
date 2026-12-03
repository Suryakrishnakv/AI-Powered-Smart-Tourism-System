import datetime
from collections import defaultdict
from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from accommodations.models import Accommodation, AccommodationRoomType, AccommodationVerificationStatus
from analytics.models import AdminAuditLog, DestinationViewStat
from core.models import VerificationStatus
from destinations.models import (
    Category,
    Destination,
    DestinationReview,
    District,
    FavoriteDestination,
    SavedTrip,
    SavedTripStop,
    StateOrUT,
    TransportHub,
)
from recommendations.models import (
    ChatMessage,
    ChatSession,
    RecommendationHistory,
    TouristFeedback,
)
from safety.models import (
    DestinationSafetyNotice,
    EmergencyService,
    FestivalEvent,
    SOSAlert,
    SafetyVerificationStatus,
    TravelAlert,
    WeatherForecastCache,
)
from transport.models import TransportDataSource, TransportProvider

User = get_user_model()


def _parse_date(val):
    if not val:
        return None
    try:
        return datetime.date.fromisoformat(str(val).strip())
    except ValueError:
        return None


def get_executive_dashboard_metrics(date_from=None, date_to=None, district_slug='', category_slug='', state_slug=''):
    """
    Compute live, database-grounded metrics across all Kerala & All-India tourism modules.
    Strictly distinguishes static destination inventory from actual tourist visits/views/trips.
    """
    d_from = _parse_date(date_from)
    d_to = _parse_date(date_to)

    # 1. Users & Tourists (safe non-sensitive counts only)
    users_qs = User.objects.all()
    if d_from:
        users_qs = users_qs.filter(date_joined__date__gte=d_from)
    if d_to:
        users_qs = users_qs.filter(date_joined__date__lte=d_to)

    tourists_qs = users_qs.filter(is_staff=False, is_superuser=False)
    total_tourists = tourists_qs.count()
    active_tourists = tourists_qs.filter(is_active=True).count()
    inactive_tourists = tourists_qs.filter(is_active=False).count()
    staff_count = users_qs.filter(is_staff=True).count()

    # Monthly registration trend (based on date_joined in PostgreSQL)
    reg_monthly_raw = (
        tourists_qs.annotate(month=TruncMonth('date_joined'))
        .values('month')
        .annotate(count=Count('id'))
        .order_by('month')
    )
    monthly_registrations = [
        {'month': row['month'].strftime('%Y-%m'), 'label': row['month'].strftime('%b %Y'), 'count': row['count']}
        for row in reg_monthly_raw
        if row['month'] is not None
    ]

    # 2. Destinations Inventory & Verification Distribution
    dest_qs = Destination.objects.select_related('state', 'district__state', 'category')
    if state_slug:
        dest_qs = dest_qs.filter(Q(state__slug=state_slug) | Q(district__state__slug=state_slug))
    if district_slug:
        dest_qs = dest_qs.filter(district__slug=district_slug)
    if category_slug:
        dest_qs = dest_qs.filter(category__slug=category_slug)

    total_destinations = dest_qs.count()
    status_counts_raw = dict(
        dest_qs.values('verification_status').annotate(cnt=Count('id')).values_list('verification_status', 'cnt')
    )
    verified_destinations = status_counts_raw.get(VerificationStatus.VERIFIED, 0) + status_counts_raw.get(VerificationStatus.LIVE, 0)
    pending_destinations = status_counts_raw.get(VerificationStatus.PENDING, 0)
    expired_destinations = status_counts_raw.get(VerificationStatus.EXPIRED, 0)
    estimated_destinations = status_counts_raw.get(VerificationStatus.ESTIMATED, 0)

    verification_distribution = [
        {'status': code, 'label': label, 'count': status_counts_raw.get(code, 0)}
        for code, label in VerificationStatus.choices
    ]

    category_distribution = list(
        dest_qs.values('category__name', 'category__slug')
        .annotate(count=Count('id'))
        .order_by('-count', 'category__name')
    )

    # 3. Trips & Activity (genuine SavedTrip records)
    trips_qs = SavedTrip.objects.all()
    if d_from:
        trips_qs = trips_qs.filter(created_at__date__gte=d_from)
    if d_to:
        trips_qs = trips_qs.filter(created_at__date__lte=d_to)
    if state_slug:
        trips_qs = trips_qs.filter(stops__destination__state__slug=state_slug).distinct()
    if district_slug:
        trips_qs = trips_qs.filter(stops__destination__district__slug=district_slug).distinct()
    if category_slug:
        trips_qs = trips_qs.filter(stops__destination__category__slug=category_slug).distinct()

    total_trips = trips_qs.count()
    draft_trips = trips_qs.filter(trip_status=SavedTrip.TripStatus.DRAFT).count()
    upcoming_trips = trips_qs.filter(trip_status=SavedTrip.TripStatus.UPCOMING).count()
    completed_trips = trips_qs.filter(trip_status=SavedTrip.TripStatus.COMPLETED).count()

    trip_monthly_raw = (
        trips_qs.annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(count=Count('id'))
        .order_by('month')
    )
    monthly_trips = [
        {'month': row['month'].strftime('%Y-%m'), 'label': row['month'].strftime('%b %Y'), 'count': row['count']}
        for row in trip_monthly_raw
        if row['month'] is not None
    ]

    # 4. 14-District Analytics (explicit separation between Inventory & Tourist Activity)
    stops_qs = SavedTripStop.objects.select_related('destination__district', 'trip')
    favs_qs = FavoriteDestination.objects.select_related('destination__district')
    reviews_qs = DestinationReview.objects.filter(is_approved=True)
    if d_from:
        stops_qs = stops_qs.filter(trip__created_at__date__gte=d_from)
        favs_qs = favs_qs.filter(created_at__date__gte=d_from)
        reviews_qs = reviews_qs.filter(created_at__date__gte=d_from)
    if d_to:
        stops_qs = stops_qs.filter(trip__created_at__date__lte=d_to)
        favs_qs = favs_qs.filter(created_at__date__lte=d_to)
        reviews_qs = reviews_qs.filter(created_at__date__lte=d_to)
    if category_slug:
        stops_qs = stops_qs.filter(destination__category__slug=category_slug)
        favs_qs = favs_qs.filter(destination__category__slug=category_slug)
        reviews_qs = reviews_qs.filter(destination__category__slug=category_slug)

    stops_by_dist = dict(
        stops_qs.values('destination__district__slug').annotate(cnt=Count('id')).values_list('destination__district__slug', 'cnt')
    )
    favs_by_dist = dict(
        favs_qs.values('destination__district__slug').annotate(cnt=Count('id')).values_list('destination__district__slug', 'cnt')
    )
    reviews_by_dist = dict(
        reviews_qs.values('destination__district__slug').annotate(cnt=Count('id')).values_list('destination__district__slug', 'cnt')
    )
    views_by_dist = dict(
        DestinationViewStat.objects.values('destination__district__slug')
        .annotate(total_views=Sum('view_count'))
        .values_list('destination__district__slug', 'total_views')
    )
    hubs_by_dist = dict(
        TransportHub.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE])
        .values('district__slug')
        .annotate(cnt=Count('id'))
        .values_list('district__slug', 'cnt')
    )
    stays_by_dist = dict(
        Accommodation.objects.filter(verification_status=AccommodationVerificationStatus.VERIFIED)
        .values('district__slug')
        .annotate(cnt=Count('id'))
        .values_list('district__slug', 'cnt')
    )

    districts_qs = District.objects.select_related('state').all().order_by('name')
    if state_slug:
        districts_qs = districts_qs.filter(state__slug=state_slug)
    if district_slug:
        districts_qs = districts_qs.filter(slug=district_slug)

    dest_by_dist_all = dict(dest_qs.values('district__slug').annotate(cnt=Count('id')).values_list('district__slug', 'cnt'))
    dest_verified_by_dist = dict(
        dest_qs.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE])
        .values('district__slug')
        .annotate(cnt=Count('id'))
        .values_list('district__slug', 'cnt')
    )
    dest_pending_by_dist = dict(
        dest_qs.filter(verification_status=VerificationStatus.PENDING)
        .values('district__slug')
        .annotate(cnt=Count('id'))
        .values_list('district__slug', 'cnt')
    )

    district_analytics = []
    for dist in districts_qs:
        s_lug = dist.slug
        inv_cnt = dest_by_dist_all.get(s_lug, 0)
        ver_cnt = dest_verified_by_dist.get(s_lug, 0)
        pen_cnt = dest_pending_by_dist.get(s_lug, 0)
        trip_stops_cnt = stops_by_dist.get(s_lug, 0)
        fav_cnt = favs_by_dist.get(s_lug, 0)
        rev_cnt = reviews_by_dist.get(s_lug, 0)
        views_cnt = views_by_dist.get(s_lug, 0) or 0
        district_analytics.append({
            'district': dist.name,
            'slug': s_lug,
            'destinations_total': inv_cnt,
            'destinations_verified': ver_cnt,
            'destinations_pending': pen_cnt,
            'transport_hubs': hubs_by_dist.get(s_lug, 0),
            'verified_stays': stays_by_dist.get(s_lug, 0),
            'tracked_views': views_cnt,
            'favourites': fav_cnt,
            'trip_stops': trip_stops_cnt,
            'approved_reviews': rev_cnt,
            'actual_activity_total': views_cnt + fav_cnt + trip_stops_cnt + rev_cnt,
        })

    # 5. Most Viewed / Most Favourited / Popular Trip Destinations (strictly genuine DB data)
    viewed_qs = DestinationViewStat.objects.select_related('destination__district', 'destination__category').filter(view_count__gt=0)
    if district_slug:
        viewed_qs = viewed_qs.filter(destination__district__slug=district_slug)
    if category_slug:
        viewed_qs = viewed_qs.filter(destination__category__slug=category_slug)
    most_viewed = [
        {
            'name': v.destination.name,
            'district': v.destination.district.name,
            'category': v.destination.category.name,
            'view_count': v.view_count,
            'last_viewed_at': v.last_viewed_at.strftime('%Y-%m-%d %H:%M') if v.last_viewed_at else '',
        }
        for v in viewed_qs[:10]
    ]

    most_favourited = list(
        favs_qs.values('destination__name', 'destination__district__name', 'destination__category__name')
        .annotate(count=Count('id'))
        .order_by('-count', 'destination__name')[:10]
    )
    popular_trip_destinations = list(
        stops_qs.values('destination__name', 'destination__district__name', 'destination__category__name')
        .annotate(count=Count('id'))
        .order_by('-count', 'destination__name')[:10]
    )

    # 6. AI, Transport, Accommodations, Festivals, Weather & Emergency Totals
    ai_stats = {
        'recommendations_generated': RecommendationHistory.objects.count(),
        'chat_sessions': ChatSession.objects.count(),
        'chat_messages': ChatMessage.objects.count(),
        'feedback_count': TouristFeedback.objects.count(),
    }
    hub_breakdown = list(
        TransportHub.objects.values('hub_type').annotate(count=Count('id')).order_by('-count')
    )
    transport_stats = {
        'hubs_total': TransportHub.objects.count(),
        'hubs_verified': TransportHub.objects.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count(),
        'providers_total': TransportProvider.objects.count(),
        'sources_total': TransportDataSource.objects.count(),
        'hub_breakdown': hub_breakdown,
    }
    accommodation_stats = {
        'stays_total': Accommodation.objects.count(),
        'stays_verified': Accommodation.objects.filter(verification_status=AccommodationVerificationStatus.VERIFIED).count(),
        'stays_pending': Accommodation.objects.filter(verification_status=AccommodationVerificationStatus.PENDING).count(),
        'rooms_total': AccommodationRoomType.objects.count(),
    }
    now = timezone.now()
    active_alerts_count = TravelAlert.objects.filter(
        verification_status=SafetyVerificationStatus.VERIFIED,
        is_active=True,
    ).filter(Q(valid_until__isnull=True) | Q(valid_until__gte=now)).count()
    safety_stats = {
        'festivals_total': FestivalEvent.objects.count(),
        'festivals_confirmed': FestivalEvent.objects.filter(verification_status=SafetyVerificationStatus.VERIFIED, dates_confirmed=True).count(),
        'festivals_pending': FestivalEvent.objects.filter(verification_status=SafetyVerificationStatus.PENDING).count(),
        'weather_caches': WeatherForecastCache.objects.count(),
        'alerts_total': TravelAlert.objects.count(),
        'alerts_active': active_alerts_count,
        'emergency_verified': EmergencyService.objects.filter(verification_status=SafetyVerificationStatus.VERIFIED).count(),
        'sos_logs_total': SOSAlert.objects.count(),
        'safety_notices_verified': DestinationSafetyNotice.objects.filter(verification_status=SafetyVerificationStatus.VERIFIED).count(),
    }

    # 7. All-India States & UTs Analytics Summary
    states_qs = StateOrUT.objects.annotate(
        dest_cnt=Count('destinations', distinct=True),
        district_cnt=Count('districts', distinct=True),
        hub_cnt=Count('transport_hubs', distinct=True),
        stay_cnt=Count('accommodations', distinct=True),
    ).order_by('name')
    if state_slug:
        states_qs = states_qs.filter(slug=state_slug)

    state_analytics = [
        {
            'name': s.name,
            'slug': s.slug,
            'code': s.code,
            'region_type': s.region_type,
            'destinations_total': s.dest_cnt,
            'districts_total': s.district_cnt,
            'transport_hubs': s.hub_cnt,
            'accommodations': s.stay_cnt,
        }
        for s in states_qs
    ]

    return {
        'filters': {
            'date_from': d_from.isoformat() if d_from else '',
            'date_to': d_to.isoformat() if d_to else '',
            'state': state_slug,
            'district': district_slug,
            'category': category_slug,
        },
        'national': {
            'states_count': StateOrUT.objects.filter(region_type='STATE').count(),
            'uts_count': StateOrUT.objects.filter(region_type='UT').count(),
            'districts_count': District.objects.count(),
            'state_analytics': state_analytics,
        },
        'tourists': {
            'total': total_tourists,
            'active': active_tourists,
            'inactive': inactive_tourists,
            'staff': staff_count,
            'monthly_registrations': monthly_registrations,
        },
        'destinations': {
            'total': total_destinations,
            'verified': verified_destinations,
            'pending': pending_destinations,
            'expired': expired_destinations,
            'estimated': estimated_destinations,
            'verification_distribution': verification_distribution,
            'category_distribution': category_distribution,
        },
        'trips': {
            'total': total_trips,
            'draft': draft_trips,
            'upcoming': upcoming_trips,
            'completed': completed_trips,
            'monthly_trips': monthly_trips,
        },
        'district_analytics': district_analytics,
        'most_viewed': most_viewed,
        'most_favourited': most_favourited,
        'popular_trip_destinations': popular_trip_destinations,
        'ai': ai_stats,
        'transport': transport_stats,
        'accommodations': accommodation_stats,
        'safety': safety_stats,
        'recent_admin_audits': AdminAuditLog.objects.select_related('actor')[:15],
        'has_view_tracking_data': bool(most_viewed),
    }


def get_unified_admin_map_payload():
    """
    Verified coordinates payload across all Kerala modules for the Admin Management Map.
    Never fabricates heatmaps or synthetic locations.
    """
    destinations = [
        {
            'id': d.id,
            'name': d.name,
            'district': d.district.name,
            'district_slug': d.district.slug,
            'category': d.category.name,
            'category_slug': d.category.slug,
            'verification_status': d.verification_status,
            'lat': float(d.latitude),
            'lng': float(d.longitude),
            'locality': d.village_locality or '',
            'source_name': d.source_name,
            'detail_url': d.get_absolute_url(),
            'admin_edit_url': f'/admin/destinations/destination/{d.id}/change/',
        }
        for d in Destination.objects.select_related('district', 'category').all()
        if d.latitude is not None and d.longitude is not None
    ]

    stays = [
        {
            'id': s.id,
            'name': s.name,
            'district': s.district.name,
            'district_slug': s.district.slug,
            'category': s.category.name,
            'verification_status': s.verification_status,
            'lat': float(s.latitude),
            'lng': float(s.longitude),
            'admin_edit_url': f'/admin/accommodations/accommodation/{s.id}/change/',
            'detail_url': s.get_absolute_url(),
        }
        for s in Accommodation.objects.select_related('district', 'category').all()
        if s.latitude is not None and s.longitude is not None
    ]

    hubs = [
        {
            'id': h.id,
            'name': h.name,
            'district': h.district.name,
            'district_slug': h.district.slug,
            'hub_type': h.hub_type,
            'hub_type_label': h.get_hub_type_display(),
            'verification_status': h.verification_status,
            'lat': float(h.latitude),
            'lng': float(h.longitude),
            'admin_edit_url': f'/admin/destinations/transporthub/{h.id}/change/',
        }
        for h in TransportHub.objects.select_related('district').all()
        if h.latitude is not None and h.longitude is not None
    ]

    emergency = [
        {
            'id': e.id,
            'name': e.organization_name,
            'district': e.district.name if e.district else 'Kerala',
            'district_slug': e.district.slug if e.district else '',
            'category_label': e.get_category_display(),
            'phone_number': e.phone_number,
            'verification_status': e.verification_status,
            'lat': float(e.latitude),
            'lng': float(e.longitude),
            'admin_edit_url': f'/admin/safety/emergencyservice/{e.id}/change/',
        }
        for e in EmergencyService.objects.select_related('district').filter(latitude__isnull=False, longitude__isnull=False)
    ]

    festivals = [
        {
            'id': f.id,
            'name': f.name,
            'district': f.district.name,
            'district_slug': f.district.slug,
            'date_display': f.date_display,
            'verification_status': f.verification_status,
            'lat': float(f.latitude),
            'lng': float(f.longitude),
            'detail_url': f.get_absolute_url(),
            'admin_edit_url': f'/admin/safety/festivalevent/{f.id}/change/',
        }
        for f in FestivalEvent.objects.select_related('district').filter(latitude__isnull=False, longitude__isnull=False)
    ]

    return {
        'destinations': destinations,
        'accommodations': stays,
        'transport_hubs': hubs,
        'emergency_services': emergency,
        'festivals': festivals,
    }
