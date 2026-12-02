import re
from decimal import Decimal
from django.db.models import Q
from core.models import VerificationStatus
from destinations.models import Destination, District, SavedTrip
from destinations.services.itinerary import KERALA_CITY_COORDS
from destinations.services.places import get_nearest_transport_hubs
from destinations.services.routing import calculate_haversine_km, compute_route
from recommendations.services.llm_adapter import format_with_optional_llm
from recommendations.services.recommender import INTEREST_MAPPING, RecommendationService
from recommendations.services.trip_suggester import TripSuggestionService

NO_VERIFIED_INFO_MSG = 'I do not have verified information for this detail yet.'

INJECTION_PATTERNS = [
    re.compile(r'ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?', re.I),
    re.compile(r'system\s+prompt|developer\s+prompt|reveal\s+api\s*key', re.I),
    re.compile(r'mark\s+.*?\s+verified|update\s+database|drop\s+table|delete\s+from|alter\s+table', re.I),
    re.compile(r'<\s*script|javascript:|onerror\s*=', re.I),
]

DISTRICT_ALIASES = {
    'trivandrum': 'thiruvananthapuram',
    'cochin': 'ernakulam',
    'kochi': 'ernakulam',
    'alleppey': 'alappuzha',
    'calicut': 'kozhikode',
    'trichur': 'thrissur',
    'palghat': 'palakkad',
    'quilon': 'kollam',
    'cannanore': 'kannur',
    'kasargod': 'kasaragod',
}

UNSUPPORTED_TOPICS = (
    'bus timing', 'bus timings', 'train timing', 'train timings', 'flight schedule',
    'hotel availability', 'room availability', 'hotel tariff', 'room price', 'hotel price',
    'weather tomorrow', 'weather forecast', 'road closure today',
)


def _match_district(text_lower):
    for d in District.objects.all():
        if d.name.lower() in text_lower or d.slug in text_lower:
            return d
    for alias, slug in DISTRICT_ALIASES.items():
        if re.search(rf'\b{re.escape(alias)}\b', text_lower):
            return District.objects.filter(slug=slug).first()
    return None


def _match_destination(text_lower):
    verified_qs = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('district', 'category', 'operating_schedule', 'permit_detail', 'fee_detail')
    best = None
    best_len = 0
    for d in verified_qs:
        clean_name = d.name.split('(')[0].strip().lower()
        if len(clean_name) >= 4 and clean_name in text_lower and len(clean_name) > best_len:
            best = d
            best_len = len(clean_name)
    return best


def _extract_budget_inr(text):
    m = re.search(r'(?:₹|rs\.?|inr)\s*([\d,]+)', text, re.I)
    if not m:
        m = re.search(r'\b([\d,]{3,7})\s*(?:rupees|budget)?\b', text, re.I)
    if not m:
        return None
    try:
        return Decimal(m.group(1).replace(',', ''))
    except Exception:
        return None


def _extract_days(text):
    word_map = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7}
    m = re.search(r'\b(\d{1,2})\s*[- ]?\s*days?\b', text, re.I)
    if m:
        return max(1, min(14, int(m.group(1))))
    for w, num in word_map.items():
        if re.search(rf'\b{w}\s*[- ]?\s*days?\b', text, re.I):
            return num
    return None


def _serialize_card(d, distance_km=None):
    card = {
        'id': d.id,
        'name': d.name,
        'district': d.district.name,
        'category': d.category.name,
        'description': d.short_description,
        'opening_hours': d.opening_hours or 'Information not available',
        'entry_fee': d.entry_fee or 'Information not available',
        'detail_url': d.get_absolute_url(),
        'map_url': f'/destinations/map/?place={d.slug}',
        'lat': float(d.latitude),
        'lng': float(d.longitude),
    }
    if distance_km is not None:
        card['distance_km'] = round(distance_km, 1)
    return card


class TourismChatbotService:
    """
    Database-grounded conversational assistant ("Kerala Smart Travel Assistant").
    Strictly queries verified PostgreSQL records and phase 2/3 services without fabricating facts.
    """

    @classmethod
    def process_query(cls, message_text, user=None, lat=None, lng=None):
        raw_q = (message_text or '').strip()
        if not raw_q:
            return {
                'reply': 'Please ask a question about Kerala destinations, districts, nearby places, routes, or budget trips.',
                'cards': [],
                'retrieved_ids': [],
                'needs_gps': False,
                'provider_used': 'grounded_db',
                'is_grounded': True,
            }

        # 1. Prompt-injection / write-attempt guard
        if any(pat.search(raw_q) for pat in INJECTION_PATTERNS):
            return {
                'reply': (
                    'I can only answer verified Kerala tourism questions using read-only database records. '
                    'I cannot override system rules or modify destination verification statuses.'
                ),
                'cards': [],
                'retrieved_ids': [],
                'needs_gps': False,
                'provider_used': 'security_guard',
                'is_grounded': True,
            }

        q_lower = raw_q.lower()

        # 2. Explicit check for live external data not stored locally (hotel rooms/tariffs, bus/train timings, weather)
        if any(topic in q_lower for topic in UNSUPPORTED_TOPICS):
            return {
                'reply': (
                    f"{NO_VERIFIED_INFO_MSG} Live bus/train schedules, hotel room tariffs/availability, "
                    "and real-time weather/closures are not stored in the verified local database."
                ),
                'cards': [],
                'retrieved_ids': [],
                'needs_gps': False,
                'provider_used': 'grounded_db',
                'is_grounded': True,
            }

        # 3. Authenticated user's own SavedTrip lookup
        if any(k in q_lower for k in ('my trip', 'saved trip', 'my itinerary', 'saved itineraries')):
            if user is None or not getattr(user, 'is_authenticated', False):
                return {
                    'reply': 'Please sign in to view your private saved itineraries.',
                    'cards': [],
                    'retrieved_ids': [],
                    'needs_gps': False,
                    'provider_used': 'grounded_db',
                    'is_grounded': True,
                }
            trips = list(SavedTrip.objects.filter(user=user).order_by('-updated_at')[:5])
            if not trips:
                return {
                    'reply': 'You do not have any saved trips yet. Use the Multi-Day Trip Planner or AI Trip Suggestor to create one!',
                    'cards': [],
                    'retrieved_ids': [],
                    'needs_gps': False,
                    'provider_used': 'grounded_db',
                    'is_grounded': True,
                }
            lines = [f"- {t.title} ({t.get_trip_status_display()}, {t.stops.count()} stops, {t.total_distance_km} km)" for t in trips]
            reply_text, prov = format_with_optional_llm(raw_q, 'Your Saved Kerala Trips:\n' + '\n'.join(lines))
            return {
                'reply': reply_text,
                'cards': [],
                'retrieved_ids': [],
                'needs_gps': False,
                'provider_used': prov,
                'is_grounded': True,
            }

        # 4. Route & Transport Connectivity ("How can I reach B from A")
        route_match = re.search(r'(?:reach|go to|route to|from)\s+([a-z\s]+?)\s+(?:from|to)\s+([a-z\s]+)', q_lower)
        if any(k in q_lower for k in ('how can i reach', 'how to reach', 'route from', 'distance from', 'directions from')):
            loc_hits = []
            for label, coords in KERALA_CITY_COORDS.items():
                if label in q_lower:
                    pos = q_lower.find(label)
                    loc_hits.append((pos, label.title(), coords))
            loc_hits.sort(key=lambda x: x[0])

            # Check if phrase says "reach X from Y" -> origin=Y, dest=X
            if len(loc_hits) >= 2:
                if 'reach' in q_lower and 'from' in q_lower and q_lower.find('reach') < q_lower.find('from'):
                    dest_name, dest_c = loc_hits[0][1], loc_hits[0][2]
                    orig_name, orig_c = loc_hits[-1][1], loc_hits[-1][2]
                else:
                    orig_name, orig_c = loc_hits[0][1], loc_hits[0][2]
                    dest_name, dest_c = loc_hits[1][1], loc_hits[1][2]
                rt = compute_route([orig_c, dest_c], profile='driving')
                hubs = get_nearest_transport_hubs(dest_c[0], dest_c[1], limit=3)
                hub_lines = '; '.join(f"{h['name']} ({h['hub_type_label']}, {h['straight_line_km']} km straight-line)" for h in hubs)
                msg = (
                    f"Road route estimate from {orig_name} to {dest_name}: "
                    f"{rt.get('distance_km', '?')} km (~{rt.get('duration_min', '?')} mins driving; {rt.get('note', '')}).\n"
                    f"Nearest verified transport hubs near {dest_name}: {hub_lines or NO_VERIFIED_INFO_MSG}\n"
                    "Note: Bus and train live timings are not stored locally."
                )
                reply_text, prov = format_with_optional_llm(raw_q, msg)
                return {
                    'reply': reply_text,
                    'cards': [],
                    'retrieved_ids': [],
                    'needs_gps': False,
                    'provider_used': prov,
                    'is_grounded': True,
                }

        # 4b. Verified Accommodation / Stay Lookup ("hotels in Munnar", "KTDC", "homestays", "houseboats")
        if any(kw in q_lower for kw in ('stay in', 'stays in', 'hotel', 'hotels', 'resort', 'resorts', 'homestay', 'homestays', 'houseboat', 'houseboats', 'ktdc', 'accommodation', 'where to stay', 'eco-lodge', 'eco lodge')):
            from accommodations.services.recommender import AccommodationRecommendationService
            dist_match = _match_district(q_lower)
            loc_q = ''
            for city in KERALA_CITY_COORDS:
                if city in q_lower:
                    loc_q = city
                    break
            cat_slug = ''
            if 'homestay' in q_lower:
                cat_slug = 'homestays'
            elif 'houseboat' in q_lower:
                cat_slug = 'houseboats'
            elif 'ktdc' in q_lower:
                cat_slug = 'ktdc-properties'
            elif 'forest' in q_lower or 'eco' in q_lower:
                cat_slug = 'forest-and-eco-tourism-accommodation'

            stays_rec = AccommodationRecommendationService.recommend(
                user=user,
                location_query=loc_q or (dist_match.name if dist_match else ''),
                district_slug=dist_match.slug if dist_match else '',
                preferred_categories=[cat_slug] if cat_slug else None,
                limit=5,
            )
            stays = stays_rec.get('recommendations') or []
            if stays:
                if cat_slug:
                    filtered_cat = [s for s in stays if s['category_slug'] == cat_slug or (cat_slug == 'ktdc-properties' and 'KTDC' in s['provider_name'])]
                    if filtered_cat:
                        stays = filtered_cat
                lines = [
                    f"- {s['name']} ({s['category']}, {s['district']}) | Tariff: {s['price_display']}"
                    for s in stays[:5]
                ]
                msg = (
                    "Verified Kerala Stays matching your query:\n"
                    + "\n".join(lines)
                    + "\nNote: Confirm live room availability and current tariff on the official booking portal."
                )
                reply_text, prov = format_with_optional_llm(raw_q, msg)
                return {
                    'reply': reply_text,
                    'cards': [
                        {
                            'id': s['id'],
                            'name': s['name'],
                            'district': s['district'],
                            'category': s['category'],
                            'description': s['price_display'],
                            'distance_km': s['straight_line_km'],
                            'detail_url': s['detail_url'],
                            'map_url': '/stays/map/',
                            'opening_hours': s['check_in_time'],
                            'entry_fee': s['price_display'],
                        }
                        for s in stays[:4]
                    ],
                    'retrieved_ids': [],
                    'needs_gps': False,
                    'provider_used': prov,
                    'is_grounded': True,
                }

        # 4c. Verified Kerala Festivals & Events Query ("What festivals are happening in Kerala during December?")
        if any(kw in q_lower for kw in ('festival', 'festivals', 'pooram', 'theyyam', 'onam', 'vishu', 'pongala', 'boat race', 'carnival', 'event', 'events')):
            from recommendations.services.recommender import MONTH_NAME_INDEX
            from safety.services.safety_engine import search_festivals

            month_num = None
            for tok in re.findall(r'[a-z]+', q_lower):
                if tok in MONTH_NAME_INDEX:
                    month_num = MONTH_NAME_INDEX[tok]
                    break
            dist_match = _match_district(q_lower)
            events = search_festivals(
                district_slug=dist_match.slug if dist_match else '',
                month=month_num,
                include_pending=False,
            )
            if events:
                lines = [
                    f"- {e['name']} ({e['district']}): {e['date_display']} — {e['location_name']}"
                    for e in events[:6]
                ]
                msg = (
                    "Verified Kerala Festivals & Events with confirmed dates/seasons:\n"
                    + "\n".join(lines)
                    + "\nVisit /safety/festivals/ for full calendar & pending annual festival dates."
                )
            else:
                msg = (
                    "No festival with confirmed upcoming Gregorian dates matched that filter in the verified calendar yet "
                    "(many Kerala festivals follow Malayalam lunar dates and remain marked PENDING until official organizer announcement)."
                )
            reply_text, prov = format_with_optional_llm(raw_q, msg)
            return {
                'reply': reply_text,
                'cards': [],
                'retrieved_ids': [],
                'needs_gps': False,
                'provider_used': prov,
                'is_grounded': True,
            }

        # 4d. Emergency Helplines & Official Travel Alerts Lookup
        if any(kw in q_lower for kw in ('emergency', 'helpline', 'police', 'ambulance', 'sos', 'travel alert', 'flood alert', 'landslide')):
            from safety.services.safety_engine import get_active_alerts
            alerts = get_active_alerts()
            alert_lines = '; '.join(f"{a.title} ({a.get_severity_display()})" for a in alerts[:3])
            msg = (
                "Official Kerala Emergency Helplines: Single Emergency (Police/Fire/Ambulance) = 112 | Police = 100 | "
                "Fire = 101 | Kaniv Ambulance = 108 | KSDMA Disaster Helpline = 1070 / District DEOC = 1077 | "
                "Kerala Tourism 24x7 Helpline = 1800-425-4747.\n"
                f"Active Verified Advisories: {alert_lines or 'No active verified alerts logged locally; check IMD/KSDMA.'}"
            )
            reply_text, prov = format_with_optional_llm(raw_q, msg)
            return {
                'reply': reply_text,
                'cards': [],
                'retrieved_ids': [],
                'needs_gps': False,
                'provider_used': prov,
                'is_grounded': True,
            }

        # 5. Budget / Multi-Day Trip Planning Query
        budget_amt = _extract_budget_inr(raw_q)
        days_num = _extract_days(raw_q)
        if budget_amt is not None or ('suggest' in q_lower and 'trip' in q_lower) or days_num is not None:
            origin_name = 'Kochi'
            for city in KERALA_CITY_COORDS:
                if city in q_lower:
                    origin_name = city.title()
                    break
            matched_interests = [
                slug for slug, spec in INTEREST_MAPPING.items()
                if any(kw in q_lower for kw in spec['keywords']) or spec['label'].lower() in q_lower
            ]
            sug = TripSuggestionService.build_trip_suggestion(
                user=user,
                starting_location_name=origin_name,
                budget_inr=budget_amt or Decimal('5000.00'),
                duration_days=days_num or 2,
                travellers=2,
                preferred_categories=matched_interests or ['nature-photography', 'hill-stations'],
                save_trip=False,
            )
            days_txt = '\n'.join(
                f"Day {d['day_number']} ({d['distance_km']} km): " + ', '.join(s['name'] for s in d['stops'])
                for d in (sug.get('days') or [])
            )
            exp = sug.get('expenses') or {}
            notes = ' '.join(sug.get('advice') or [])
            msg = (
                f"Suggested {sug['duration_days']}-day itinerary starting from {sug['starting_location_name']} "
                f"(budget ₹{exp.get('total_budget', budget_amt)}):\n"
                f"{days_txt}\n"
                f"Confirmed entry fees: ₹{exp.get('confirmed_entry_total', 0)} | "
                f"Estimated entry fees: ₹{exp.get('estimated_entry_total', 0)} | "
                f"Estimated road transport: ₹{exp.get('transport_cost', 0)}.\n"
                f"Notes: {notes or 'Verified database attractions selected.'}"
            )
            reply_text, prov = format_with_optional_llm(raw_q, msg)
            return {
                'reply': reply_text,
                'cards': [],
                'retrieved_ids': sug.get('destination_ids', []),
                'needs_gps': False,
                'provider_used': prov,
                'is_grounded': True,
            }

        # 6. Nearby GPS Destinations Query
        if any(k in q_lower for k in ('near me', 'near my location', 'nearby places', 'near my current location')):
            if lat is None or lng is None:
                return {
                    'reply': 'To find verified attractions near you, please grant browser GPS location permission or type a Kerala city name (such as Kochi, Munnar, or Kovalam).',
                    'cards': [],
                    'retrieved_ids': [],
                    'needs_gps': True,
                    'provider_used': 'grounded_db',
                    'is_grounded': True,
                }
            rec = RecommendationService.get_recommendations(
                user=user,
                override_params={'lat': lat, 'lng': lng, 'starting_location_name': 'Your GPS Location', 'max_distance_km': 50.0},
                use_cache=False,
            )
            near = rec['sections']['near_location'][:6]
            msg = f"Found {len(near)} verified Kerala attractions closest to your GPS position ({lat:.4f}, {lng:.4f}):"
            return {
                'reply': msg,
                'cards': [
                    {
                        'id': x['id'], 'name': x['name'], 'district': x['district'],
                        'category': x['category'], 'description': x['short_description'],
                        'distance_km': x['distance_km'], 'detail_url': x['detail_url'],
                        'map_url': x['map_url'], 'opening_hours': x['opening_hours'], 'entry_fee': x['entry_fee'],
                    }
                    for x in near
                ],
                'retrieved_ids': [x['id'] for x in near],
                'needs_gps': False,
                'provider_used': 'grounded_db',
                'is_grounded': True,
            }

        # 7. Specific Destination Lookup (hours, entry fee, permit, details)
        matched_dest = _match_destination(q_lower)
        if matched_dest:
            card = _serialize_card(matched_dest)
            msg = (
                f"{matched_dest.name} ({matched_dest.district.name} — {matched_dest.category.name}):\n"
                f"Opening Hours: {matched_dest.opening_hours or NO_VERIFIED_INFO_MSG}\n"
                f"Weekly Closing: {matched_dest.weekly_closing_day or NO_VERIFIED_INFO_MSG}\n"
                f"Entry Fee: {matched_dest.entry_fee or NO_VERIFIED_INFO_MSG}\n"
                f"Permits: {matched_dest.permit_requirements or 'No special restriction recorded.'}"
            )
            reply_text, prov = format_with_optional_llm(raw_q, msg)
            return {
                'reply': reply_text,
                'cards': [card],
                'retrieved_ids': [matched_dest.id],
                'needs_gps': False,
                'provider_used': prov,
                'is_grounded': True,
            }

        # 8. District Exploration (all 14 Kerala districts)
        matched_dist = _match_district(q_lower)
        if matched_dist:
            dests = list(
                Destination.objects.filter(
                    district=matched_dist,
                    verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
                ).select_related('district', 'category').order_by('-is_featured', 'name')[:6]
            )
            cards = [_serialize_card(d) for d in dests]
            msg = f"Top verified tourist places in {matched_dist.name} District ({len(cards)} shown):"
            return {
                'reply': msg,
                'cards': cards,
                'retrieved_ids': [d.id for d in dests],
                'needs_gps': False,
                'provider_used': 'grounded_db',
                'is_grounded': True,
            }

        # 9. Category / Interest Search or Personalized Recommendations
        matched_interest = None
        for slug, spec in INTEREST_MAPPING.items():
            if spec['label'].lower() in q_lower or any(kw in q_lower for kw in spec['keywords']):
                matched_interest = slug
                break
        if matched_interest or any(k in q_lower for k in ('recommend', 'suggestion', 'hidden gem', 'family')):
            rec = RecommendationService.get_recommendations(
                user=user,
                override_params={'preferred_categories': [matched_interest]} if matched_interest else None,
                use_cache=False,
            )
            items = rec['sections']['hidden_gems'][:5] if 'hidden gem' in q_lower else rec['top_recommendations'][:6]
            return {
                'reply': f"Here are verified Kerala destinations matching your query:",
                'cards': [
                    {
                        'id': x['id'], 'name': x['name'], 'district': x['district'],
                        'category': x['category'], 'description': x['short_description'],
                        'detail_url': x['detail_url'], 'map_url': x['map_url'],
                        'opening_hours': x['opening_hours'], 'entry_fee': x['entry_fee'],
                    }
                    for x in items
                ],
                'retrieved_ids': [x['id'] for x in items],
                'needs_gps': False,
                'provider_used': 'grounded_db',
                'is_grounded': True,
            }

        # 10. Grounded Keyword Search Fallback in Kerala DB; refuse external/unverified topics cleanly
        stop_words = {'suggest', 'some', 'tourist', 'places', 'in', 'what', 'are', 'the', 'best', 'about', 'tell', 'me', 'kerala', 'can', 'i', 'visit'}
        tokens = [w for w in re.findall(r'[a-z]{3,}', q_lower) if w not in stop_words]
        if tokens:
            q_obj = Q()
            for tok in tokens[:4]:
                q_obj |= Q(name__icontains=tok) | Q(short_description__icontains=tok) | Q(village_locality__icontains=tok)
            hits = list(
                Destination.objects.filter(
                    q_obj,
                    verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE],
                ).select_related('district', 'category')[:5]
            )
            if hits:
                return {
                    'reply': f"Found {len(hits)} verified Kerala attraction(s) matching your query:",
                    'cards': [_serialize_card(d) for d in hits],
                    'retrieved_ids': [d.id for d in hits],
                    'needs_gps': False,
                    'provider_used': 'grounded_db',
                    'is_grounded': True,
                }

        return {
            'reply': NO_VERIFIED_INFO_MSG,
            'cards': [],
            'retrieved_ids': [],
            'needs_gps': False,
            'provider_used': 'grounded_db',
            'is_grounded': True,
        }
