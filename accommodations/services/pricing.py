from decimal import Decimal

from accommodations.models import TripAccommodation


def calculate_trip_accommodation_summary(trip):
    """
    Compute stay expenses across TripAccommodation records linked to a SavedTrip.
    Prevents double-counting by honoring TOTAL_BOOKING vs nightly scopes and flags missing amounts.
    """
    travellers = max(1, int(trip.number_of_travellers or 1))
    stays = list(
        trip.accommodation_stays.select_related('accommodation__district', 'accommodation__category', 'room_type')
        .order_by('start_day_number', 'id')
    )

    total_cost = Decimal('0.00')
    total_nights = 0
    missing_cost_count = 0
    rows = []

    for stay in stays:
        subtotal = stay.total_stay_cost(travellers=travellers)
        per_night = stay.cost_per_night(travellers=travellers)
        total_nights += max(1, int(stay.nights_count or 1))
        if subtotal is None:
            missing_cost_count += 1
        else:
            total_cost += subtotal

        rows.append({
            'id': stay.id,
            'accommodation_id': stay.accommodation_id,
            'accommodation_name': stay.accommodation.name,
            'accommodation_slug': stay.accommodation.slug,
            'district': stay.accommodation.district.name,
            'category': stay.accommodation.category.name,
            'room_type_name': stay.room_type.room_name if stay.room_type else 'Standard / Selected on Portal',
            'check_in_date': stay.check_in_date.isoformat() if stay.check_in_date else None,
            'check_out_date': stay.check_out_date.isoformat() if stay.check_out_date else None,
            'start_day_number': stay.start_day_number,
            'end_day_number': stay.end_day_number,
            'nights_count': stay.nights_count,
            'rooms_count': stay.rooms_count,
            'pricing_scope': stay.pricing_scope,
            'pricing_scope_label': stay.get_pricing_scope_display(),
            'entered_cost': float(stay.entered_cost) if stay.entered_cost is not None else None,
            'total_stay_cost': subtotal,
            'cost_per_night': per_night,
            'booking_url': stay.accommodation.booking_url or stay.accommodation.official_website,
            'notes': stay.notes,
        })

    total_cost = total_cost.quantize(Decimal('0.01'))
    avg_per_night = (total_cost / total_nights).quantize(Decimal('0.01')) if total_nights > 0 else Decimal('0.00')
    per_traveller = (total_cost / travellers).quantize(Decimal('0.01')) if stays else Decimal('0.00')

    return {
        'has_stays': bool(stays),
        'stays_count': len(stays),
        'total_nights': total_nights,
        'stays': rows,
        'total_accommodation_cost': total_cost,
        'cost_per_night': avg_per_night,
        'cost_per_traveller': per_traveller,
        'missing_cost_count': missing_cost_count,
    }
