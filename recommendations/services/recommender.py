import datetime
import hashlib
import json
import re
from decimal import Decimal
from django.conf import settings
from django.core.cache import cache
from django.db.models import Avg, Count, Q
from core.models import VerificationStatus
from destinations.models import (
    Destination,
    DestinationEntryFee,
    FavoriteDestination,
    TransportHub,
)
from destinations.services.itinerary import INDIA_CITY_COORDS, KERALA_CITY_COORDS
from destinations.services.routing import calculate_haversine_km
from recommendations.models import (
    PREFERENCE_CATEGORY_CHOICES,
    RecommendationConfig,
    RecommendationHistory,
    TouristFeedback,
    TouristPreference,
)

# Maps all 12 Phase 3 interest categories to existing 8 DB Category slugs and verified keyword signals
INTEREST_MAPPING = {
    'hill-stations': {
        'label': 'Hill Stations',
        'category_slugs': ['hill-stations-and-nature'],
        'keywords': ['hill', 'peak', 'mist', 'tea', 'valley', 'viewpoint', 'mountain', 'munnar', 'wayanad'],
    },
    'beaches': {
        'label': 'Beaches',
        'category_slugs': ['beaches-and-coastal'],
        'keywords': ['beach', 'coast', 'lighthouse', 'cliff', 'sea', 'arabian sea', 'drive-in'],
    },
    'waterfalls': {
        'label': 'Waterfalls',
        'category_slugs': ['waterfalls'],
        'keywords': ['waterfall', 'falls', 'cascade', 'stream'],
    },
    'backwaters': {
        'label': 'Backwaters',
        'category_slugs': ['dams-lakes-and-backwaters'],
        'keywords': ['backwater', 'kayal', 'houseboat', 'lake', 'lagoon', 'estuary', 'canal', 'boating'],
    },
    'wildlife-forests': {
        'label': 'Wildlife and Forests',
        'category_slugs': ['wildlife-and-ecotourism'],
        'keywords': ['wildlife', 'sanctuary', 'national park', 'tiger reserve', 'bird', 'forest', 'elephant'],
    },
    'adventure-tourism': {
        'label': 'Adventure Tourism',
        'category_slugs': ['hill-stations-and-nature', 'wildlife-and-ecotourism'],
        'keywords': ['trek', 'rafting', 'kayak', 'boating', 'safari', 'zipline', 'off-road', 'camp', 'coracle'],
    },
    'historical-places': {
        'label': 'Historical Places',
        'category_slugs': ['historical-places-and-museums'],
        'keywords': ['fort', 'palace', 'museum', 'archaeological', 'monument', 'asi', 'memorial'],
    },
    'cultural-heritage': {
        'label': 'Cultural and Heritage Sites',
        'category_slugs': ['parks-culture-and-entertainment', 'historical-places-and-museums'],
        'keywords': ['heritage', 'culture', 'theyyam', 'kathakali', 'folklore', 'art', 'pottery', 'handloom', 'museum'],
    },
    'religious-spiritual': {
        'label': 'Religious and Spiritual Places',
        'category_slugs': ['temples-and-religious'],
        'keywords': ['temple', 'church', 'mosque', 'masjid', 'basilica', 'shrine', 'pilgrimage', 'synagogue'],
    },
    'nature-photography': {
        'label': 'Nature and Photography',
        'category_slugs': ['hill-stations-and-nature', 'waterfalls', 'dams-lakes-and-backwaters', 'beaches-and-coastal'],
        'keywords': ['scenic', 'viewpoint', 'sunrise', 'sunset', 'photography', 'mist', 'pine', 'garden'],
    },
    'eco-tourism': {
        'label': 'Eco-Tourism',
        'category_slugs': ['wildlife-and-ecotourism'],
        'keywords': ['eco-tourism', 'ecotourism', 'mangrove', 'biosphere', 'vss', 'kfdc', 'sacred grove', 'kavu'],
    },
    'village-tourism': {
        'label': 'Village Tourism',
        'category_slugs': ['dams-lakes-and-backwaters', 'parks-culture-and-entertainment'],
        'keywords': ['village', 'island', 'coir', 'pottery', 'panchayat', 'hamlet', 'kumbalanghi', 'munroe'],
    },
}

MONTH_NAME_INDEX = {
    'jan': 1, 'january': 1, 'feb': 2, 'february': 2, 'mar': 3, 'march': 3,
    'apr': 4, 'april': 4, 'may': 5, 'jun': 6, 'june': 6,
    'jul': 7, 'july': 7, 'aug': 8, 'august': 8, 'sep': 9, 'sept': 9, 'september': 9,
    'oct': 10, 'october': 10, 'nov': 11, 'november': 11, 'dec': 12, 'december': 12,
}

SEASON_MONTHS = {
    'WINTER': {10, 11, 12, 1, 2},
    'SUMMER': {3, 4, 5},
    'MONSOON': {6, 7, 8},
    'POST_MONSOON': {9, 10, 11},
}

STEP_FREE_KEYWORDS = ('wheelchair', 'step-free', 'ramp', 'paved', 'level', 'gentle', 'flat', 'promenade', 'elevator', 'accessible')
DIFFICULT_TERRAIN_KEYWORDS = ('steep', '4x4', 'trek', 'boulder', 'slick', 'rough', 'stairs', 'steps', 'cliff descent')


def parse_season_months(best_time_text):
    """Parse verified best_time_to_visit text into a set of month ints (1..12) or empty if unknown."""
    raw = (best_time_text or '').strip().lower()
    if not raw:
        return set()
    if any(k in raw for k in ('year-round', 'throughout the year', 'all year', 'all seasons', '12 months')):
        return set(range(1, 13))

    tokens = re.findall(r'[a-z]+', raw)
    found_months = [MONTH_NAME_INDEX[t] for t in tokens if t in MONTH_NAME_INDEX]
    if len(found_months) >= 2 and any(sep in raw for sep in ('to', '-', '–', '—')):
        m_start, m_end = found_months[0], found_months[1]
        months = set()
        cur = m_start
        for _ in range(12):
            months.add(cur)
            if cur == m_end:
                break
            cur = 1 if cur == 12 else cur + 1
        return months
    if found_months:
        return set(found_months)
    if 'monsoon' in raw:
        return {6, 7, 8, 9}
    if 'winter' in raw:
        return {11, 12, 1, 2}
    if 'summer' in raw:
        return {3, 4, 5}
    return set()


def resolve_preference_origin(pref=None, override_lat=None, override_lng=None, override_name=None, user=None):
    """Resolve tourist origin coordinates safely from override, preference, profile, or Kochi default."""
    if override_lat is not None and override_lng is not None:
        return float(override_lat), float(override_lng), override_name or 'Current Location'

    if pref is not None:
        if pref.starting_location_mode == TouristPreference.StartLocationMode.HUB and pref.starting_hub_id:
            hub = pref.starting_hub
            return float(hub.latitude), float(hub.longitude), hub.name
        if pref.starting_latitude is not None and pref.starting_longitude is not None:
            return float(pref.starting_latitude), float(pref.starting_longitude), pref.starting_location_name or 'Selected Location'
        name_key = (pref.starting_location_name or '').strip().lower()
        for label, coords in INDIA_CITY_COORDS.items():
            if label in name_key:
                return coords[0], coords[1], pref.starting_location_name

    target_user = pref.user if pref is not None else user
    if target_user is not None and getattr(target_user, 'is_authenticated', False):
        profile = getattr(target_user, 'tourist_profile', None)
        if profile and profile.latitude is not None and profile.longitude is not None:
            return float(profile.latitude), float(profile.longitude), profile.location_address or profile.district or 'Saved Profile GPS'
        if profile and profile.district:
            d_key = profile.district.lower()
            for label, coords in INDIA_CITY_COORDS.items():
                if label in d_key:
                    return coords[0], coords[1], profile.district

    return 9.9312, 76.2673, 'Kochi (Default India/Kerala Hub)'


class RecommendationService:
    """
    Configurable, deterministic, database-grounded hybrid Kerala destination recommender.
    Combines content/interest matching, geographic distance, entry-fee budget fit, verified season fit,
    accessibility fit, approved reviews, and private tourist feedback.
    """

    @staticmethod
    def _evaluate_destination(dest, origin_lat, origin_lng, params, cfg, feedback_map, fav_ids):
        reasons = []
        breakdown = {}

        if dest.latitude is not None and dest.longitude is not None:
            dist_km = round(calculate_haversine_km(origin_lat, origin_lng, float(dest.latitude), float(dest.longitude)), 1)
        else:
            dist_km = 999.0
        max_km = params.get('max_distance_km')

        # 1. Interest & Category Fit
        selected_interests = params.get('preferred_categories') or []
        cat_slug = dest.category.slug if dest.category_id else ''
        text_blob = f"{dest.name} {dest.short_description} {dest.detailed_description} {dest.available_activities}".lower()

        interest_hits = []
        cat_match_count = 0
        for int_slug in selected_interests:
            spec = INTEREST_MAPPING.get(int_slug)
            if not spec:
                continue
            cat_hit = cat_slug in spec['category_slugs']
            kw_hit = any(kw in text_blob for kw in spec['keywords'])
            if cat_hit:
                cat_match_count += 1
            if cat_hit or kw_hit:
                interest_hits.append(spec['label'])

        if selected_interests:
            interest_ratio = len(interest_hits) / len(selected_interests)
            cat_ratio = min(1.0, cat_match_count / len(selected_interests))
            interest_score = round(cfg.weight_interest * interest_ratio, 2)
            category_score = round(cfg.weight_category * cat_ratio, 2)
            if interest_hits:
                reasons.append(f"Matches your interest in {', '.join(interest_hits[:2])}")
        else:
            interest_score = round(cfg.weight_interest * 0.4, 2)
            category_score = round(cfg.weight_category * 0.4, 2)

        breakdown['interest'] = interest_score
        breakdown['category'] = category_score

        # 2. Distance Score
        ref_horizon = float(max_km or 250.0)
        if dist_km <= 25:
            dist_factor = 1.0
        elif dist_km <= ref_horizon:
            dist_factor = max(0.15, 1.0 - (dist_km / (ref_horizon * 1.15)))
        else:
            dist_factor = 0.05
        distance_score = round(cfg.weight_distance * dist_factor, 2)
        breakdown['distance'] = distance_score
        if dist_km <= 50:
            reasons.append(f"Near starting point ({dist_km} km)")

        # 3. Budget Fit (uses verified/estimated DestinationEntryFee without inventing missing fees)
        budget_inr = float(params.get('budget_inr') or 10000.0)
        days = max(1, int(params.get('duration_days') or 2))
        per_stop_entry_cap = max(50.0, (budget_inr / days) * 0.25)

        fee_obj = getattr(dest, 'fee_detail', None)
        adult_fee = float(fee_obj.adult_fee) if (fee_obj and fee_obj.adult_fee is not None) else None
        fee_status = fee_obj.fee_status if fee_obj else 'UNKNOWN'
        if adult_fee is None:
            budget_factor = 0.55
            fee_display = dest.entry_fee or 'Information not available'
            fee_label = 'Information not available'
        elif adult_fee == 0.0:
            budget_factor = 1.0
            fee_display = dest.entry_fee or 'Free Entry'
            fee_label = 'Confirmed Free' if fee_status == 'CONFIRMED' else 'Estimated Free'
            reasons.append('Zero entry fee (budget friendly)')
        elif adult_fee <= per_stop_entry_cap:
            budget_factor = 0.9
            fee_display = dest.entry_fee or f'₹{adult_fee:.0f}'
            fee_label = f'{"Confirmed" if fee_status == "CONFIRMED" else "Estimated"} (₹{adult_fee:.0f}/adult)'
        else:
            budget_factor = 0.25
            fee_display = dest.entry_fee or f'₹{adult_fee:.0f}'
            fee_label = f'Higher entry fee (₹{adult_fee:.0f}/adult)'
        budget_score = round(cfg.weight_budget * budget_factor, 2)
        breakdown['budget'] = budget_score

        # 4. Season / Travel Month Fit
        target_months = set()
        pref_month = int(params.get('preferred_month') or 0)
        pref_season = params.get('preferred_season') or 'ANY'
        if pref_month in range(1, 13):
            target_months.add(pref_month)
        elif pref_season in SEASON_MONTHS:
            target_months |= SEASON_MONTHS[pref_season]

        dest_months = parse_season_months(dest.best_time_to_visit)
        if not target_months:
            season_factor = 0.7 if dest_months else 0.5
        elif dest_months and (target_months & dest_months):
            season_factor = 1.0
            reasons.append(f"Ideal in {dest.best_time_to_visit}")
        elif not dest_months:
            season_factor = 0.4
        else:
            season_factor = 0.15
        season_score = round(cfg.weight_season * season_factor, 2)
        breakdown['season'] = season_score

        # 5. Accessibility & Travel Type Fit
        acc_text = (dest.accessibility_info or '').lower()
        need_wheelchair = bool(params.get('wheelchair_accessible'))
        need_easy = bool(params.get('easy_walking') or params.get('senior_friendly') or params.get('travel_type') == 'SENIOR')
        need_family = bool(params.get('family_friendly') or params.get('travel_type') == 'FAMILY')

        has_step_free = any(k in acc_text for k in STEP_FREE_KEYWORDS)
        has_difficult = any(k in acc_text for k in DIFFICULT_TERRAIN_KEYWORDS)

        if need_wheelchair or need_easy:
            if has_step_free and not has_difficult:
                acc_factor = 1.0
                reasons.append('Step-free / gentle pathway accessibility noted')
            elif has_difficult:
                acc_factor = 0.05
            else:
                acc_factor = 0.4
        elif need_family:
            acc_factor = 0.25 if has_difficult else 0.85
        else:
            acc_factor = 0.7 if acc_text else 0.5
        accessibility_score = round(cfg.weight_accessibility * acc_factor, 2)
        breakdown['accessibility'] = accessibility_score

        # 6. Verified Public Rating Score (strictly 0 when no approved reviews exist!)
        rev_count = getattr(dest, 'approved_reviews_cnt', 0) or 0
        rev_avg = getattr(dest, 'approved_rating_avg', None)
        if rev_count > 0 and rev_avg:
            rating_score = round(cfg.weight_rating * (float(rev_avg) / 5.0), 2)
            reasons.append(f'Rated {rev_avg:.1f}/5 ({rev_count} tourist review(s))')
        else:
            rating_score = 0.0
        breakdown['rating'] = rating_score

        # 7. Private Tourist Feedback & Favourites Adjustment
        fb_types = feedback_map.get(dest.id, set())
        fb_delta = 0.0
        if 'INTERESTED' in fb_types or dest.id in fav_ids:
            fb_delta += cfg.weight_feedback
        if 'NOT_INTERESTED' in fb_types or 'NOT_RELEVANT' in fb_types:
            fb_delta -= (cfg.weight_feedback * 3.0)
        if 'ALREADY_VISITED' in fb_types or 'VISITED' in fb_types:
            fb_delta -= (cfg.weight_feedback * 2.0)
        breakdown['feedback'] = round(fb_delta, 2)

        total_score = round(max(0.0, sum(breakdown.values())), 2)
        if not reasons:
            reasons.append(f"Verified {dest.category.name} attraction in {dest.district.name}")

        sched = getattr(dest, 'operating_schedule', None)
        is_hidden_gem = bool(
            dest.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE)
            and not dest.is_featured
            and rev_count <= cfg.hidden_gem_max_reviews
            and bool(dest.source_url)
            and bool(dest.opening_hours)
            and bool(dest.accessibility_info)
        )

        st_obj = dest.state or (dest.district.state if dest.district_id else None)
        return {
            'id': dest.id,
            'name': dest.name,
            'slug': dest.slug,
            'state': st_obj.name if st_obj else 'Kerala',
            'state_slug': st_obj.slug if st_obj else 'kerala',
            'district': dest.district.name,
            'district_slug': dest.district.slug,
            'category': dest.category.name,
            'category_slug': cat_slug,
            'short_description': dest.short_description or 'Information not available',
            'locality': dest.village_locality or 'Information not available',
            'image_url': dest.display_image_url,
            'fallback_image_url': dest.fallback_image_url,
            'detail_url': dest.get_absolute_url(),
            'map_url': f'/destinations/map/?place={dest.slug}',
            'lat': float(dest.latitude),
            'lng': float(dest.longitude),
            'distance_km': dist_km,
            'verification_status': dest.verification_status,
            'is_confirmed': dest.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE),
            'opening_hours': dest.opening_hours or 'Information not available',
            'is_schedule_verified': bool(sched and sched.is_verified),
            'weekly_closing_day': dest.weekly_closing_day or 'Information not available',
            'entry_fee': fee_display,
            'entry_fee_label': fee_label,
            'adult_fee': adult_fee,
            'best_time_to_visit': dest.best_time_to_visit or 'Information not available',
            'accessibility_info': dest.accessibility_info or 'Information not available',
            'has_difficult_terrain': has_difficult,
            'has_step_free_access': has_step_free,
            'rating_avg': round(float(rev_avg), 1) if rev_avg else None,
            'reviews_count': rev_count,
            'score': total_score,
            'score_breakdown': breakdown,
            'reason_text': ' • '.join(reasons[:3]),
            'is_hidden_gem': is_hidden_gem,
            'is_favorite': dest.id in fav_ids,
            'user_feedback': sorted(fb_types),
            'interest_hits': interest_hits,
        }

    @classmethod
    def get_recommendations(
        cls,
        user=None,
        pref=None,
        include_pending=False,
        override_params=None,
        use_cache=True,
        record_history=False,
    ):
        """
        Compute ranked recommendations & the 7 dashboard sections strictly using verified DB records.
        """
        cfg = RecommendationConfig.get_active()
        if pref is None and user is not None and getattr(user, 'is_authenticated', False):
            pref = TouristPreference.objects.filter(user=user).select_related('starting_hub').first()

        override = override_params or {}
        params = {
            'preferred_categories': override.get('preferred_categories', pref.preferred_categories if pref else []),
            'budget_inr': override.get('budget_inr', float(pref.effective_budget_inr) if pref else 10000.0),
            'duration_days': override.get('duration_days', pref.effective_duration_days if pref else 2),
            'max_distance_km': override.get('max_distance_km', pref.effective_max_distance_km if pref else None),
            'travel_type': override.get('travel_type', pref.travel_type if pref else 'FAMILY'),
            'preferred_season': override.get('preferred_season', pref.preferred_season if pref else 'ANY'),
            'preferred_month': override.get('preferred_month', pref.preferred_month if pref else 0),
            'preferred_state': override.get('preferred_state', ''),
            'wheelchair_accessible': override.get('wheelchair_accessible', pref.wheelchair_accessible if pref else False),
            'easy_walking': override.get('easy_walking', pref.easy_walking if pref else False),
            'senior_friendly': override.get('senior_friendly', pref.senior_friendly if pref else False),
            'family_friendly': override.get('family_friendly', pref.family_friendly if pref else False),
        }

        origin_lat, origin_lng, origin_name = resolve_preference_origin(
            pref=pref,
            override_lat=override.get('lat'),
            override_lng=override.get('lng'),
            override_name=override.get('starting_location_name'),
            user=user,
        )

        feedback_map = {}
        fav_ids = set()
        if user is not None and getattr(user, 'is_authenticated', False):
            for dest_id, ftype in TouristFeedback.objects.filter(user=user).values_list('destination_id', 'feedback_type'):
                feedback_map.setdefault(dest_id, set()).add(ftype)
            fav_ids = set(FavoriteDestination.objects.filter(user=user).values_list('destination_id', flat=True))

        # Cache lookup (bypass when record_history or custom override_params)
        cache_key = None
        if use_cache and not record_history and not override:
            uid = user.id if (user and getattr(user, 'is_authenticated', False)) else 'anon'
            raw_key = json.dumps({
                'u': uid,
                'p': params,
                'o': [round(origin_lat, 4), round(origin_lng, 4)],
                'inc_p': bool(include_pending),
                'cfg': cfg.updated_at.isoformat(),
                'fb': len(feedback_map),
                'fv': len(fav_ids),
            }, sort_keys=True)
            cache_key = 'reco_' + hashlib.sha256(raw_key.encode('utf-8')).hexdigest()
            cached = cache.get(cache_key)
            if cached is not None:
                return cached

        allowed_statuses = [VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        if include_pending:
            allowed_statuses.append(VerificationStatus.PENDING)

        # Always exclude EXPIRED!
        qs = (
            Destination.objects.filter(verification_status__in=allowed_statuses)
            .exclude(verification_status=VerificationStatus.EXPIRED)
            .select_related('state', 'district__state', 'category', 'fee_detail', 'operating_schedule')
            .annotate(
                approved_reviews_cnt=Count('reviews', filter=Q(reviews__is_approved=True)),
                approved_rating_avg=Avg('reviews__rating', filter=Q(reviews__is_approved=True)),
            )
        )
        pref_state = (params.get('preferred_state') or '').strip()
        if pref_state:
            qs = qs.filter(Q(state__slug=pref_state) | Q(district__state__slug=pref_state))

        max_km = params.get('max_distance_km')
        from django.utils import timezone as dj_tz
        from safety.services.safety_engine import get_active_alerts, search_festivals
        from safety.services.weather import get_weather_for_location

        weather_snapshot = get_weather_for_location(origin_lat, origin_lng, location_name=origin_name)
        active_alerts = get_active_alerts()
        alert_by_dist = {}
        alert_by_dest = {}
        for al in active_alerts:
            if al.affected_destination_id:
                alert_by_dest.setdefault(al.affected_destination_id, []).append(al)
            elif al.affected_district_id:
                alert_by_dist.setdefault(al.affected_district.slug, []).append(al)
            else:
                alert_by_dist.setdefault('__all__', []).append(al)

        target_month = params.get('preferred_month') or dj_tz.now().month
        verified_festivals = search_festivals(month=target_month, include_pending=False)
        fest_by_dist = {}
        for f in verified_festivals:
            fest_by_dist.setdefault(f['district_slug'], []).append(f)

        is_heavy_rain = bool(weather_snapshot.get('available') and weather_snapshot.get('is_heavy_rain_or_storm'))
        is_outdoor_ok = bool(weather_snapshot.get('available') and weather_snapshot.get('is_outdoor_favourable'))
        indoor_cats = {'historical-places-and-museums', 'parks-culture-and-entertainment', 'temples-and-religious'}
        outdoor_cats = {'hill-stations-and-nature', 'beaches-and-coastal', 'waterfalls', 'dams-lakes-and-backwaters'}

        scored_all = []
        scored_within_radius = []
        for dest in qs:
            item = cls._evaluate_destination(dest, origin_lat, origin_lng, params, cfg, feedback_map, fav_ids)
            extra_notes = []
            if is_heavy_rain and item['category_slug'] in indoor_cats:
                item['score'] = round(item['score'] + 4.0, 2)
                extra_notes.append('Indoor / sheltered attraction suited for current rainy forecast')
            elif is_outdoor_ok and item['category_slug'] in outdoor_cats:
                item['score'] = round(item['score'] + 3.0, 2)
                extra_notes.append('Favourable current outdoor forecast (Open-Meteo)')

            dest_alerts = alert_by_dest.get(dest.id, []) + alert_by_dist.get(item['district_slug'], []) + alert_by_dist.get('__all__', [])
            if dest_alerts:
                item['official_alert_notice'] = f"{dest_alerts[0].get_severity_display()}: {dest_alerts[0].title}"
                extra_notes.append(f"Caution advised ({dest_alerts[0].title})")
            else:
                item['official_alert_notice'] = ''

            dist_fests = fest_by_dist.get(item['district_slug'], [])
            if dist_fests:
                item['festival_highlight'] = f"{dist_fests[0]['name']} ({dist_fests[0]['date_display']})"
                extra_notes.append(f"Seasonal festival nearby: {dist_fests[0]['name']}")
            else:
                item['festival_highlight'] = ''

            if extra_notes:
                item['reason_text'] = ' • '.join(([item['reason_text']] if item['reason_text'] else []) + extra_notes[:1])

            scored_all.append(item)
            if max_km is None or item['distance_km'] <= float(max_km):
                scored_within_radius.append(item)

        scored_within_radius.sort(key=lambda x: (-x['score'], x['distance_km'], x['name']))
        scored_all.sort(key=lambda x: (-x['score'], x['distance_km'], x['name']))

        # Build the 7 tailored sections
        pool = scored_within_radius if scored_within_radius else scored_all
        near_location = sorted(scored_all, key=lambda x: (x['distance_km'], -x['score']))[:10]
        by_interests = [x for x in pool if x['interest_hits']][:8] or pool[:8]
        by_budget = sorted(
            [x for x in pool if (x['adult_fee'] is not None and x['adult_fee'] <= max(50.0, float(params['budget_inr']) * 0.05))],
            key=lambda x: (-x['score'], x['adult_fee'], x['distance_km']),
        )[:8]
        nature_adventure = [
            x for x in pool
            if x['category_slug'] in ('hill-stations-and-nature', 'waterfalls', 'wildlife-and-ecotourism', 'dams-lakes-and-backwaters')
        ][:8]
        family_friendly = [
            x for x in pool
            if not x['has_difficult_terrain']
        ][:8]
        hidden_gems = [x for x in pool if x['is_hidden_gem']][:8]

        top_districts = {x['district_slug'] for x in pool[:12]}
        other_districts = []
        seen_other_dist = set()
        for item in scored_all:
            if item['district_slug'] not in top_districts and item['district_slug'] not in seen_other_dist:
                seen_other_dist.add(item['district_slug'])
                other_districts.append(item)
                if len(other_districts) >= 8:
                    break

        state_reco_map = {}
        for item in scored_all:
            st_slug = item.get('state_slug', 'kerala')
            if st_slug not in state_reco_map:
                state_reco_map[st_slug] = {
                    'state': item.get('state', 'Kerala'),
                    'state_slug': st_slug,
                    'top_score': item['score'],
                    'top_place': item['name'],
                    'count': 0,
                }
            state_reco_map[st_slug]['count'] += 1
        recommended_states = sorted(state_reco_map.values(), key=lambda x: (-x['top_score'], -x['count']))[:8]

        payload = {
            'origin': {'lat': origin_lat, 'lng': origin_lng, 'name': origin_name},
            'params': params,
            'total_candidates': len(pool),
            'radius_relaxed': bool(max_km is not None and not scored_within_radius),
            'weather_snapshot': weather_snapshot,
            'upcoming_festivals': verified_festivals[:6],
            'recommended_states': recommended_states,
            'top_recommendations': pool[:24],
            'sections': {
                'near_location': near_location,
                'by_interests': by_interests,
                'by_budget': by_budget,
                'nature_adventure': nature_adventure,
                'family_friendly': family_friendly,
                'hidden_gems': hidden_gems,
                'other_districts': other_districts,
            },
        }

        if record_history and user is not None and getattr(user, 'is_authenticated', False):
            hist_rows = [
                RecommendationHistory(
                    user=user,
                    destination_id=item['id'],
                    score=item['score'],
                    score_breakdown_json=item['score_breakdown'],
                    reason_text=item['reason_text'][:255],
                    section_tag='top_picks',
                )
                for item in pool[:12]
            ]
            if hist_rows:
                RecommendationHistory.objects.bulk_create(hist_rows)

        if cache_key is not None:
            ttl_sec = int(getattr(settings, 'RECOMMENDATION_CACHE_TTL_MINUTES', 15)) * 60
            cache.set(cache_key, payload, ttl_sec)

        return payload
