from functools import wraps
import json

from django.contrib import messages
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from analytics.models import AdminAuditLog
from analytics.services.data_quality import (
    apply_safe_destination_correction,
    build_comprehensive_quality_center,
)
from analytics.services.health import get_system_health_status
from analytics.services.metrics import (
    get_executive_dashboard_metrics,
    get_unified_admin_map_payload,
)
from analytics.services.reports import (
    REPORT_LABELS,
    build_report_dataset,
    export_report_csv,
    export_report_pdf,
    export_report_xlsx,
)
from core.models import VerificationStatus
from destinations.models import Category, Destination, District, StateOrUT


def _resolve_admin_scope(user, req_state='', req_district=''):
    """Enforce Super Admin, State Admin, and District Admin RBAC scopes cleanly."""
    if user.is_superuser:
        return 'SUPER_ADMIN', req_state, req_district, None
    scope = getattr(user, 'admin_scope', None)
    if not scope or scope.role_level == 'SUPER_ADMIN':
        return 'SUPER_ADMIN', req_state, req_district, scope
    if scope.role_level == 'STATE_ADMIN' and scope.assigned_state_id:
        locked_state = scope.assigned_state.slug
        if req_district and not District.objects.filter(slug=req_district, state=scope.assigned_state).exists():
            req_district = ''
        return 'STATE_ADMIN', locked_state, req_district, scope
    if scope.role_level == 'DISTRICT_ADMIN' and scope.assigned_district_id:
        locked_dist = scope.assigned_district.slug
        locked_state = scope.assigned_district.state.slug if scope.assigned_district.state_id else ''
        return 'DISTRICT_ADMIN', locked_state, locked_dist, scope
    return 'SUPER_ADMIN', req_state, req_district, scope


def _client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def admin_page_required(view_func):
    """Enforce authenticated staff access; return explicit 403 Forbidden for non-staff tourists."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"/accounts/login/?next={request.path}")
        if not request.user.is_staff:
            return HttpResponseForbidden('403 Forbidden — Authorized Kerala Tourism administrators only.')
        return view_func(request, *args, **kwargs)
    return _wrapped


def admin_api_required(view_func):
    """JSON API staff guard: 401 when unauthenticated, 403 when non-staff."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
        if not request.user.is_staff:
            return JsonResponse({'status': 'error', 'message': 'Administrator permissions required.'}, status=403)
        return view_func(request, *args, **kwargs)
    return _wrapped


@admin_page_required
@require_GET
def admin_dashboard_view(request):
    """Executive Admin Command Center enforcing Super/State/District Admin scopes."""
    role_level, scoped_state, scoped_dist, scope_obj = _resolve_admin_scope(request.user)
    metrics = get_executive_dashboard_metrics(district_slug=scoped_dist, state_slug=scoped_state)
    return render(request, 'analytics/dashboard.html', {
        'metrics': metrics,
        'role_level': role_level,
        'scope_obj': scope_obj,
        'metrics_json': json.dumps({
            'verification_distribution': metrics['destinations']['verification_distribution'],
            'district_analytics': metrics['district_analytics'],
            'state_analytics': metrics['national']['state_analytics'][:18],
            'monthly_registrations': metrics['tourists']['monthly_registrations'],
            'monthly_trips': metrics['trips']['monthly_trips'],
        }),
    })


@admin_page_required
@require_GET
def kerala_analytics_view(request):
    """All-India & 14-District Kerala Analytics with State/District/Category/Date filters & Chart.js."""
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    state_slug = request.GET.get('state', '').strip()
    district_slug = request.GET.get('district', '').strip()
    category_slug = request.GET.get('category', '').strip()

    role_level, state_slug, district_slug, scope_obj = _resolve_admin_scope(request.user, state_slug, district_slug)

    metrics = get_executive_dashboard_metrics(
        date_from=date_from, date_to=date_to, district_slug=district_slug,
        category_slug=category_slug, state_slug=state_slug,
    )
    return render(request, 'analytics/kerala_analytics.html', {
        'metrics': metrics,
        'role_level': role_level,
        'scope_obj': scope_obj,
        'metrics_json': json.dumps({
            'verification_distribution': metrics['destinations']['verification_distribution'],
            'category_distribution': metrics['destinations']['category_distribution'],
            'district_analytics': metrics['district_analytics'],
            'state_analytics': metrics['national']['state_analytics'],
            'monthly_registrations': metrics['tourists']['monthly_registrations'],
            'monthly_trips': metrics['trips']['monthly_trips'],
        }),
        'states': StateOrUT.objects.all().order_by('name'),
        'districts': District.objects.select_related('state').filter(state__slug=state_slug) if state_slug else District.objects.select_related('state').all().order_by('name'),
        'categories': Category.objects.all().order_by('name'),
    })


@admin_api_required
@require_GET
def api_analytics_summary(request):
    """Filterable JSON analytics feed backing dynamic Chart.js refreshes & RBAC scope."""
    role_level, state_slug, district_slug, _ = _resolve_admin_scope(
        request.user,
        request.GET.get('state', '').strip(),
        request.GET.get('district', '').strip(),
    )
    metrics = get_executive_dashboard_metrics(
        date_from=request.GET.get('date_from', '').strip(),
        date_to=request.GET.get('date_to', '').strip(),
        district_slug=district_slug,
        category_slug=request.GET.get('category', '').strip(),
        state_slug=state_slug,
    )
    safe_payload = {k: v for k, v in metrics.items() if k != 'recent_admin_audits'}
    safe_payload['role_level'] = role_level
    return JsonResponse({'status': 'success', 'analytics': safe_payload})


@admin_page_required
@require_GET
def admin_unified_map_view(request):
    """Unified Admin Kerala Map: Destinations, Stays, Transport Hubs, Emergency Facilities & Festivals."""
    payload = get_unified_admin_map_payload()
    return render(request, 'analytics/admin_map.html', {
        'districts': District.objects.all().order_by('name'),
        'categories': Category.objects.all().order_by('name'),
        'status_choices': VerificationStatus.choices,
        'map_payload_json': json.dumps(payload),
        'counts': {k: len(v) for k, v in payload.items()},
    })


@admin_page_required
def data_quality_center_view(request):
    """Admin Data Quality Management Centre with non-destructive issue filters and RBAC checks."""
    role_level, scoped_state, scoped_dist, _ = _resolve_admin_scope(
        request.user, req_district=request.GET.get('district', '').strip()
    )
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'fix_destination':
            dest_id = request.POST.get('destination_id', '').strip()
            if not dest_id.isdigit():
                messages.error(request, 'Invalid destination ID.')
                return redirect('analytics:data_quality')
            target = Destination.objects.select_related('state', 'district__state').filter(id=int(dest_id)).first()
            if target:
                t_state_slug = target.state.slug if target.state_id else (target.district.state.slug if target.district.state_id else '')
                if role_level == 'STATE_ADMIN' and t_state_slug != scoped_state:
                    return HttpResponseForbidden('403 Forbidden — Destination outside your assigned State Admin scope.')
                if role_level == 'DISTRICT_ADMIN' and target.district.slug != scoped_dist:
                    return HttpResponseForbidden('403 Forbidden — Destination outside your assigned District Admin scope.')
            dest, changes = apply_safe_destination_correction(
                actor=request.user,
                destination_id=int(dest_id),
                updates={
                    'source_name': request.POST.get('source_name', ''),
                    'source_url': request.POST.get('source_url', ''),
                    'contact_info': request.POST.get('contact_info', ''),
                    'opening_hours': request.POST.get('opening_hours', ''),
                    'mark_status': request.POST.get('mark_status', ''),
                },
                ip_address=_client_ip(request),
            )
            if changes:
                messages.success(request, f'Saved audit-logged update ({", ".join(changes)}) for {dest.name}.')
            else:
                messages.info(request, f'No changes supplied for {dest.name}.')
            return redirect('analytics:data_quality')

    district_slug = request.GET.get('district', '').strip()
    issue_filter = request.GET.get('issue', '').strip()
    dq = build_comprehensive_quality_center(district_slug=district_slug, issue_filter=issue_filter)
    return render(request, 'analytics/data_quality.html', {
        'dq': dq,
        'districts': District.objects.all().order_by('name'),
        'selected_district': district_slug,
        'selected_issue': issue_filter,
        'status_choices': VerificationStatus.choices,
    })


@admin_page_required
@require_GET
def reports_hub_view(request):
    """Report builder & export center (PDF, Excel .xlsx, CSV)."""
    report_type = request.GET.get('type', 'tourism_summary').strip()
    district_slug = request.GET.get('district', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    dataset = build_report_dataset(report_type, district_slug=district_slug, date_from=date_from, date_to=date_to)
    return render(request, 'analytics/reports.html', {
        'report_types': REPORT_LABELS.items(),
        'selected_type': dataset['report_type'],
        'selected_district': district_slug,
        'date_from': date_from,
        'date_to': date_to,
        'districts': District.objects.all().order_by('name'),
        'dataset': {
            **dataset,
            'rows': dataset['rows'][:100],
            'total_rows': len(dataset['rows']),
        },
    })


@admin_page_required
@require_GET
def export_report_download_view(request):
    """Authorized report export supporting CSV, PDF (ReportLab), and Excel (.xlsx)."""
    report_type = request.GET.get('type', 'tourism_summary').strip()
    fmt = request.GET.get('format', 'csv').strip().lower()
    district_slug = request.GET.get('district', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    dataset = build_report_dataset(report_type, district_slug=district_slug, date_from=date_from, date_to=date_to)
    safe_name = f"kerala_{dataset['report_type']}"

    AdminAuditLog.objects.create(
        actor=request.user,
        action_type=AdminAuditLog.ActionType.REPORT_EXPORT,
        target_model=dataset['report_type'],
        summary=f'Exported {dataset["title"]} as {fmt.upper()} ({len(dataset["rows"])} rows)',
        ip_address=_client_ip(request),
    )

    if fmt == 'pdf':
        resp = HttpResponse(export_report_pdf(dataset), content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="{safe_name}.pdf"'
        return resp
    if fmt in ('xlsx', 'excel'):
        resp = HttpResponse(
            export_report_xlsx(dataset),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        resp['Content-Disposition'] = f'attachment; filename="{safe_name}.xlsx"'
        return resp

    resp = HttpResponse(export_report_csv(dataset), content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{safe_name}.csv"'
    return resp


@admin_page_required
@require_GET
def system_health_view(request):
    """Safe runtime & DB health monitor (zero secrets, tokens, or passwords exposed)."""
    health = get_system_health_status()
    return render(request, 'analytics/system_health.html', {'health': health})


@admin_page_required
def geography_coverage_view(request):
    """
    All-India Geographical Management & Coverage Dashboard:
    Lists all 28 States, 8 UTs, official district totals, destination coverage vs non-covered districts,
    duplicate checks, missing-district checks, and safe official registry sync.
    """
    from destinations.services.geography import (
        get_geographical_coverage_report,
        import_india_districts_from_registry,
    )

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'sync_registry':
            summary = import_india_districts_from_registry()
            AdminAuditLog.objects.create(
                actor=request.user,
                action_type=AdminAuditLog.ActionType.QUALITY_FIX,
                target_model='District',
                summary=(
                    f"Synced official India district registry: created={summary['created']}, "
                    f"reused={summary['matched_existing']}, total={summary['total_districts_now']}"
                ),
                ip_address=_client_ip(request),
            )
            messages.success(
                request,
                f"Registry sync completed cleanly: Created {summary['created']} new, reused {summary['matched_existing']} existing, total {summary['total_districts_now']} districts.",
            )
            return redirect('analytics:geography_coverage')

    state_filter = request.GET.get('state', '').strip()
    report = get_geographical_coverage_report()
    districts_detail = report['districts_detail']
    if state_filter:
        districts_detail = [d for d in districts_detail if d.state and d.state.slug == state_filter]

    return render(request, 'analytics/geography_coverage.html', {
        'report': report,
        'selected_state': state_filter,
        'filtered_districts': districts_detail[:120],
        'total_filtered_districts': len(districts_detail),
    })


@admin_page_required
def andhra_pradesh_admin_dashboard_view(request):
    """
    Dedicated Admin Management & Coverage Dashboard for Andhra Pradesh (28 official districts).
    Displays real PostgreSQL metrics, districts below 50 target, duplicate detection,
    and safe JSON/CSV dataset sync + export controls.
    """
    from destinations.services.andhra_pradesh import (
        get_andhra_pradesh_coverage_report,
        import_andhra_pradesh_destinations,
    )

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'sync_ap_dataset':
            summary = import_andhra_pradesh_destinations(source_format='json')
            AdminAuditLog.objects.create(
                actor=request.user,
                action_type=AdminAuditLog.ActionType.QUALITY_FIX,
                target_model='Destination',
                summary=(
                    f"Synced Andhra Pradesh dataset: created={summary['created']}, "
                    f"reused={summary['matched_existing']}, total={summary['total_ap_destinations_now']}."
                ),
                ip_address=_client_ip(request),
            )
            messages.success(
                request,
                f"Andhra Pradesh dataset sync completed: Created {summary['created']} new, reused {summary['matched_existing']} existing, total {summary['total_ap_destinations_now']} AP destinations.",
            )
            return redirect('analytics:ap_dashboard')

    report = get_andhra_pradesh_coverage_report()
    filter_status = request.GET.get('status', 'all').strip().lower()
    district_filter = request.GET.get('district', '').strip()

    ap_destinations_qs = Destination.objects.filter(
        state__code='AP'
    ).select_related('district', 'category').order_by('district__name', 'name')

    if district_filter:
        ap_destinations_qs = ap_destinations_qs.filter(district__slug=district_filter)
    if filter_status == 'verified':
        ap_destinations_qs = ap_destinations_qs.filter(
            verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
        )
    elif filter_status == 'pending':
        ap_destinations_qs = ap_destinations_qs.filter(verification_status=VerificationStatus.PENDING)
    elif filter_status == 'missing_gps':
        ap_destinations_qs = ap_destinations_qs.filter(latitude__isnull=True)
    elif filter_status == 'missing_image':
        ap_destinations_qs = ap_destinations_qs.filter(main_image='', main_image_url='')

    return render(request, 'analytics/andhra_pradesh_dashboard.html', {
        'report': report,
        'filter_status': filter_status,
        'district_filter': district_filter,
        'ap_destinations': list(ap_destinations_qs[:100]),
        'filtered_total': ap_destinations_qs.count(),
    })


@admin_page_required
def export_ap_inventory_csv_view(request):
    """Exports the live PostgreSQL district-wise Andhra Pradesh destination inventory CSV."""
    from destinations.services.andhra_pradesh import export_ap_inventory_csv

    csv_content = export_ap_inventory_csv()
    AdminAuditLog.objects.create(
        actor=request.user,
        action_type=AdminAuditLog.ActionType.REPORT_EXPORT,
        target_model='AndhraPradeshInventory',
        summary='Exported Andhra Pradesh district-wise destination inventory CSV.',
        ip_address=_client_ip(request),
    )
    response = HttpResponse(csv_content, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="andhra_pradesh_district_inventory.csv"'
    return response


@admin_page_required
def national_progress_dashboard_view(request):
    """
    Master Progress Tracking Dashboard across all 28 Indian States & 8 Union Territories.
    Displays live PostgreSQL counts, district 50+ target completion, Missing Destination Audits, ImportBatch logs, and Git commit status.
    """
    from destinations.models import DistrictDiscoveryAudit, StateOrUT
    from destinations.services.discovery_audit import sync_district_discovery_audits
    from destinations.services.state_importer import get_national_progress_report

    report = get_national_progress_report()
    if not DistrictDiscoveryAudit.objects.exists():
        sync_district_discovery_audits()

    audit_state_slug = request.GET.get('audit_state', '').strip()
    audit_status = request.GET.get('audit_status', '').strip()
    audit_qs = DistrictDiscoveryAudit.objects.select_related('state', 'district').order_by('state__name', 'district__name')
    if audit_state_slug:
        audit_qs = audit_qs.filter(state__slug=audit_state_slug)
    if audit_status:
        audit_qs = audit_qs.filter(coverage_status=audit_status)

    audit_summary = {
        'total_audited': DistrictDiscoveryAudit.objects.count(),
        'needs_more': DistrictDiscoveryAudit.objects.filter(coverage_status=DistrictDiscoveryAudit.CoverageStatus.NEEDS_MORE_RESEARCH).count(),
        'audit_complete': DistrictDiscoveryAudit.objects.filter(coverage_status__in=[
            DistrictDiscoveryAudit.CoverageStatus.MISSING_AUDIT_COMPLETE,
            DistrictDiscoveryAudit.CoverageStatus.VERIFIED,
            DistrictDiscoveryAudit.CoverageStatus.VERIFICATION_PENDING,
        ]).count(),
    }
    return render(request, 'analytics/national_progress_dashboard.html', {
        'report': report,
        'district_audits': list(audit_qs[:150]),
        'audit_summary': audit_summary,
        'audit_states': StateOrUT.objects.all().order_by('name'),
        'audit_statuses': DistrictDiscoveryAudit.CoverageStatus.choices,
        'audit_state_slug': audit_state_slug,
        'audit_status': audit_status,
    })


@admin_page_required
def gallery_coverage_dashboard_view(request):
    """
    Section 6 & 9 Gallery Coverage & Admin Image Management Dashboard.
    Strictly protected for authorized admins; tourists cannot access or upload gallery media.
    """
    from django.core.exceptions import ValidationError
    from django.db.models import Count, Q
    from destinations.models import DestinationImage
    from destinations.services.gallery_importer import get_gallery_coverage_report

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'add_image':
            dest_id = request.POST.get('destination_id')
            dest = Destination.objects.filter(pk=dest_id).first() if dest_id else None
            if not dest:
                messages.error(request, 'Selected destination could not be found.')
            else:
                img_obj = DestinationImage(
                    destination=dest,
                    image=request.FILES.get('image_file'),
                    image_url=request.POST.get('image_url', '').strip(),
                    title=request.POST.get('title', '').strip(),
                    caption=request.POST.get('caption', '').strip(),
                    alt_text=request.POST.get('alt_text', '').strip(),
                    source_name=request.POST.get('source_name', 'Official / Admin Verified').strip(),
                    source_url=request.POST.get('source_url', '').strip(),
                    license_info=request.POST.get('license_info', 'Creative Commons').strip(),
                    photographer_attribution=request.POST.get('photographer_attribution', '').strip(),
                    display_order=int(request.POST.get('display_order') or 1),
                    is_primary=bool(request.POST.get('is_primary')),
                    is_verified=bool(request.POST.get('is_verified')),
                )
                try:
                    img_obj.full_clean()
                    img_obj.save()
                    messages.success(request, f'Added gallery image for {dest.name}.')
                except ValidationError as exc:
                    messages.error(request, f'Validation error: {"; ".join(exc.messages)}')
        elif action in ('verify_image', 'unverify_image', 'set_primary', 'delete_image'):
            img_id = request.POST.get('image_id')
            img = DestinationImage.objects.filter(pk=img_id).first()
            if img:
                if action == 'verify_image':
                    img.is_verified = True
                    img.save(update_fields=['is_verified', 'updated_at'])
                    messages.success(request, 'Image marked verified.')
                elif action == 'unverify_image':
                    img.is_verified = False
                    img.save(update_fields=['is_verified', 'updated_at'])
                    messages.info(request, 'Image marked pending verification.')
                elif action == 'set_primary':
                    img.is_primary = True
                    img.save()
                    messages.success(request, f'Updated primary thumbnail for {img.destination.name}.')
                elif action == 'delete_image':
                    dname = img.destination.name
                    img.delete()
                    messages.warning(request, f'Removed gallery image from {dname}.')
        return redirect('analytics:gallery_coverage')

    coverage = get_gallery_coverage_report()
    filter_status = request.GET.get('status', '').strip()
    filter_state = request.GET.get('state', '').strip()

    dest_qs = Destination.objects.select_related('state', 'district', 'category').annotate(
        gal_cnt=Count('gallery_images', distinct=True),
        ver_cnt=Count('gallery_images', filter=Q(gallery_images__is_verified=True), distinct=True),
    )
    if filter_state:
        dest_qs = dest_qs.filter(Q(state__slug=filter_state) | Q(district__state__slug=filter_state))
    if filter_status == 'missing':
        dest_qs = dest_qs.filter(gal_cnt=0, main_image='', main_image_url='')
    elif filter_status == 'single':
        dest_qs = dest_qs.filter(gal_cnt=1)
    elif filter_status == 'incomplete':
        dest_qs = dest_qs.filter(ver_cnt__lt=3)
    elif filter_status == 'complete':
        dest_qs = dest_qs.filter(ver_cnt__gte=3)

    filtered_dests = list(dest_qs.order_by('-is_featured', 'gal_cnt', 'name')[:100])
    recent_images = list(DestinationImage.objects.select_related('destination', 'destination__district').order_by('-updated_at')[:30])
    dest_choices = list(Destination.objects.select_related('district').order_by('-is_featured', 'name')[:250])

    return render(request, 'analytics/gallery_coverage.html', {
        'coverage': coverage,
        'filtered_dests': filtered_dests,
        'recent_images': recent_images,
        'dest_choices': dest_choices,
        'states': StateOrUT.objects.all().order_by('name'),
        'filter_status': filter_status,
        'filter_state': filter_state,
    })
