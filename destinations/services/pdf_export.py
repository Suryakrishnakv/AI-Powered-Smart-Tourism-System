from io import BytesIO


def _inr(amount):
    if amount is None:
        return 'Not Available'
    return f'Rs. {amount:,.2f}'


def _safe(text):
    """Ensure clean ASCII/Latin-friendly display for standard ReportLab PDF fonts."""
    return (
        str(text or '')
        .replace('₹', 'Rs. ')
        .replace('–', '-')
        .replace('—', '-')
        .replace('\u2022', '*')
    )


def generate_trip_pdf_bytes(trip, expenses):
    """
    Generates a cleanly formatted multi-page printable PDF itinerary for a SavedTrip.
    Does not expose tourist user email, phone number, or credentials.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=_safe(trip.title),
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'TripTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#074732'),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        'SectionHead',
        parent=styles['Heading2'],
        fontSize=12.5,
        textColor=colors.HexColor('#0b6e4f'),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=9.2, leading=12.5)
    warn_style = ParagraphStyle(
        'Warn', parent=styles['Normal'], fontSize=8.5, textColor=colors.HexColor('#9a3412'), leading=11.5
    )

    elements = []
    elements.append(Paragraph(_safe(trip.title), title_style))
    dates_text = (
        f'{trip.start_date.strftime("%d %b %Y")} to {trip.end_date.strftime("%d %b %Y")}'
        if trip.start_date and trip.end_date
        else f'{trip.duration_days} Day(s) (Dates Flexible)'
    )
    meta_rows = [
        ['Travel Dates:', _safe(dates_text), 'Travellers:', str(trip.number_of_travellers)],
        ['Starting Point:', _safe(trip.starting_location_name or 'Kochi'), 'Travel Mode:', _safe(trip.get_travel_mode_display())],
        ['Total Road Dist.:', f'{trip.total_distance_km} km', 'Est. Drive Time:', f'{trip.estimated_duration_min} mins'],
        ['Trip Budget:', _inr(trip.total_budget), 'Status:', _safe(trip.get_trip_status_display())],
    ]
    meta_table = Table(meta_rows, colWidths=[30 * mm, 62 * mm, 30 * mm, 55 * mm])
    meta_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f7faf8')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 4 * mm))

    # Day-wise schedule
    elements.append(Paragraph('Day-Wise Itinerary Schedule', h2_style))
    days = trip.days.prefetch_related('stops__destination__district').order_by('day_number')
    if not days:
        elements.append(Paragraph('No stops scheduled yet.', body_style))
    for day in days:
        date_tag = f' ({day.planned_date.strftime("%a, %d %b %Y")})' if day.planned_date else ''
        elements.append(Paragraph(
            f'<b>Day {day.day_number}{_safe(date_tag)}</b> | Distance: {day.distance_km} km | '
            f'Drive: {day.travel_duration_min} mins | Overnight: {_safe(day.overnight_area)}',
            body_style,
        ))
        if day.summary_notes:
            elements.append(Paragraph(f'<i>Route note: {_safe(day.summary_notes)}</i>', body_style))

        stop_rows = [['#', 'Destination & District', 'Time Window', 'Leg', 'Alerts / Verification']]
        stops = day.stops.select_related('destination', 'destination__district').order_by('day_stop_order', 'stop_order')
        for s in stops:
            tw = (
                f'{s.planned_arrival_time.strftime("%I:%M %p")} - {s.planned_departure_time.strftime("%I:%M %p")}'
                if s.planned_arrival_time and s.planned_departure_time
                else f'{s.visit_duration_min} mins'
            )
            warn = _safe(s.schedule_warning or 'Verified schedule ok')
            stop_rows.append([
                str(s.day_stop_order),
                Paragraph(f'<b>{_safe(s.destination.name)}</b><br/>{_safe(s.destination.district.name)}', body_style),
                tw,
                f'{s.leg_distance_km} km\n{s.leg_duration_min}m',
                Paragraph(warn, warn_style if s.schedule_warning else body_style),
            ])
        if len(stop_rows) > 1:
            t = Table(stop_rows, colWidths=[8 * mm, 52 * mm, 33 * mm, 20 * mm, 64 * mm])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b6e4f')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8.2),
                ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('PADDING', (0, 0), (-1, -1), 4),
            ]))
            elements.append(t)
        elements.append(Spacer(1, 3 * mm))

    # Permit & Entry Fee Checklist
    elements.append(Paragraph('Permit & Entry Fee Checklist', h2_style))
    chk_rows = [['Destination', 'Permit Req.', 'Authority / Docs', 'Entry Fee', 'Fee Status']]
    for item in expenses.get('checklist', []):
        chk_rows.append([
            Paragraph(_safe(item['destination_name']), body_style),
            _safe(item['permit_required']),
            Paragraph(_safe(item['issuing_authority'] or '-'), body_style),
            Paragraph(_safe(item['entry_fee_text']), body_style),
            _safe(item['fee_status']),
        ])
    if len(chk_rows) > 1:
        ct = Table(chk_rows, colWidths=[45 * mm, 22 * mm, 45 * mm, 42 * mm, 23 * mm])
        ct.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#074732')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(ct)
    elements.append(Spacer(1, 3 * mm))

    # Multi-Modal Transport Segments (Phase 4)
    seg_summary = expenses.get('segment_summary')
    if seg_summary and seg_summary.get('segments'):
        elements.append(Paragraph('Multi-Modal Transport Plan & Segments', h2_style))
        seg_rows = [['Leg', 'Mode', 'Route', 'Basis', 'Group Cost']]
        for seg in seg_summary['segments']:
            cost_str = _inr(seg['group_total']) if seg.get('group_total') is not None else 'Unavailable'
            seg_rows.append([
                str(seg['segment_order']),
                _safe(seg['mode_label']),
                Paragraph(_safe(f"{seg['origin_label']} -> {seg['destination_label']}"), body_style),
                _safe(seg['fare_basis']),
                cost_str,
            ])
        st = Table(seg_rows, colWidths=[10 * mm, 28 * mm, 76 * mm, 33 * mm, 30 * mm])
        st.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(st)
        elements.append(Spacer(1, 3 * mm))

    # Verified Accommodation Plan (Phase 5)
    stay_summary = expenses.get('stay_summary')
    if stay_summary and stay_summary.get('stays'):
        elements.append(Paragraph('Planned Accommodations (Verified Stays)', h2_style))
        stay_rows = [['Property', 'Category / District', 'Stay Window', 'Rooms x Nights', 'Stay Cost']]
        for st_row in stay_summary['stays']:
            win = (
                f"{st_row['check_in_date']} to {st_row['check_out_date']}"
                if st_row.get('check_in_date') and st_row.get('check_out_date')
                else f"Day {st_row['start_day_number']} - Day {st_row['end_day_number']}"
            )
            cost_str = _inr(st_row['total_stay_cost']) if st_row.get('total_stay_cost') is not None else 'Not entered'
            stay_rows.append([
                Paragraph(_safe(st_row['accommodation_name']), body_style),
                _safe(f"{st_row['category']} ({st_row['district']})"),
                _safe(win),
                f"{st_row['rooms_count']}R x {st_row['nights_count']}N",
                cost_str,
            ])
        ac_tbl = Table(stay_rows, colWidths=[52 * mm, 42 * mm, 36 * mm, 24 * mm, 23 * mm])
        ac_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b6e4f')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(ac_tbl)
        elements.append(Spacer(1, 3 * mm))

    # Expense Summary
    elements.append(Paragraph('Trip Expense Summary (Transparent Estimates)', h2_style))
    exp_rows = [
        ['Confirmed Entry Fees:', _inr(expenses['confirmed_entry_total'])],
        ['Estimated Entry Fees:', _inr(expenses['estimated_entry_total'])],
        ['Known Permit / Activity Charges:', _inr(expenses['permit_charges_known'] + expenses['activity_charges_known'])],
        ['Estimated Transport Cost:', f"{_inr(expenses['transport_cost'])} ({_safe(expenses['transport_note'])})"],
        ['Accommodation Estimate:', _inr(expenses['accommodation_cost']) if expenses['accommodation_cost'] > 0 else 'Not entered (depends on hotel selection)'],
        ['Total Estimated Trip Cost:', _inr(expenses['total_estimated_cost'])],
        ['Estimated Cost Per Traveller:', _inr(expenses['cost_per_traveller'])],
        ['Budget Remaining:', _inr(expenses['budget_remaining']) if expenses['budget_remaining'] is not None else 'No budget ceiling set'],
    ]
    et = Table(exp_rows, colWidths=[58 * mm, 119 * mm])
    et.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('PADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(et)
    elements.append(Spacer(1, 3 * mm))

    # Kerala Emergency & Tourism Assistance
    elements.append(Paragraph('Kerala Emergency & Official Tourist Support', h2_style))
    elements.append(Paragraph(
        'Emergency Helpline (Police / Fire / Ambulance): <b>112</b> | '
        'Kerala Tourism 24x7 Toll-Free: <b>1800-425-4747</b> | '
        'Tourist Information Desk: <b>+91 471 2321132</b> (keralatourism.org). '
        'Road route durations are non-live-traffic estimates unless real-time traffic routing is explicitly enabled.',
        body_style,
    ))

    doc.build(elements)
    return buffer.getvalue()
