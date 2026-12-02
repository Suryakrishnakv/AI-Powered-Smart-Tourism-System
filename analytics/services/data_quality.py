import os
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone

from accommodations.models import Accommodation, AccommodationVerificationStatus
from analytics.models import AdminAuditLog
from core.models import VerificationStatus
from destinations.audit import build_destination_audit_report
from destinations.models import Destination, TransportHub
from safety.models import EmergencyService, SafetyVerificationStatus


def _is_broken_image(file_field, url_value):
    """Detect missing files on disk for ImageFields or malformed image URLs without network scraping."""
    if file_field and file_field.name:
        full_path = os.path.join(settings.MEDIA_ROOT, file_field.name)
        if not os.path.exists(full_path):
            return True
        return False
    if url_value:
        parsed = urlparse(url_value)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            return True
    return False


def build_comprehensive_quality_center(district_slug='', issue_filter=''):
    """
    Unified non-destructive Data Quality inspection across Destinations,
    Transport Hubs, Accommodations, and Emergency Services.
    Never automatically deletes questionable records.
    """
    effective_issue = issue_filter or 'any_flag'
    dest_audit = build_destination_audit_report(district_slug=district_slug, issue_type=effective_issue)

    broken_images = []
    for d in Destination.objects.select_related('district').all():
        if district_slug and d.district.slug != district_slug:
            continue
        if _is_broken_image(d.main_image, d.main_image_url):
            broken_images.append({
                'id': d.id,
                'name': d.name,
                'district': d.district.name,
                'image_ref': d.main_image.name if d.main_image else d.main_image_url,
                'admin_url': f'/admin/destinations/destination/{d.id}/change/',
            })

    hub_issues = []
    for h in TransportHub.objects.select_related('district').all():
        if district_slug and h.district.slug != district_slug:
            continue
        probs = []
        if not h.address:
            probs.append('Missing Address')
        if not h.contact_info:
            probs.append('Missing Contact Info')
        if not h.source_name:
            probs.append('Missing Official Source')
        if h.verification_status != VerificationStatus.VERIFIED:
            probs.append(f'Status: {h.verification_status}')
        if probs:
            hub_issues.append({
                'id': h.id,
                'name': h.name,
                'district': h.district.name,
                'hub_type': h.get_hub_type_display(),
                'issues': probs,
                'admin_url': f'/admin/destinations/transporthub/{h.id}/change/',
            })

    stay_issues = []
    for s in Accommodation.objects.select_related('district', 'category').prefetch_related('room_types').all():
        if district_slug and s.district.slug != district_slug:
            continue
        probs = []
        if not s.contact_number and not s.official_email:
            probs.append('Missing Contact Number / Email')
        if not s.source_name:
            probs.append('Missing Official Source')
        if s.room_types.count() == 0:
            probs.append('No Room Types / Tariff Rows')
        if not s.main_image and not s.main_image_url:
            probs.append('Using SVG Fallback (No Property Photo)')
        elif _is_broken_image(s.main_image, s.main_image_url):
            probs.append('Broken Image Reference')
        if s.verification_status != AccommodationVerificationStatus.VERIFIED:
            probs.append(f'Status: {s.verification_status}')
        if probs:
            stay_issues.append({
                'id': s.id,
                'name': s.name,
                'district': s.district.name,
                'category': s.category.name,
                'issues': probs,
                'admin_url': f'/admin/accommodations/accommodation/{s.id}/change/',
            })

    emergency_issues = []
    for e in EmergencyService.objects.select_related('district').all():
        if district_slug and (not e.district or e.district.slug != district_slug):
            continue
        probs = []
        if not e.phone_number:
            probs.append('Missing Phone Number')
        if not e.is_statewide_helpline and (e.latitude is None or e.longitude is None):
            probs.append('Missing GPS Coordinates')
        if not e.source_name:
            probs.append('Missing Official Source')
        if e.verification_status != SafetyVerificationStatus.VERIFIED:
            probs.append(f'Status: {e.verification_status}')
        if probs:
            emergency_issues.append({
                'id': e.id,
                'name': e.organization_name,
                'district': e.district.name if e.district else 'All Kerala',
                'category': e.get_category_display(),
                'issues': probs,
                'admin_url': f'/admin/safety/emergencyservice/{e.id}/change/',
            })

    flagged_count = sum(1 for r in dest_audit['filtered_rows'] if r.get('has_issues'))
    return {
        'destination_audit': dest_audit,
        'broken_images': broken_images,
        'hub_issues': hub_issues,
        'stay_issues': stay_issues,
        'emergency_issues': emergency_issues,
        'summary_counts': {
            'destination_flagged': flagged_count,
            'broken_destination_images': len(broken_images),
            'transport_incomplete': len(hub_issues),
            'accommodation_incomplete': len(stay_issues),
            'emergency_incomplete': len(emergency_issues),
        },
    }


def apply_safe_destination_correction(actor, destination_id, updates, ip_address=None):
    """
    Safely updates destination metadata (official source, opening hours, contact)
    or marks status PENDING for re-review without deleting any database records.
    """
    dest = Destination.objects.get(id=destination_id)
    changes = []

    if updates.get('source_name'):
        dest.source_name = updates['source_name'].strip()[:200]
        changes.append('source_name')
    if updates.get('source_url'):
        dest.source_url = updates['source_url'].strip()[:500]
        changes.append('source_url')
    if updates.get('contact_info'):
        dest.contact_info = updates['contact_info'].strip()[:200]
        changes.append('contact_info')
    if updates.get('opening_hours'):
        dest.opening_hours = updates['opening_hours'].strip()[:150]
        changes.append('opening_hours')
    if updates.get('mark_status') in dict(VerificationStatus.choices):
        old_s = dest.verification_status
        new_s = updates['mark_status']
        if old_s != new_s:
            dest.verification_status = new_s
            dest.verified_by = actor
            if new_s == VerificationStatus.VERIFIED:
                dest.last_verified_date = timezone.now().date()
            changes.append(f'verification_status ({old_s}->{new_s})')

    if changes:
        dest.save()
        AdminAuditLog.objects.create(
            actor=actor,
            action_type=AdminAuditLog.ActionType.DATA_QUALITY_FIX,
            target_model='Destination',
            target_id=str(dest.id),
            summary=f'Updated {", ".join(changes)} for {dest.name}',
            ip_address=ip_address,
        )
    return dest, changes
