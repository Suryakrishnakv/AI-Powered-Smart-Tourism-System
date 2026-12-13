import json
import os
import re
import time
import urllib.parse
import urllib.request

from django.conf import settings
from django.db.models import Count, Q
from django.utils import timezone

from core.models import VerificationStatus
from destinations.models import (
    Destination,
    District,
    DistrictDiscoveryAudit,
    StateOrUT,
)
from destinations.services.routing import calculate_haversine_km
from destinations.services.state_importer import (
    STATES_DATA_DIR,
    import_state_destinations,
    norm_geo_key,
    validate_state_coordinate,
)
from destinations.services.state_research_enrichment import enrich_curated_places


UA = {
    'User-Agent': 'IndiaSmartTourism/1.0 (https://github.com/Suryakrishnakv/AI-Powered-Smart-Tourism-System)'
}

NOISE_SUBSTRINGS = (
    'constituency',
    'lok sabha',
    'vidhan sabha',
    'assembly',
    'parliamentary',
    'railway station',
    'bus station',
    'bus stand',
    'airport',
    'college',
    'university',
    'school',
    'hospital',
    'municipal',
    'gram panchayat',
    'tehsil',
    'taluk',
    'subdivision',
    'list of ',
)

AUDIT_DOCS_DIR = os.path.join(settings.BASE_DIR, 'docs', 'audit')


def infer_attraction_tier(name, category_name='', is_famous_hint=False):
    """Classify an attraction honestly into MAJOR, POPULAR, LESSER_KNOWN, LOCAL, or HIDDEN_GEM."""
    low = (name or '').lower()
    cat = (category_name or '').lower()
    if is_famous_hint or any(k in low for k in ('unesco', 'national park', 'tiger reserve', 'jyotirlinga', 'shakti peeth', 'taj mahal', 'golden temple', 'qutub')):
        return Destination.AttractionType.MAJOR
    if any(k in low for k in ('viewpoint', 'view point', 'waterfalls', 'waterfall', 'falls', 'cave', 'trail', 'eco', 'village', 'hot spring', 'peak', 'meadow', 'ridge')):
        return Destination.AttractionType.HIDDEN_GEM
    if any(k in low for k in ('pond', 'tank', 'park', 'ghat', 'market', 'garden', 'bridge', 'picnic', 'dam', 'reservoir')):
        return Destination.AttractionType.LOCAL
    if any(k in cat for k in ('village', 'eco', 'trek', 'camp', 'cave', 'viewpoint')):
        return Destination.AttractionType.LESSER_KNOWN
    return Destination.AttractionType.POPULAR


def is_noise_title(title):
    low = (title or '').strip().lower()
    if not low:
        return True
    return any(tok in low for tok in NOISE_SUBSTRINGS)


def detect_duplicate_candidate(existing_list, name, alternative_name='', local_language_name='', lat=None, lng=None):
    """
    Section 8 Multi-Signal Duplicate Detection:
    Checks exact/normalized name, alternate/local names, and <0.08km geographic proximity,
    while allowing distinct sub-attractions (e.g. a Viewpoint vs Park > 80m apart with different names).
    """
    keys = {k for k in (
        norm_geo_key(name),
        norm_geo_key(alternative_name),
        norm_geo_key(local_language_name),
    ) if k}

    for ex in existing_list:
        ex_keys = {k for k in (
            norm_geo_key(ex.name),
            norm_geo_key(getattr(ex, 'alternative_name', '')),
            norm_geo_key(getattr(ex, 'local_language_name', '')),
        ) if k}
        if keys & ex_keys:
            return ex
        if (
            lat is not None
            and lng is not None
            and ex.latitude is not None
            and ex.longitude is not None
            and calculate_haversine_km(lat, lng, float(ex.latitude), float(ex.longitude)) < 0.08
        ):
            return ex
    return None


def audit_existing_database(state_slug=None):
    """
    Section 1 Complete Existing Database Audit across PostgreSQL.
    Returns genuine inventory, quality gaps, misassigned coordinate warnings, and normalized duplicate groups.
    """
    dest_qs = Destination.objects.select_related('state', 'district', 'district__state', 'category')
    dist_qs = District.objects.select_related('state')
    if state_slug:
        dest_qs = dest_qs.filter(Q(state__slug=state_slug) | Q(district__state__slug=state_slug))
        dist_qs = dist_qs.filter(state__slug=state_slug)

    total_dests = dest_qs.count()
    missing_gps = dest_qs.filter(Q(latitude__isnull=True) | Q(longitude__isnull=True)).count()
    missing_images = dest_qs.filter(main_image='', main_image_url='').count()
    missing_descriptions = dest_qs.filter(Q(short_description='') | Q(detailed_description='')).count()
    missing_sources = dest_qs.filter(source_url='').count()
    pending_count = dest_qs.filter(verification_status=VerificationStatus.PENDING).count()

    out_of_state = []
    dup_buckets = {}
    for d in dest_qs:
        st = d.state or (d.district.state if d.district else None)
        if st and d.latitude is not None and d.longitude is not None:
            if not validate_state_coordinate(st.code, float(d.latitude), float(d.longitude)):
                out_of_state.append({
                    'id': d.id,
                    'name': d.name,
                    'state': st.name,
                    'district': d.district.name if d.district else '',
                    'lat': float(d.latitude),
                    'lng': float(d.longitude),
                })
        nkey = (d.district_id, norm_geo_key(d.name))
        dup_buckets.setdefault(nkey, []).append(d.name)

    duplicate_groups = [
        {'district_id': k[0], 'names': v}
        for k, v in dup_buckets.items()
        if len(v) > 1
    ]

    annotated_dists = list(
        dist_qs.annotate(
            tot=Count('destinations', distinct=True),
            ver=Count('destinations', filter=Q(destinations__verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]), distinct=True),
            pen=Count('destinations', filter=Q(destinations__verification_status=VerificationStatus.PENDING), distinct=True),
            no_gps=Count('destinations', filter=Q(destinations__latitude__isnull=True) | Q(destinations__longitude__isnull=True), distinct=True),
            no_img=Count('destinations', filter=Q(destinations__main_image='', destinations__main_image_url=''), distinct=True),
        ).order_by('state__name', 'name')
    )

    return {
        'total_destinations': total_dests,
        'total_districts': len(annotated_dists),
        'districts_with_zero': sum(1 for d in annotated_dists if d.tot == 0),
        'districts_under_10': sum(1 for d in annotated_dists if d.tot < 10),
        'districts_under_50': sum(1 for d in annotated_dists if d.tot < 50),
        'districts_50_plus': sum(1 for d in annotated_dists if d.tot >= 50),
        'verified_destinations': dest_qs.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count(),
        'pending_destinations': pending_count,
        'missing_gps': missing_gps,
        'missing_images': missing_images,
        'missing_descriptions': missing_descriptions,
        'missing_sources': missing_sources,
        'out_of_state_coords': out_of_state,
        'duplicate_groups': duplicate_groups,
        'districts': annotated_dists,
    }


def sync_district_discovery_audits(state_slug=None, audit_overrides=None, new_added_by_dist=None, research_sources=None, mark_audit_complete=False):
    """
    Synchronize DistrictDiscoveryAudit rows directly from PostgreSQL records.
    audit_overrides: optional dict {district_name: {famous_missing, lesser_known_missing, local_missing, notes, sources, status}}
    Never assumes 50 destinations means research is complete.
    """
    audit_overrides = audit_overrides or {}
    new_added_by_dist = new_added_by_dist or {}
    today = timezone.localdate()

    dist_qs = District.objects.select_related('state').filter(state__isnull=False)
    if state_slug:
        dist_qs = dist_qs.filter(state__slug=state_slug)

    dists = list(
        dist_qs.annotate(
            existing_cnt=Count('destinations', distinct=True),
            famous_cnt=Count(
                'destinations',
                filter=Q(destinations__attraction_type__in=[Destination.AttractionType.MAJOR, Destination.AttractionType.POPULAR]),
                distinct=True,
            ),
            lesser_cnt=Count(
                'destinations',
                filter=Q(destinations__attraction_type__in=[Destination.AttractionType.LESSER_KNOWN, Destination.AttractionType.HIDDEN_GEM]),
                distinct=True,
            ),
            local_cnt=Count(
                'destinations',
                filter=Q(destinations__attraction_type=Destination.AttractionType.LOCAL),
                distinct=True,
            ),
            pending_cnt=Count(
                'destinations',
                filter=Q(destinations__verification_status=VerificationStatus.PENDING),
                distinct=True,
            ),
            missing_gps_cnt=Count(
                'destinations',
                filter=Q(destinations__latitude__isnull=True) | Q(destinations__longitude__isnull=True),
                distinct=True,
            ),
            missing_img_cnt=Count(
                'destinations',
                filter=Q(destinations__main_image='', destinations__main_image_url=''),
                distinct=True,
            ),
        )
    )

    updated_audits = []
    for d in dists:
        ov = audit_overrides.get(d.name) or audit_overrides.get(norm_geo_key(d.name)) or {}
        f_miss = int(ov.get('famous_missing', 0))
        lk_miss = int(ov.get('lesser_known_missing', 0))
        loc_miss = int(ov.get('local_missing', 0))
        added_now = int(new_added_by_dist.get(d.id, ov.get('new_added', 0)))

        if ov.get('status'):
            cov_status = ov['status']
        elif d.existing_cnt == 0:
            cov_status = DistrictDiscoveryAudit.CoverageStatus.NOT_STARTED
        elif mark_audit_complete and d.pending_cnt > 0:
            cov_status = DistrictDiscoveryAudit.CoverageStatus.VERIFICATION_PENDING
        elif mark_audit_complete and f_miss == 0 and lk_miss == 0 and loc_miss == 0 and d.missing_gps_cnt == 0:
            cov_status = DistrictDiscoveryAudit.CoverageStatus.MISSING_AUDIT_COMPLETE
        elif mark_audit_complete:
            cov_status = DistrictDiscoveryAudit.CoverageStatus.NEEDS_MORE_RESEARCH
        elif d.existing_cnt >= 50:
            cov_status = DistrictDiscoveryAudit.CoverageStatus.INITIAL_COMPLETE
        else:
            cov_status = DistrictDiscoveryAudit.CoverageStatus.NEEDS_MORE_RESEARCH

        src_text = (ov.get('sources') or research_sources or '').strip()
        note_text = (ov.get('notes') or '').strip()

        obj, created = DistrictDiscoveryAudit.objects.get_or_create(
            district=d,
            defaults={'state': d.state},
        )
        obj.state = d.state
        obj.existing_count = d.existing_cnt
        obj.famous_present = d.famous_cnt
        obj.famous_missing = f_miss
        obj.famous_discovered = d.famous_cnt + f_miss
        obj.lesser_known_present = d.lesser_cnt
        obj.lesser_known_missing = lk_miss
        obj.lesser_known_discovered = d.lesser_cnt + lk_miss
        obj.local_present = d.local_cnt
        obj.local_missing = loc_miss
        obj.local_discovered = d.local_cnt + loc_miss
        if added_now > 0 or created:
            obj.new_added = added_now if added_now else obj.new_added
        obj.pending_verification_count = d.pending_cnt
        obj.missing_gps_count = d.missing_gps_cnt
        obj.missing_image_count = d.missing_img_cnt
        if src_text:
            obj.research_sources = src_text
        if note_text:
            obj.audit_notes = note_text
        if mark_audit_complete or created:
            obj.last_research_date = today
        obj.coverage_status = cov_status
        obj.save()
        updated_audits.append(obj)
    return updated_audits


def merge_and_enrich_state_expansion(
    state_slug,
    state_code,
    state_name,
    new_places,
    research_sources='',
    audit_overrides=None,
    mark_audit_complete=True,
):
    """
    Multi-source incremental expansion workflow for a State or Union Territory:
      1. Loads existing destinations/data/states/<state_slug>.json cleanly.
      2. Enriches newly curated places (famous, lesser-known, local, hidden gems) via Wikipedia/Wikimedia Commons.
      3. Deduplicates against both existing JSON rows and live PostgreSQL rows using multi-signal checks.
      4. Preserves all verified records untouched and appends only unique genuine attractions.
      5. Imports idempotently into PostgreSQL, updates DistrictDiscoveryAudit, and writes docs/audit/<state_slug>.md.
    """
    state_obj = StateOrUT.objects.get(slug=state_slug)
    json_path = os.path.join(STATES_DATA_DIR, f'{state_slug}.json')
    existing_json_rows = []
    if os.path.exists(json_path):
        with open(json_path, 'r', encoding='utf-8') as f:
            existing_json_rows = json.load(f)

    # Deduplicate incoming new_places against existing JSON rows before querying API
    existing_keys = {
        (norm_geo_key(r.get('district')), norm_geo_key(r.get('name')))
        for r in existing_json_rows
    }
    filtered_new = []
    for p in new_places:
        dkey = (norm_geo_key(p.get('district')), norm_geo_key(p.get('name')))
        if dkey in existing_keys:
            continue
        alt = p.get('alternative_name')
        if alt and (norm_geo_key(p.get('district')), norm_geo_key(alt)) in existing_keys:
            continue
        existing_keys.add(dkey)
        if not p.get('attraction_type'):
            p['attraction_type'] = infer_attraction_tier(p.get('name', ''), p.get('category', ''))
        filtered_new.append(p)

    # Write temporary staged payload to enrich only filtered_new
    enriched_new_rows = []
    if filtered_new:
        _, enriched_all = enrich_curated_places(
            state_slug, state_code, state_name, filtered_new, write_json=False
        )
        enriched_new_rows = enriched_all

    # Merge preserving existing_json_rows first (so enrich_curated_places didn't overwrite JSON)
    merged_rows = list(existing_json_rows)
    for row in enriched_new_rows:
        # Avoid lat/lng <80m collision with existing JSON rows in same district
        lat, lng = row.get('latitude'), row.get('longitude')
        dnorm = norm_geo_key(row.get('district'))
        too_close = False
        if lat is not None and lng is not None:
            for ex in existing_json_rows:
                if norm_geo_key(ex.get('district')) == dnorm and ex.get('latitude') is not None and ex.get('longitude') is not None:
                    if calculate_haversine_km(float(lat), float(lng), float(ex['latitude']), float(ex['longitude'])) < 0.08:
                        too_close = True
                        break
        if not too_close:
            merged_rows.append(row)

    os.makedirs(STATES_DATA_DIR, exist_ok=True)
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(merged_rows, f, indent=2, ensure_ascii=False)

    summary = import_state_destinations(state_slug, source_format='json', update_missing_fields=True)
    audits = sync_district_discovery_audits(
        state_slug=state_slug,
        audit_overrides=audit_overrides,
        research_sources=research_sources,
        mark_audit_complete=mark_audit_complete,
    )
    report_path = generate_state_audit_markdown(state_obj, summary, audits, research_sources)
    return {
        'json_path': json_path,
        'report_path': report_path,
        'new_candidates': len(filtered_new),
        'total_json_rows': len(merged_rows),
        'import_summary': summary,
        'audits_updated': len(audits),
    }


def generate_state_audit_markdown(state_obj, import_summary=None, audits=None, research_sources=''):
    """Generate per-state missing destination audit markdown under docs/audit/<slug>.md."""
    if audits is None:
        audits = list(
            DistrictDiscoveryAudit.objects.filter(state=state_obj).select_related('district').order_by('district__name')
        )
    tot_dest = sum(a.existing_count for a in audits)
    tot_pending = sum(a.pending_verification_count for a in audits)
    tot_no_gps = sum(a.missing_gps_count for a in audits)
    tot_no_img = sum(a.missing_image_count for a in audits)
    today_str = timezone.localdate().isoformat()

    lines = [
        f'# {state_obj.name} — Missing Destination Audit & Expansion Report',
        '',
        f'- **Audit Date:** {today_str}',
        f'- **State / UT:** {state_obj.name} (`{state_obj.code}`)',
        f'- **Districts Audited:** {len(audits)}',
        f'- **Total Destinations Now:** {tot_dest}',
        f'- **Pending Verification:** {tot_pending} | **Missing GPS:** {tot_no_gps} | **Missing Images:** {tot_no_img}',
    ]
    if import_summary:
        lines.append(
            f'- **Latest Expansion Import:** Created={import_summary["created"]}, Reused={import_summary["reused"]}, '
            f'Updated={import_summary["updated"]}, BadCoords={import_summary["skipped_bad_coords"]}'
        )
    if research_sources:
        lines.append(f'- **Research Sources:** {research_sources}')
    lines.extend([
        '',
        '> Note: 50 attractions per district is treated strictly as a minimum research benchmark where documented places exist, never as an upper cap.',
        '',
        '| # | District | Existing | Major/Pop | Lesser/Hidden | Local | Pending Verif | Missing GPS | Missing Img | Coverage Status |',
        '|---:|---|---:|---:|---:|---:|---:|---:|---:|---|',
    ])
    for idx, a in enumerate(audits, 1):
        lines.append(
            f'| {idx} | {a.district.name} | {a.existing_count} | {a.famous_present} | '
            f'{a.lesser_known_present} | {a.local_present} | {a.pending_verification_count} | '
            f'{a.missing_gps_count} | {a.missing_image_count} | {a.get_coverage_status_display()} |'
        )
    os.makedirs(AUDIT_DOCS_DIR, exist_ok=True)
    out_path = os.path.join(AUDIT_DOCS_DIR, f'{state_obj.slug}.md')
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return out_path


def generate_master_audit_report():
    """Write AUDIT_REPORT_MASTER.md summarizing the full national database audit across all 36 States/UTs & 792 districts."""
    sync_district_discovery_audits()
    db_audit = audit_existing_database()
    today_str = timezone.localdate().isoformat()
    state_audits = (
        StateOrUT.objects.annotate(
            dist_cnt=Count('districts', distinct=True),
            dest_cnt=Count('destinations', distinct=True),
            ver_cnt=Count('destinations', filter=Q(destinations__verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]), distinct=True),
            pen_cnt=Count('destinations', filter=Q(destinations__verification_status=VerificationStatus.PENDING), distinct=True),
            no_gps=Count('destinations', filter=Q(destinations__latitude__isnull=True) | Q(destinations__longitude__isnull=True), distinct=True),
            no_img=Count('destinations', filter=Q(destinations__main_image='', destinations__main_image_url=''), distinct=True),
            lesser_cnt=Count('destinations', filter=Q(destinations__attraction_type__in=[Destination.AttractionType.LESSER_KNOWN, Destination.AttractionType.HIDDEN_GEM, Destination.AttractionType.LOCAL]), distinct=True),
        )
        .order_by('region_type', 'name')
    )
    lines = [
        '# All-India Missing Tourist Places & Database Audit Report',
        '',
        f'- **Audit Date:** {today_str}',
        f'- **Total Destinations Audited:** {db_audit["total_destinations"]}',
        f'- **Verified / Live:** {db_audit["verified_destinations"]} | **Pending Verification:** {db_audit["pending_destinations"]}',
        f'- **Missing GPS Coordinates:** {db_audit["missing_gps"]}',
        f'- **Missing Destination Images:** {db_audit["missing_images"]}',
        f'- **Missing Descriptions:** {db_audit["missing_descriptions"]}',
        f'- **Missing Source URLs:** {db_audit["missing_sources"]}',
        f'- **Out-of-State Coordinate Mismatches:** {len(db_audit["out_of_state_coords"])}',
        f'- **Normalized-Name Duplicate Groups:** {len(db_audit["duplicate_groups"])}',
        f'- **District Depth Breakdown:** `>=50`: {db_audit["districts_50_plus"]} | `<50`: {db_audit["districts_under_50"]} | `<10`: {db_audit["districts_under_10"]} | `0`: {db_audit["districts_with_zero"]}',
        '',
        '## State & UT Discovery Audit Matrix',
        '',
        '| # | Code | State / UT | Districts | Destinations | Lesser/Hidden/Local | Verified | Pending | Missing GPS | Missing Img |',
        '|---:|:---:|---|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for idx, s in enumerate(state_audits, 1):
        lines.append(
            f'| {idx} | `{s.code}` | {s.name} | {s.dist_cnt} | {s.dest_cnt} | {s.lesser_cnt} | '
            f'{s.ver_cnt} | {s.pen_cnt} | {s.no_gps} | {s.no_img} |'
        )
    out_path = os.path.join(settings.BASE_DIR, 'AUDIT_REPORT_MASTER.md')
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return out_path
