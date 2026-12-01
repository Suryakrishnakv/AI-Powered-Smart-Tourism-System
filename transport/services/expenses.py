from decimal import Decimal

from destinations.models import SavedTrip
from transport.models import DataBasisChoices, FareScopeChoices, TransportMode


def calculate_segment_transport_summary(trip):
    """
    Calculate verified, historical, estimated, and user-entered transport expenses across SavedTrip
    segments, strictly respecting PER_PERSON vs PER_VEHICLE scope and flagging missing prices.
    """
    travellers = max(1, int(trip.number_of_travellers or 1))
    segments = list(
        trip.transport_segments.select_related('origin_hub', 'destination_hub', 'transport_route')
        .order_by('segment_order', 'id')
    )

    by_mode = {}
    confirmed_or_official = Decimal('0.00')
    manual_or_estimated = Decimal('0.00')
    missing_fare_segments = []
    rows = []

    for seg in segments:
        total_grp = seg.total_group_fare(travellers)
        rows.append({
            'id': seg.id,
            'segment_order': seg.segment_order,
            'mode': seg.mode,
            'mode_label': seg.get_mode_display(),
            'origin_label': seg.origin_label,
            'destination_label': seg.destination_label,
            'distance_km': float(seg.distance_km) if seg.distance_km is not None else None,
            'distance_basis_label': seg.get_distance_basis_display(),
            'duration_min': seg.duration_min,
            'fare_amount': float(seg.fare_amount) if seg.fare_amount is not None else None,
            'fare_basis': seg.fare_basis,
            'fare_basis_label': seg.get_fare_basis_display(),
            'charge_scope': seg.charge_scope,
            'charge_scope_label': seg.get_charge_scope_display(),
            'group_total': total_grp,
            'provider_name': seg.provider_name,
            'booking_url': seg.booking_url,
            'notes': seg.notes,
        })

        if total_grp is None:
            missing_fare_segments.append(f'{seg.origin_label} -> {seg.destination_label} ({seg.get_mode_display()})')
            continue

        by_mode.setdefault(seg.mode, {'label': seg.get_mode_display(), 'total': Decimal('0.00')})
        by_mode[seg.mode]['total'] += total_grp

        if seg.fare_basis in (DataBasisChoices.OFFICIAL_SCHEDULE, DataBasisChoices.LIVE, DataBasisChoices.HISTORICAL_FARE):
            confirmed_or_official += total_grp
        else:
            manual_or_estimated += total_grp

    segment_total = (confirmed_or_official + manual_or_estimated).quantize(Decimal('0.01'))
    per_person_segments = (segment_total / travellers).quantize(Decimal('0.01')) if segments else Decimal('0.00')

    return {
        'has_segments': bool(segments),
        'segments_count': len(segments),
        'segments': rows,
        'travellers': travellers,
        'by_mode': [
            {'mode': k, 'label': v['label'], 'total': v['total'].quantize(Decimal('0.01'))}
            for k, v in by_mode.items()
        ],
        'official_or_historical_total': confirmed_or_official.quantize(Decimal('0.01')),
        'manual_or_estimated_total': manual_or_estimated.quantize(Decimal('0.01')),
        'total_group_transport_cost': segment_total,
        'transport_cost_per_person': per_person_segments,
        'missing_fare_count': len(missing_fare_segments),
        'missing_fare_segments': missing_fare_segments,
    }
