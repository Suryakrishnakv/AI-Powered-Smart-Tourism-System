from accommodations.services.search import (
    resolve_stay_reference_coords,
    serialize_accommodation,
    verified_accommodations_queryset,
)
from destinations.services.routing import calculate_haversine_km
from recommendations.models import TouristPreference


CATEGORY_PREF_MAP = {
    'hill-stations': {'hill-station-stays', 'resorts', 'homestays', 'forest-and-eco-tourism-accommodation'},
    'beaches': {'beach-resorts', 'resorts', 'homestays', 'campsites-and-nature-stays'},
    'waterfalls': {'hill-station-stays', 'forest-and-eco-tourism-accommodation', 'ktdc-properties'},
    'backwaters': {'houseboats', 'backwater-resorts', 'homestays'},
    'wildlife-forests': {'forest-and-eco-tourism-accommodation', 'campsites-and-nature-stays', 'resorts'},
    'adventure-tourism': {'campsites-and-nature-stays', 'forest-and-eco-tourism-accommodation', 'hill-station-stays'},
    'historical-places': {'luxury-stays', 'hotels', 'authorized-guest-houses', 'homestays'},
    'cultural-heritage': {'homestays', 'luxury-stays', 'ktdc-properties', 'authorized-guest-houses'},
    'religious-spiritual': {'hotels', 'budget-lodges', 'government-tourism-accommodation', 'ktdc-properties'},
    'nature-photography': {'hill-station-stays', 'forest-and-eco-tourism-accommodation', 'backwater-resorts', 'campsites-and-nature-stays'},
    'eco-tourism': {'forest-and-eco-tourism-accommodation', 'campsites-and-nature-stays', 'homestays'},
    'village-tourism': {'homestays', 'houseboats', 'backwater-resorts'},
}


class AccommodationRecommendationService:
    """
    Integrates verified Kerala accommodations with Phase 3 TouristPreferences,
    Planned Destinations, Budget constraints, Capacity, and Transparent Explanations.
    Never labels a property as 'cheapest' unless comparable verified pricing supports it.
    """

    @staticmethod
    def recommend(
        user=None,
        destination_id=None,
        location_query='',
        district_slug='',
        budget_total=None,
        nights=2,
        travellers=2,
        rooms=1,
        preferred_categories=None,
        accessible_only=False,
        family_friendly=False,
        limit=8,
        favourite_ids=None,
    ):
        pref = None
        if user and getattr(user, 'is_authenticated', False):
            pref = TouristPreference.objects.filter(user=user).first()

        if preferred_categories is None and pref:
            preferred_categories = pref.preferred_categories or []
            if pref.wheelchair_accessible or pref.senior_friendly:
                accessible_only = True
            if pref.family_friendly or pref.travel_type == TouristPreference.TravelType.FAMILY:
                family_friendly = True

        pref_stay_cats = set()
        for pcat in (preferred_categories or []):
            pref_stay_cats.update(CATEGORY_PREF_MAP.get(pcat, set()))

        ref_lat, ref_lng, ref_label = resolve_stay_reference_coords(
            destination_id=destination_id,
            district_slug=district_slug,
            location_text=location_query,
        )
        nights = max(1, int(nights or 1))
        rooms = max(1, int(rooms or 1))
        travellers = max(1, int(travellers or 1))
        nightly_budget = (float(budget_total) / nights) if budget_total is not None and float(budget_total) > 0 else None

        priced_candidates = []
        scored = []
        fav_set = set(favourite_ids or ())

        for acc in verified_accommodations_queryset():
            room_list = list(acc.room_types.all())
            if room_list and (max(r.max_occupancy for r in room_list) * rooms) < travellers:
                continue
            if accessible_only and not acc.is_wheelchair_accessible:
                continue

            item = serialize_accommodation(
                acc,
                ref_lat=ref_lat,
                ref_lng=ref_lng,
                include_road=False,
                is_favourite=(acc.id in fav_set),
            )

            score = 0.0
            reasons = []

            # 1. Location / Distance Match (up to 40 pts)
            if ref_lat is not None and ref_lng is not None and item['straight_line_km'] is not None:
                d_km = item['straight_line_km']
                if d_km <= 10:
                    score += 40.0
                    reasons.append(f'Very close to {ref_label} ({d_km} km straight-line)')
                elif d_km <= 30:
                    score += 30.0
                    reasons.append(f'Nearby gateway to {ref_label} ({d_km} km straight-line)')
                elif d_km <= 65:
                    score += 18.0
                    reasons.append(f'Accessible regional stay within {d_km} km of {ref_label}')
                else:
                    score += max(0.0, 12.0 - (d_km / 40.0))

            # 2. District alignment when filtered
            if district_slug and acc.district.slug == district_slug:
                score += 12.0

            # 3. Category vs AI Preference Match (up to 25 pts)
            if acc.category.slug in pref_stay_cats:
                score += 25.0
                reasons.append(f'Matches your travel style ({acc.category.name})')
            elif 'KTDC' in (acc.provider_name or ''):
                score += 8.0
                reasons.append('Official Government KTDC verified hospitality property')

            # 4. Family & Accessibility alignment (up to 15 pts)
            if family_friendly and acc.is_family_friendly:
                score += 10.0
                reasons.append('Verified family-friendly accommodation')
            if accessible_only and acc.is_wheelchair_accessible:
                score += 10.0
                reasons.append('Verified wheelchair / accessible property')

            # 5. Budget compatibility (only when verified tariff exists; never assumes unpriced cost!)
            lp = item['lowest_price']
            if lp is not None:
                priced_candidates.append(lp)
                est_total = lp * nights * rooms
                item['estimated_stay_total'] = round(est_total, 2)
                if nightly_budget is not None:
                    if (lp * rooms) <= nightly_budget:
                        score += 18.0
                        reasons.append(f'Published tariff fits within approx. Rs.{round(nightly_budget)}/night budget')
                    else:
                        score -= 8.0
                        reasons.append(f'Published tariff (Rs.{lp}/unit) exceeds nightly budget target')
            else:
                item['estimated_stay_total'] = None
                reasons.append('Published pricing not yet available — verify tariff on official portal')

            item['recommendation_score'] = round(score, 1)
            item['recommendation_reasons'] = reasons or [f'Verified {acc.category.name} in {acc.district.name}']
            scored.append(item)

        scored.sort(key=lambda r: (-r['recommendation_score'], r['straight_line_km'] or 9999, r['name']))

        # Strictly label lowest priced ONLY when >= 2 comparable verified tariffs exist
        if len(priced_candidates) >= 2:
            min_price = min(priced_candidates)
            for item in scored[:limit]:
                if item['lowest_price'] == min_price:
                    item['recommendation_reasons'].append('Lowest published tariff among comparable verified options')

        return {
            'recommendations': scored[:limit],
            'reference': {'lat': ref_lat, 'lng': ref_lng, 'label': ref_label},
            'nights': nights,
            'rooms': rooms,
            'travellers': travellers,
            'priced_options_count': len(priced_candidates),
            'budget_note': (
                f'Showing {len(scored[:limit])} verified stays near {ref_label or "Kerala"}.'
                + (' Many official government/KTDC stays publish dynamic tariffs externally.' if not priced_candidates else '')
            ),
        }
