import datetime
from decimal import Decimal
from destinations.models import Destination, SavedTrip
from destinations.services.itinerary import (
    KERALA_CITY_COORDS,
    calculate_trip_expenses,
    generate_smart_itinerary,
)
from recommendations.services.recommender import RecommendationService


class TripSuggestionService:
    """
    Combines Phase 3 AI destination recommendations with Phase 2 itinerary generation,
    routing distances, operating closure alerts, and transparent expense estimation.
    """

    @staticmethod
    def build_trip_suggestion(
        user,
        starting_location_name='Kochi (Ernakulam)',
        start_lat=None,
        start_lng=None,
        budget_inr=Decimal('10000.00'),
        duration_days=3,
        travellers=2,
        preferred_categories=None,
        travel_type='FRIENDS',
        save_trip=False,
        title=None,
        accommodation_budget=Decimal('0.00'),
    ):
        duration_days = max(1, min(14, int(duration_days or 3)))
        travellers = max(1, int(travellers or 2))
        budget_inr = max(Decimal('0.00'), Decimal(str(budget_inr or 0)))

        # Resolve starting coordinates
        if start_lat is None or start_lng is None:
            s_key = (starting_location_name or 'kochi').strip().lower()
            coords = KERALA_CITY_COORDS.get(s_key)
            if not coords:
                for label, c in KERALA_CITY_COORDS.items():
                    if label in s_key:
                        coords = c
                        break
            if coords:
                start_lat, start_lng = coords
            else:
                start_lat, start_lng = 9.9312, 76.2673

        # Reasonable max radius scaled smoothly by trip days so we don't propose impossible road sprints
        max_km = min(320.0, max(60.0, duration_days * 115.0))
        rec = RecommendationService.get_recommendations(
            user=user,
            include_pending=False,
            override_params={
                'preferred_categories': preferred_categories or ['hill-stations', 'nature-photography'],
                'budget_inr': float(budget_inr),
                'duration_days': duration_days,
                'max_distance_km': max_km,
                'travel_type': travel_type,
                'lat': start_lat,
                'lng': start_lng,
                'starting_location_name': starting_location_name,
            },
            use_cache=False,
        )

        # Pick geographically coherent candidates within ~120 km of the anchor top pick
        ranked = rec.get('top_recommendations') or []
        limitations = []
        if not ranked:
            return {
                'status': 'warning',
                'advice': ['No verified destinations matched the selected region/distance. Try widening your distance preference.'],
                'saved_trip': None,
                'preview': None,
            }

        anchor = ranked[0]
        target_stops_count = min(len(ranked), max(1, duration_days * 3))
        chosen_ids = [r['id'] for r in ranked[:target_stops_count]]

        dests_map = {
            d.id: d
            for d in Destination.objects.filter(id__in=chosen_ids).select_related(
                'district', 'category', 'operating_schedule', 'permit_detail', 'fee_detail'
            )
        }
        chosen_dests = [dests_map[did] for did in chosen_ids if did in dests_map]

        start_date = datetime.date.today() + datetime.timedelta(days=7)
        end_date = start_date + datetime.timedelta(days=duration_days - 1)
        trip_title = title or f"AI Suggested {duration_days}-Day Kerala Trip from {starting_location_name}"

        # Use an actual temporary/persisted SavedTrip when save_trip=True; else clean ephemeral preview
        if save_trip and user is not None and getattr(user, 'is_authenticated', False):
            trip = SavedTrip.objects.create(
                user=user,
                title=trip_title[:200],
                starting_location_name=starting_location_name,
                starting_latitude=Decimal(f'{float(start_lat):.6f}'),
                starting_longitude=Decimal(f'{float(start_lng):.6f}'),
                start_date=start_date,
                end_date=end_date,
                number_of_travellers=travellers,
                total_budget=budget_inr,
                estimated_accommodation_cost=accommodation_budget,
                travel_preferences=', '.join(preferred_categories or []),
                travel_mode=SavedTrip.TravelMode.DRIVING,
                trip_status=SavedTrip.TripStatus.DRAFT,
            )
            itinerary_res = generate_smart_itinerary(trip, chosen_dests, optimize=True)
            expenses = itinerary_res['expenses']
            days_qs = trip.days.prefetch_related('stops__destination__district').order_by('day_number')
            days_preview = [
                {
                    'day_number': day.day_number,
                    'planned_date': day.planned_date.strftime('%a, %d %b %Y') if day.planned_date else f'Day {day.day_number}',
                    'distance_km': float(day.distance_km),
                    'duration_min': day.travel_duration_min,
                    'overnight_area': day.overnight_area,
                    'stops': [
                        {
                            'name': s.destination.name,
                            'district': s.destination.district.name,
                            'arrival': s.planned_arrival_time.strftime('%I:%M %p') if s.planned_arrival_time else 'Flexible',
                            'departure': s.planned_departure_time.strftime('%I:%M %p') if s.planned_departure_time else 'Flexible',
                            'warning': s.schedule_warning,
                            'detail_url': s.destination.get_absolute_url(),
                        }
                        for s in day.stops.all().order_by('day_stop_order')
                    ],
                }
                for day in days_qs
            ]
            advice = list(itinerary_res.get('advice', []))
            saved_trip = trip
        else:
            # Non-destructive dry run: compute day split & cost without touching SavedTrip table unless user saves
            saved_trip = None
            from destinations.services.routing import calculate_haversine_km, local_nearest_two_opt
            pts = [(float(start_lat), float(start_lng))] + [(float(d.latitude), float(d.longitude)) for d in chosen_dests]
            order = local_nearest_two_opt(pts)
            ordered = [chosen_dests[i - 1] for i in order[1:]]
            per_day = max(1, min(3, (len(ordered) + duration_days - 1) // duration_days))
            days_preview = []
            idx = 0
            prev_pt = (float(start_lat), float(start_lng))
            total_km = 0.0
            confirmed_entry = Decimal('0.00')
            estimated_entry = Decimal('0.00')
            unknown_fees = 0

            for day_no in range(1, duration_days + 1):
                slice_dests = ordered[idx:idx + per_day]
                idx += per_day
                if not slice_dests:
                    continue
                day_km = 0.0
                day_stops = []
                for d in slice_dests:
                    d_km = round(calculate_haversine_km(prev_pt[0], prev_pt[1], float(d.latitude), float(d.longitude)) * 1.35, 1)
                    day_km += d_km
                    prev_pt = (float(d.latitude), float(d.longitude))
                    fee_obj = getattr(d, 'fee_detail', None)
                    if fee_obj and fee_obj.adult_fee is not None:
                        tot = fee_obj.adult_fee * travellers
                        if fee_obj.fee_status == 'CONFIRMED':
                            confirmed_entry += tot
                        else:
                            estimated_entry += tot
                    else:
                        unknown_fees += 1
                    day_stops.append({
                        'id': d.id,
                        'name': d.name,
                        'district': d.district.name,
                        'opening_hours': d.opening_hours or 'Information not available',
                        'entry_fee': d.entry_fee or 'Information not available',
                        'warning': d.weekly_closing_day if (d.weekly_closing_day and 'none' not in d.weekly_closing_day.lower()) else '',
                        'detail_url': d.get_absolute_url(),
                    })
                total_km += day_km
                days_preview.append({
                    'day_number': day_no,
                    'distance_km': round(day_km, 1),
                    'duration_min': max(20, int(round((day_km / 38.0) * 60))),
                    'overnight_area': f"{slice_dests[-1].village_locality or slice_dests[-1].district.name}, {slice_dests[-1].district.name}",
                    'stops': day_stops,
                })

            transport_est = (Decimal(f'{total_km:.2f}') * Decimal('14.00')).quantize(Decimal('0.01'))
            tot_cost = (transport_est + confirmed_entry + estimated_entry + accommodation_budget).quantize(Decimal('0.01'))
            expenses = {
                'confirmed_entry_total': confirmed_entry.quantize(Decimal('0.01')),
                'estimated_entry_total': estimated_entry.quantize(Decimal('0.01')),
                'transport_cost': transport_est,
                'accommodation_cost': accommodation_budget,
                'unknown_fee_count': unknown_fees,
                'total_estimated_cost': tot_cost,
                'cost_per_traveller': (tot_cost / travellers).quantize(Decimal('0.01')),
                'total_budget': budget_inr,
                'budget_remaining': (budget_inr - tot_cost).quantize(Decimal('0.01')),
                'budget_exceeded': tot_cost > budget_inr,
            }
            advice = []

        if accommodation_budget == 0:
            limitations.append(
                'Verified hotel room rates and availability are not stored in the database; accommodation cost is excluded unless you specify a stay budget.'
            )
        if expenses.get('budget_exceeded'):
            limitations.append(
                f"Estimated transport + known entry fees (₹{expenses['total_estimated_cost']}) exceed your ₹{budget_inr} budget. "
                "Consider reducing travel distance, selecting fewer distant stops, or choosing public transit."
            )

        return {
            'status': 'success',
            'saved_trip': saved_trip,
            'trip_title': trip_title,
            'destination_ids': chosen_ids,
            'starting_location_name': starting_location_name,
            'duration_days': duration_days,
            'travellers': travellers,
            'days': days_preview,
            'expenses': expenses,
            'advice': advice + limitations,
            'anchor_destination': anchor['name'],
        }
