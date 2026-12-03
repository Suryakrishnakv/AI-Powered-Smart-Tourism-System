from decimal import Decimal
from django.contrib.auth import get_user_model
from django.db.models import Count, Sum

from destinations.models import Destination, StateOrUT
from destinations.services.routing import calculate_haversine_km
from passport.models import PassportBadge, PassportProfileSetting, TouristStamp, UserPassportBadge

User = get_user_model()

DEFAULT_BADGES = [
    ('FIRST_STAMP', 'First Footprint', 'Collected your first verified or self check-in destination stamp.', 'bi-geo-alt-fill', 'bg-success text-white', 25),
    ('KERALA_EXPLORER', 'Kerala Explorer', 'Collected stamps across at least 3 districts of Kerala.', 'bi-compass-fill', 'bg-success text-white', 100),
    ('MULTI_STATE_TRAVELLER', 'Multi-State Voyager', 'Collected destination stamps across 2 or more Indian States / UTs.', 'bi-globe-asia-australia', 'bg-primary text-white', 150),
    ('FIVE_STATES_CLUB', 'Pan-India Explorer', 'Visited and stamped destinations in 5 or more States / UTs of India.', 'bi-stars', 'bg-warning text-dark', 300),
    ('HERITAGE_TRAIL', 'Heritage & Culture Steward', 'Collected 3 or more stamps at Heritage Sites, Forts, Palaces or Museums.', 'bi-bank2', 'bg-info text-dark', 120),
    ('GPS_VERIFIED_PIONEER', 'GPS Verified Traveller', 'Earned at least 1 GPS-proximity verified check-in stamp.', 'bi-patch-check-fill', 'bg-danger text-white', 75),
]


def ensure_default_badges():
    badges = {}
    for code, name, desc, icon, color, pts in DEFAULT_BADGES:
        b, _ = PassportBadge.objects.get_or_create(
            code=code,
            defaults={'name': name, 'description': desc, 'icon': icon, 'color_class': color, 'points_bonus': pts},
        )
        badges[code] = b
    return badges


def record_destination_stamp(user, destination, lat=None, lng=None, visit_note=''):
    """
    Create or return TouristStamp for (user, destination).
    GPS check-in within 15 km is marked VERIFIED_GPS (+50 pts); otherwise SELF_CHECKIN (+25 pts).
    """
    existing = TouristStamp.objects.filter(user=user, destination=destination).first()
    if existing:
        evaluate_passport_badges(user)
        return existing, False

    mode = TouristStamp.VerificationMode.SELF_CHECKIN
    points = 25
    dist_dec = None

    if lat is not None and lng is not None:
        try:
            d_km = calculate_haversine_km(float(lat), float(lng), float(destination.latitude), float(destination.longitude))
            dist_dec = Decimal(f'{d_km:.2f}')
            if d_km <= 15.0:
                mode = TouristStamp.VerificationMode.VERIFIED_GPS
                points = 50
        except (TypeError, ValueError):
            dist_dec = None

    stamp = TouristStamp.objects.create(
        user=user,
        destination=destination,
        verification_mode=mode,
        points_earned=points,
        distance_from_site_km=dist_dec,
        visit_note=(visit_note or '').strip()[:255],
    )
    evaluate_passport_badges(user)
    return stamp, True


def evaluate_passport_badges(user):
    badges = ensure_default_badges()
    stamps = list(TouristStamp.objects.filter(user=user).select_related('state', 'district', 'destination__category'))
    if not stamps:
        return []

    earned_codes = {'FIRST_STAMP'}
    kl_districts = {s.district_id for s in stamps if s.state_id and s.state.code == 'KL' and s.district_id}
    if len(kl_districts) >= 3:
        earned_codes.add('KERALA_EXPLORER')

    distinct_states = {s.state_id for s in stamps if s.state_id}
    if len(distinct_states) >= 2:
        earned_codes.add('MULTI_STATE_TRAVELLER')
    if len(distinct_states) >= 5:
        earned_codes.add('FIVE_STATES_CLUB')

    heritage_cnt = sum(
        1 for s in stamps
        if s.destination.category.slug in ('heritage-sites', 'forts-and-palaces', 'historical-places-and-museums', 'cultural-destinations')
    )
    if heritage_cnt >= 3:
        earned_codes.add('HERITAGE_TRAIL')

    if any(s.verification_mode == TouristStamp.VerificationMode.VERIFIED_GPS for s in stamps):
        earned_codes.add('GPS_VERIFIED_PIONEER')

    newly_awarded = []
    for code in earned_codes:
        b = badges.get(code)
        if b:
            _, created = UserPassportBadge.objects.get_or_create(user=user, badge=b)
            if created:
                newly_awarded.append(b)
    return newly_awarded


def get_user_passport_summary(user):
    stamps = list(
        TouristStamp.objects.filter(user=user)
        .select_related('destination__district', 'destination__category', 'state', 'district')
        .order_by('-stamped_at')
    )
    user_badges = list(UserPassportBadge.objects.filter(user=user).select_related('badge'))

    visited_state_ids = {s.state_id for s in stamps if s.state_id and s.state.region_type == StateOrUT.RegionType.STATE}
    visited_ut_ids = {s.state_id for s in stamps if s.state_id and s.state.region_type == StateOrUT.RegionType.UT}
    visited_dist_ids = {s.district_id for s in stamps if s.district_id}
    verified_gps_count = sum(1 for s in stamps if s.verification_mode == TouristStamp.VerificationMode.VERIFIED_GPS)

    stamp_points = sum(s.points_earned for s in stamps)
    badge_points = sum(ub.badge.points_bonus for ub in user_badges)
    total_points = stamp_points + badge_points

    all_states_uts = list(StateOrUT.objects.all().order_by('region_type', 'name'))
    visited_all_ids = visited_state_ids | visited_ut_ids

    return {
        'stamps': stamps,
        'badges': user_badges,
        'all_badges': list(ensure_default_badges().values()),
        'earned_badge_codes': {ub.badge.code for ub in user_badges},
        'visited_states_count': len(visited_state_ids),
        'total_states_count': sum(1 for s in all_states_uts if s.region_type == StateOrUT.RegionType.STATE),
        'visited_uts_count': len(visited_ut_ids),
        'total_uts_count': sum(1 for s in all_states_uts if s.region_type == StateOrUT.RegionType.UT),
        'visited_districts_count': len(visited_dist_ids),
        'verified_gps_count': verified_gps_count,
        'total_stamps': len(stamps),
        'stamp_points': stamp_points,
        'badge_points': badge_points,
        'total_points': total_points,
        'state_checklist': [
            {'state': s, 'visited': s.id in visited_all_ids}
            for s in all_states_uts
        ],
    }


def get_national_leaderboard(limit=25):
    """Privacy-safe leaderboard displaying opted-in tourists only (zero PII/email/phone exposure)."""
    hidden_ids = set(
        PassportProfileSetting.objects.filter(show_on_leaderboard=False).values_list('user_id', flat=True)
    )
    alias_map = {
        ps.user_id: ps.public_alias
        for ps in PassportProfileSetting.objects.exclude(public_alias='')
    }

    rows = (
        TouristStamp.objects.exclude(user_id__in=hidden_ids)
        .values('user_id', 'user__username', 'user__first_name')
        .annotate(
            stamps_count=Count('id'),
            states_count=Count('state', distinct=True),
            districts_count=Count('district', distinct=True),
            stamp_points=Sum('points_earned'),
        )
    )
    badge_bonus_map = dict(
        UserPassportBadge.objects.values('user_id')
        .annotate(bonus=Sum('badge__points_bonus'))
        .values_list('user_id', 'bonus')
    )

    leaderboard = []
    for r in rows:
        uid = r['user_id']
        bonus = badge_bonus_map.get(uid) or 0
        total_pts = (r['stamp_points'] or 0) + bonus
        display_name = alias_map.get(uid) or (r['user__first_name'] or r['user__username'])
        leaderboard.append({
            'user_id': uid,
            'display_name': display_name,
            'stamps_count': r['stamps_count'],
            'states_count': r['states_count'],
            'districts_count': r['districts_count'],
            'total_points': total_pts,
        })
    leaderboard.sort(key=lambda x: (-x['total_points'], -x['states_count'], -x['stamps_count']))
    return leaderboard[:limit]
