import json
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Avg, Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST
from destinations.audit import build_destination_audit_report
from destinations.models import Destination, District, StateOrUT, TransportHub
from recommendations.models import (
    ChatMessage,
    ChatSession,
    MONTH_CHOICES,
    PREFERENCE_CATEGORY_CHOICES,
    RecommendationConfig,
    RecommendationHistory,
    TouristFeedback,
    TouristPreference,
)
from recommendations.services.chatbot import TourismChatbotService
from recommendations.services.recommender import RecommendationService
from recommendations.services.trip_suggester import TripSuggestionService


def _get_or_create_chat_session(request):
    """Return a ChatSession strictly scoped to the logged-in user or browser session key."""
    if request.user.is_authenticated:
        sess = ChatSession.objects.filter(user=request.user).order_by('-updated_at').first()
        if not sess:
            sess = ChatSession.objects.create(user=request.user, title=f'Chat - {request.user.username}')
        return sess
    if not request.session.session_key:
        request.session.create()
    skey = request.session.session_key
    sess = ChatSession.objects.filter(user__isnull=True, session_key=skey).order_by('-updated_at').first()
    if not sess:
        sess = ChatSession.objects.create(session_key=skey, title='Guest Kerala Travel Chat')
    return sess


@login_required(login_url='accounts:login')
def preferences_view(request):
    """Create or update authenticated tourist's AI travel preferences."""
    pref, _ = TouristPreference.objects.get_or_create(user=request.user)
    hubs = TransportHub.objects.select_related('district').order_by('district__name', 'hub_type', 'name')

    if request.method == 'POST':
        selected_cats = [
            c for c in request.POST.getlist('preferred_categories')
            if c in dict(PREFERENCE_CATEGORY_CHOICES)
        ]
        pref.preferred_categories = selected_cats
        pref.budget_tier = request.POST.get('budget_tier', TouristPreference.BudgetTier.B_5000_10000)
        cb_raw = request.POST.get('custom_budget', '').strip()
        if cb_raw:
            try:
                cb_val = Decimal(cb_raw)
                if cb_val < 0:
                    messages.error(request, 'Custom budget cannot be negative.')
                    return render(request, 'recommendations/preferences.html', {'pref': pref, 'category_choices': PREFERENCE_CATEGORY_CHOICES, 'month_choices': MONTH_CHOICES, 'hubs': hubs})
                pref.custom_budget = cb_val
            except InvalidOperation:
                messages.error(request, 'Please enter a valid numeric custom budget.')
                return render(request, 'recommendations/preferences.html', {'pref': pref, 'category_choices': PREFERENCE_CATEGORY_CHOICES, 'month_choices': MONTH_CHOICES, 'hubs': hubs})
        else:
            pref.custom_budget = None

        pref.duration_tier = request.POST.get('duration_tier', TouristPreference.DurationTier.TWO_DAYS)
        cd_raw = request.POST.get('custom_duration_days', '').strip()
        if cd_raw:
            try:
                cd_val = int(cd_raw)
                if cd_val < 1:
                    raise ValueError
                pref.custom_duration_days = min(30, cd_val)
            except ValueError:
                messages.error(request, 'Custom duration must be at least 1 day.')
                return render(request, 'recommendations/preferences.html', {'pref': pref, 'category_choices': PREFERENCE_CATEGORY_CHOICES, 'month_choices': MONTH_CHOICES, 'hubs': hubs})
        else:
            pref.custom_duration_days = None

        pref.starting_location_mode = request.POST.get('starting_location_mode', TouristPreference.StartLocationMode.MANUAL)
        pref.starting_location_name = request.POST.get('starting_location_name', '').strip() or 'Kochi (Ernakulam)'

        lat_raw = request.POST.get('starting_latitude', '').strip()
        lng_raw = request.POST.get('starting_longitude', '').strip()
        if lat_raw and lng_raw:
            try:
                pref.starting_latitude = Decimal(lat_raw).quantize(Decimal('0.000001'))
                pref.starting_longitude = Decimal(lng_raw).quantize(Decimal('0.000001'))
            except (InvalidOperation, ValueError):
                pass
        elif pref.starting_location_mode == TouristPreference.StartLocationMode.MANUAL:
            pref.starting_latitude = None
            pref.starting_longitude = None

        hub_id = request.POST.get('starting_hub', '').strip()
        pref.starting_hub_id = int(hub_id) if (hub_id.isdigit() and TransportHub.objects.filter(id=int(hub_id)).exists()) else None
        pref.distance_preference = request.POST.get('distance_preference', TouristPreference.DistancePreference.WITHIN_100)
        pref.travel_type = request.POST.get('travel_type', TouristPreference.TravelType.FAMILY)
        pref.preferred_season = request.POST.get('preferred_season', TouristPreference.SeasonChoice.ANY)
        try:
            pref.preferred_month = max(0, min(12, int(request.POST.get('preferred_month', 0))))
        except ValueError:
            pref.preferred_month = 0

        pref.wheelchair_accessible = request.POST.get('wheelchair_accessible') == 'on'
        pref.easy_walking = request.POST.get('easy_walking') == 'on'
        pref.senior_friendly = request.POST.get('senior_friendly') == 'on'
        pref.family_friendly = request.POST.get('family_friendly') == 'on'
        pref.save()

        messages.success(request, 'Your AI travel preferences have been saved! Here are your personalized Kerala recommendations.')
        return redirect('recommendations:dashboard')

    return render(request, 'recommendations/preferences.html', {
        'pref': pref,
        'category_choices': PREFERENCE_CATEGORY_CHOICES,
        'month_choices': MONTH_CHOICES,
        'hubs': hubs,
    })


@login_required(login_url='accounts:login')
def recommendations_dashboard_view(request):
    """
    Renders the "Recommended for You" AI Dashboard with all 7 curated sections,
    transparent scoring reasons, feedback controls, and map links.
    """
    pref = TouristPreference.objects.filter(user=request.user).select_related('starting_hub').first()
    refresh = request.GET.get('refresh') == '1'
    include_pending = bool(request.user.is_staff and request.GET.get('include_pending') == '1')
    state_slug = request.GET.get('state', '').strip()
    override = {'preferred_state': state_slug} if state_slug else None
    data = RecommendationService.get_recommendations(
        user=request.user,
        pref=pref,
        include_pending=include_pending,
        override_params=override,
        use_cache=not refresh,
        record_history=refresh or not RecommendationHistory.objects.filter(user=request.user).exists(),
    )
    sections_meta = [
        ('Recommended Near Your Location', data['sections']['near_location'], 'bi-geo-alt-fill text-primary'),
        ('Based on Your Interests', data['sections']['by_interests'], 'bi-stars text-success'),
        ('Best for Your Budget', data['sections']['by_budget'], 'bi-wallet2 text-success'),
        ('Nature and Adventure Recommendations', data['sections']['nature_adventure'], 'bi-tree-fill text-success'),
        ('Family-Friendly Destinations', data['sections']['family_friendly'], 'bi-people-fill text-info'),
        ('Hidden Gems of Kerala', data['sections']['hidden_gems'], 'bi-gem text-warning-emphasis'),
        ('Explore Other Districts', data['sections']['other_districts'], 'bi-compass-fill text-secondary'),
    ]
    from accommodations.services.recommender import AccommodationRecommendationService
    stay_reco = AccommodationRecommendationService.recommend(user=request.user, limit=4)
    return render(request, 'recommendations/dashboard.html', {
        'pref': pref,
        'reco': data,
        'sections_meta': sections_meta,
        'include_pending': include_pending,
        'recommended_stays': stay_reco.get('recommendations', []),
    })


@login_required(login_url='accounts:login')
@require_GET
def api_recommendations_json(request):
    """JSON endpoint returning personalized recommendations with optional district/category/distance filters."""
    include_pending = bool(request.user.is_staff and request.GET.get('include_pending') == '1')
    rec = RecommendationService.get_recommendations(user=request.user, include_pending=include_pending)
    items = rec['top_recommendations']
    dist = request.GET.get('district', '').strip()
    cat = request.GET.get('category', '').strip()
    if dist:
        items = [x for x in items if x['district_slug'] == dist]
    if cat:
        items = [x for x in items if x['category_slug'] == cat]
    return JsonResponse({'status': 'success', 'origin': rec['origin'], 'count': len(items), 'recommendations': items})


@login_required(login_url='accounts:login')
@require_POST
def api_feedback_toggle(request):
    """Record or toggle private tourist recommendation feedback without changing public ratings."""
    try:
        payload = json.loads(request.body.decode('utf-8'))
        dest_id = int(payload.get('destination_id'))
        fb_type = str(payload.get('feedback_type', '')).strip().upper()
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Valid destination_id and feedback_type required.'}, status=400)

    if fb_type not in dict(TouristFeedback.FeedbackType.choices):
        return JsonResponse({'status': 'error', 'message': 'Invalid feedback_type.'}, status=400)
    dest = Destination.objects.filter(id=dest_id).first()
    if not dest:
        return JsonResponse({'status': 'error', 'message': 'Destination not found.'}, status=404)

    fb, created = TouristFeedback.objects.get_or_create(user=request.user, destination=dest, feedback_type=fb_type)
    if not created:
        fb.delete()
        active = False
    else:
        active = True

    return JsonResponse({
        'status': 'success',
        'active': active,
        'feedback_type': fb_type,
        'message': f"Recorded '{fb.get_feedback_type_display() if active else 'removed feedback'}' for {dest.name}.",
    })


@login_required(login_url='accounts:login')
def ai_trip_suggestor_view(request):
    """Generates AI-assisted multi-day Kerala trip plans and saves directly to Phase 2 SavedTrip."""
    pref = TouristPreference.objects.filter(user=request.user).first()
    suggestion = None

    if request.method == 'POST':
        origin = request.POST.get('starting_location_name', '').strip() or 'Kochi (Ernakulam)'
        budget_raw = request.POST.get('budget_inr', '10000').strip() or '10000'
        days_raw = request.POST.get('duration_days', '3').strip() or '3'
        pax_raw = request.POST.get('travellers', '2').strip() or '2'
        accomm_raw = request.POST.get('accommodation_budget', '0').strip() or '0'
        travel_type = request.POST.get('travel_type', 'FRIENDS')
        interests = request.POST.getlist('preferred_categories')
        save_flag = request.POST.get('save_trip') == '1'
        custom_title = request.POST.get('title', '').strip() or None

        try:
            budget_inr = Decimal(budget_raw)
            accomm_inr = Decimal(accomm_raw)
            days = int(days_raw)
            pax = int(pax_raw)
        except (InvalidOperation, ValueError):
            messages.error(request, 'Please enter valid numeric values for budget, duration, and travellers.')
            return render(request, 'recommendations/trip_suggestor.html', {'category_choices': PREFERENCE_CATEGORY_CHOICES, 'pref': pref})

        suggestion = TripSuggestionService.build_trip_suggestion(
            user=request.user,
            starting_location_name=origin,
            budget_inr=budget_inr,
            duration_days=days,
            travellers=pax,
            preferred_categories=interests or (pref.preferred_categories if pref else ['hill-stations', 'nature-photography']),
            travel_type=travel_type,
            save_trip=save_flag,
            title=custom_title,
            accommodation_budget=accomm_inr,
        )

        if save_flag and suggestion.get('saved_trip'):
            messages.success(request, f"Saved AI itinerary '{suggestion['saved_trip'].title}' to My Trips!")
            return redirect('destinations:trip_detail', trip_id=suggestion['saved_trip'].id)

    return render(request, 'recommendations/trip_suggestor.html', {
        'pref': pref,
        'category_choices': PREFERENCE_CATEGORY_CHOICES,
        'suggestion': suggestion,
    })


@login_required(login_url='accounts:login')
def chatbot_page_view(request):
    """Dedicated Kerala Smart Travel Assistant chat interface strictly for authenticated tourists."""
    sess = _get_or_create_chat_session(request)
    history = sess.messages.all().order_by('created_at')[:50]
    return render(request, 'recommendations/chatbot.html', {
        'chat_session': sess,
        'chat_history': history,
    })


@require_POST
def api_chatbot_message(request):
    """
    Rate-limited, CSRF-protected, login-required, database-grounded chatbot endpoint.
    Never leaks private user data across accounts or mutates Destination records.
    """
    if not request.user.is_authenticated:
        return JsonResponse({
            'status': 'error',
            'message': 'Authentication required. Please log in to access the AI Travel Assistant.',
            'login_required': True,
        }, status=401)

    rate_id = f"u_{request.user.id}"
    rate_key = f'chatbot_rl_{rate_id}'
    limit = int(getattr(settings, 'CHATBOT_RATE_LIMIT_PER_MIN', 25))
    cur_count = cache.get(rate_key, 0)
    if cur_count >= limit:
        return JsonResponse({
            'status': 'error',
            'reply': 'Rate limit exceeded. Please wait a minute before sending more messages.',
        }, status=429)
    cache.set(rate_key, cur_count + 1, 60)

    try:
        payload = json.loads(request.body.decode('utf-8'))
        message_text = str(payload.get('message', '')).strip()[:600]
        lat = payload.get('lat')
        lng = payload.get('lng')
        f_lat = float(lat) if lat not in (None, '') else None
        f_lng = float(lng) if lng not in (None, '') else None
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON chat payload.'}, status=400)

    if not message_text:
        return JsonResponse({'status': 'error', 'message': 'Please enter a message.'}, status=400)

    sess = _get_or_create_chat_session(request)
    ChatMessage.objects.create(session=sess, sender=ChatMessage.SenderRole.USER, message=message_text)

    res = TourismChatbotService.process_query(message_text, user=request.user, lat=f_lat, lng=f_lng)
    ChatMessage.objects.create(
        session=sess,
        sender=ChatMessage.SenderRole.ASSISTANT,
        message=res['reply'],
        retrieved_destination_ids=res.get('retrieved_ids', []),
        provider_used=res.get('provider_used', 'grounded_db'),
        is_grounded=res.get('is_grounded', True),
    )

    return JsonResponse({
        'status': 'success',
        'reply': res['reply'],
        'cards': res.get('cards', []),
        'needs_gps': res.get('needs_gps', False),
        'provider_used': res.get('provider_used', 'grounded_db'),
    })


@staff_member_required
def admin_recommendation_analytics_view(request):
    """
    Staff-only AI Recommendation & Chatbot monitoring dashboard.
    Displays popularity, feedback aggregates, incomplete data metrics, and configurable ranking weights.
    """
    cfg = RecommendationConfig.get_active()
    if request.method == 'POST':
        try:
            cfg.weight_interest = max(0.0, float(request.POST.get('weight_interest', cfg.weight_interest)))
            cfg.weight_category = max(0.0, float(request.POST.get('weight_category', cfg.weight_category)))
            cfg.weight_distance = max(0.0, float(request.POST.get('weight_distance', cfg.weight_distance)))
            cfg.weight_budget = max(0.0, float(request.POST.get('weight_budget', cfg.weight_budget)))
            cfg.weight_season = max(0.0, float(request.POST.get('weight_season', cfg.weight_season)))
            cfg.weight_accessibility = max(0.0, float(request.POST.get('weight_accessibility', cfg.weight_accessibility)))
            cfg.weight_rating = max(0.0, float(request.POST.get('weight_rating', cfg.weight_rating)))
            cfg.weight_feedback = max(0.0, float(request.POST.get('weight_feedback', cfg.weight_feedback)))
            cfg.updated_by = request.user
            cfg.save()
            cache.clear()
            messages.success(request, 'Updated hybrid recommendation ranking weights cleanly.')
        except ValueError:
            messages.error(request, 'All weights must be valid numeric floats.')
        return redirect('recommendations:admin_analytics')

    top_recommended = (
        RecommendationHistory.objects.values('destination__name', 'destination__district__name')
        .annotate(cnt=Count('id'), avg_score=Avg('score'))
        .order_by('-cnt')[:10]
    )
    feedback_summary = list(
        TouristFeedback.objects.values('feedback_type').annotate(cnt=Count('id')).order_by('-cnt')
    )
    popular_cats = {}
    for pref in TouristPreference.objects.all():
        for slug in (pref.preferred_categories or []):
            popular_cats[slug] = popular_cats.get(slug, 0) + 1
    popular_cats_sorted = sorted(popular_cats.items(), key=lambda x: -x[1])

    audit = build_destination_audit_report()
    return render(request, 'recommendations/admin_analytics.html', {
        'cfg': cfg,
        'total_preferences': TouristPreference.objects.count(),
        'total_reco_logs': RecommendationHistory.objects.count(),
        'total_chat_sessions': ChatSession.objects.count(),
        'total_chat_messages': ChatMessage.objects.count(),
        'top_recommended': top_recommended,
        'feedback_summary': feedback_summary,
        'popular_categories': popular_cats_sorted,
        'audit_kpis': audit['kpis'],
    })
