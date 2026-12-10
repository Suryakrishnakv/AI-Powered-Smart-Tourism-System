import json
from decimal import Decimal, InvalidOperation
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_POST
from destinations.audit import build_destination_audit_report
from destinations.models import Category, CoordinateAuditLog, Destination, District
from destinations.services.routing import validate_coordinate_pair


@staff_member_required
@require_GET
def admin_map_management_view(request):
    """
    Authorized staff-only interactive GPS & destination quality inspection workspace.
    Allows inspecting duplicate pins, missing coords, out-of-district polygons, and
    editing coordinates with mandatory audit logging (never auto-verifies destinations).
    """
    districts = District.objects.all().order_by('name')
    categories = Category.objects.all().order_by('name')
    audit = build_destination_audit_report()
    audit_by_id = {row['destination'].id: row for row in audit['filtered_rows']}

    dests = Destination.objects.select_related('district', 'category').all().order_by('district__name', 'name')
    markers = []
    for d in dests:
        if d.latitude is None or d.longitude is None:
            continue
        info = audit_by_id.get(d.id, {})
        markers.append({
            'id': d.id,
            'name': d.name,
            'district': d.district.name,
            'district_slug': d.district.slug,
            'category': d.category.name,
            'category_slug': d.category.slug,
            'lat': float(d.latitude),
            'lng': float(d.longitude),
            'verification_status': d.verification_status,
            'coordinate_source': d.coordinate_source,
            'coordinate_precision': d.coordinate_precision,
            'source_url': d.source_url,
            'last_verified_date': d.last_verified_date.isoformat() if d.last_verified_date else '',
            'updated_at': d.updated_at.strftime('%Y-%m-%d %H:%M'),
            'issues': info.get('issues', []),
        })

    recent_logs = CoordinateAuditLog.objects.select_related('destination', 'changed_by')[:20]

    return render(request, 'destinations/admin_map_manager.html', {
        'districts': districts,
        'categories': categories,
        'markers_json': json.dumps(markers),
        'kpis': audit['kpis'],
        'recent_logs': recent_logs,
    })


@staff_member_required
@require_POST
def admin_update_coordinates_api(request):
    """
    Updates destination coordinates with mandatory audit reason and preserves current verification status
    (never automatically marks PENDING/EXPIRED records as VERIFIED).
    """
    try:
        payload = json.loads(request.body.decode('utf-8'))
        dest_id = int(payload.get('destination_id'))
        lat = Decimal(str(payload.get('latitude')))
        lng = Decimal(str(payload.get('longitude')))
    except (ValueError, TypeError, InvalidOperation, json.JSONDecodeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid destination_id or coordinate format.'}, status=400)

    ok, _, err = validate_coordinate_pair(lat, lng)
    if not ok:
        return JsonResponse({'status': 'error', 'message': err}, status=400)

    reason = (payload.get('reason') or '').strip()
    source = (payload.get('coordinate_source') or '').strip()
    precision = (payload.get('coordinate_precision') or 'EXACT_ENTRANCE').strip()
    if len(reason) < 5:
        return JsonResponse({'status': 'error', 'message': 'Please provide a brief verification reason (min 5 chars).'}, status=400)

    dest = get_object_or_404(Destination, id=dest_id)
    old_lat, old_lng = dest.latitude, dest.longitude
    dest.latitude = lat.quantize(Decimal('0.000001'))
    dest.longitude = lng.quantize(Decimal('0.000001'))
    if source:
        dest.coordinate_source = source[:150]
    if precision in dict(Destination._meta.get_field('coordinate_precision').choices):
        dest.coordinate_precision = precision
    dest.save(update_fields=['latitude', 'longitude', 'coordinate_source', 'coordinate_precision', 'updated_at'])

    CoordinateAuditLog.objects.create(
        destination=dest,
        changed_by=request.user,
        old_latitude=old_lat,
        old_longitude=old_lng,
        new_latitude=dest.latitude,
        new_longitude=dest.longitude,
        reason=reason[:255],
        source=dest.coordinate_source[:150],
    )

    return JsonResponse({
        'status': 'success',
        'message': f"Updated coordinates for '{dest.name}' and logged in CoordinateAuditLog (verification status unchanged: {dest.verification_status}).",
        'latitude': float(dest.latitude),
        'longitude': float(dest.longitude),
        'verification_status': dest.verification_status,
    })
