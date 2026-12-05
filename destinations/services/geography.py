import datetime
import json
import os
import re
import unicodedata
from collections import defaultdict

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.text import slugify

from core.models import VerificationStatus
from destinations.models import Destination, District, StateOrUT


REGISTRY_PATH = os.path.join(
    settings.BASE_DIR, 'destinations', 'data', 'india_districts_registry.json'
)


def normalize_geo_name(value):
    """Strip diacritics, punctuation, and whitespace for duplicate-safe district matching."""
    if not value:
        return ''
    ascii_text = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]', '', ascii_text.lower())


def load_india_districts_registry():
    """Load the verified All-India State/UT and District registry JSON."""
    if not os.path.exists(REGISTRY_PATH):
        return {'states': {}}
    with open(REGISTRY_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


@transaction.atomic
def import_india_districts_from_registry(overwrite_existing_metadata=False):
    """
    Idempotently sync all verified States, UTs, and Districts into PostgreSQL.
    Strictly preserves all existing Kerala & national districts, slugs, PKs, and Destination links.
    """
    registry = load_india_districts_registry()
    source_name = registry.get('source_name', 'Local Government Directory (GoI)')
    default_source_url = registry.get('source_url', 'https://lgdirectory.gov.in/')
    verified_date_str = registry.get('verified_date')
    verified_date = (
        datetime.date.fromisoformat(verified_date_str)
        if verified_date_str
        else timezone.localdate()
    )

    states_by_code = {s.code: s for s in StateOrUT.objects.all()}
    existing_slugs = set(District.objects.values_list('slug', flat=True))

    created_count = 0
    matched_count = 0
    updated_count = 0
    skipped_states = []

    for state_code, payload in registry.get('states', {}).items():
        state_obj = states_by_code.get(state_code)
        if not state_obj:
            skipped_states.append(state_code)
            continue

        img_url = payload.get('image_url', '')
        if img_url and (not state_obj.cover_image_url or overwrite_existing_metadata):
            state_obj.cover_image_url = img_url
            state_obj.save(update_fields=['cover_image_url', 'updated_at'])

        # Index existing districts in this state by normalized name & normalized former names
        state_q = Q(state=state_obj)
        if state_code == 'KL':
            state_q = state_q | Q(state__isnull=True)
        existing_in_state = list(District.objects.filter(state_q))
        norm_lookup = {}
        for d in existing_in_state:
            if d.state_id is None and state_code == 'KL':
                d.state = state_obj
                d.save(update_fields=['state', 'updated_at'])
            norm_lookup[normalize_geo_name(d.name)] = d
            if d.former_names:
                for alias in re.split(r'[,;/]', d.former_names):
                    n_alias = normalize_geo_name(alias)
                    if n_alias:
                        norm_lookup.setdefault(n_alias, d)

        for item in payload.get('districts', []):
            d_name = item['name'].strip()
            n_name = normalize_geo_name(d_name)
            match = norm_lookup.get(n_name)
            if not match and item.get('former_names'):
                for alias in re.split(r'[,;/]', item['former_names']):
                    n_alias = normalize_geo_name(alias)
                    if n_alias in norm_lookup:
                        match = norm_lookup[n_alias]
                        break

            ver_status = (
                VerificationStatus.PENDING
                if item.get('status') == 'PENDING'
                else VerificationStatus.VERIFIED
            )

            if match:
                matched_count += 1
                changed = False
                if not match.district_code and item.get('code'):
                    match.district_code = item['code'][:20]
                    changed = True
                if not match.headquarters and item.get('headquarters'):
                    match.headquarters = item['headquarters'][:100]
                    changed = True
                if not match.former_names and item.get('former_names'):
                    match.former_names = item['former_names'][:255]
                    changed = True
                if not match.source_name:
                    match.source_name = source_name[:150]
                    changed = True
                if not match.source_url:
                    match.source_url = item.get('source_url') or default_source_url
                    changed = True
                if match.latitude is None and state_obj.latitude is not None:
                    match.latitude = state_obj.latitude
                    match.longitude = state_obj.longitude
                    changed = True
                if changed:
                    match.save()
                    updated_count += 1
                continue

            # Deterministic non-colliding slug preserving Kerala clean slugs
            base_slug = f"{slugify(d_name)}-{state_code.lower()}"[:110]
            if not base_slug or base_slug == f"-{state_code.lower()}":
                base_slug = f"district-{n_name[:60]}-{state_code.lower()}"
            candidate_slug = base_slug
            suffix = 2
            while candidate_slug in existing_slugs:
                candidate_slug = f"{base_slug[:104]}-{suffix}"
                suffix += 1
            existing_slugs.add(candidate_slug)

            hq = (item.get('headquarters') or d_name)[:100]
            desc = (
                f"{d_name} District in {state_obj.name} ({state_obj.get_region_type_display()}), India. "
                f"Administrative headquarters: {hq}."
            )

            new_dist = District.objects.create(
                state=state_obj,
                name=d_name[:100],
                slug=candidate_slug,
                district_code=item.get('code', '')[:20],
                former_names=item.get('former_names', '')[:255],
                headquarters=hq,
                description=desc,
                latitude=state_obj.latitude,
                longitude=state_obj.longitude,
                source_name=source_name[:150],
                source_url=item.get('source_url') or default_source_url,
                verification_status=ver_status,
                last_verified_date=verified_date,
                is_active=True,
            )
            norm_lookup[n_name] = new_dist
            created_count += 1

    return {
        'created': created_count,
        'matched_existing': matched_count,
        'updated_metadata': updated_count,
        'skipped_states': skipped_states,
        'total_districts_now': District.objects.count(),
    }


def detect_district_duplicates():
    """Detect possible duplicate districts within the same State/UT using normalized names & aliases."""
    grouped = defaultdict(list)
    for d in District.objects.select_related('state').all():
        grouped[(d.state_id, normalize_geo_name(d.name))].append(d)
    duplicates = []
    seen_pairs = set()
    for (state_id, norm_name), objs in grouped.items():
        if len(objs) > 1:
            duplicates.append({
                'state': objs[0].state.name if objs[0].state_id else 'Unassigned',
                'normalized_name': norm_name,
                'records': [{'id': o.id, 'name': o.name, 'slug': o.slug} for o in objs],
            })
            seen_pairs.add((state_id, norm_name))
    # Cross-check former_names aliases against canonical names in same state
    for d in District.objects.select_related('state').exclude(former_names=''):
        for alias in re.split(r'[,;/]', d.former_names):
            na = normalize_geo_name(alias)
            if na and (d.state_id, na) in grouped and na != normalize_geo_name(d.name):
                other = grouped[(d.state_id, na)][0]
                if other.id != d.id and (d.state_id, na) not in seen_pairs:
                    duplicates.append({
                        'state': d.state.name if d.state_id else 'Unassigned',
                        'normalized_name': f"{na} (alias)",
                        'records': [
                            {'id': d.id, 'name': d.name, 'slug': d.slug},
                            {'id': other.id, 'name': other.name, 'slug': other.slug},
                        ],
                    })
                    seen_pairs.add((d.state_id, na))
    return duplicates


def check_missing_registry_districts():
    """Compare PostgreSQL District rows against verified registry to report any missing districts."""
    registry = load_india_districts_registry()
    missing = []
    for state_code, payload in registry.get('states', {}).items():
        state_obj = StateOrUT.objects.filter(code=state_code).first()
        if not state_obj:
            missing.append({'state_code': state_code, 'district_name': '[Entire State Missing]'})
            continue
        existing_norms = set()
        for d in District.objects.filter(state=state_obj):
            existing_norms.add(normalize_geo_name(d.name))
            if d.former_names:
                for alias in re.split(r'[,;/]', d.former_names):
                    na = normalize_geo_name(alias)
                    if na:
                        existing_norms.add(na)
        for item in payload.get('districts', []):
            if normalize_geo_name(item['name']) not in existing_norms:
                missing.append({
                    'state_code': state_code,
                    'state_name': state_obj.name,
                    'district_name': item['name'],
                    'headquarters': item.get('headquarters', ''),
                })
    return missing


def get_geographical_coverage_report():
    """
    Build real PostgreSQL state-wise and district-wise tourism coverage metrics.
    Never conflates imported district metadata with actual destination tourism coverage.
    """
    states = list(StateOrUT.objects.all().order_by('name'))
    districts = list(
        District.objects.select_related('state')
        .annotate(dest_count=Count('destinations'))
        .order_by('state__name', 'name')
    )

    by_state = defaultdict(list)
    for d in districts:
        by_state[d.state_id].append(d)

    state_rows = []
    total_with_dests = 0
    total_without_dests = 0
    total_pending = 0
    total_dests = 0

    for s in states:
        s_dists = by_state.get(s.id, [])
        d_total = len(s_dists)
        d_verified = sum(1 for d in s_dists if d.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE))
        d_pending = sum(1 for d in s_dists if d.verification_status == VerificationStatus.PENDING)
        d_with = sum(1 for d in s_dists if d.dest_count > 0)
        d_without = d_total - d_with
        dests_sum = sum(d.dest_count for d in s_dists)
        cov_pct = round((d_with / d_total) * 100, 1) if d_total else 0.0

        total_with_dests += d_with
        total_without_dests += d_without
        total_pending += d_pending
        total_dests += dests_sum

        state_rows.append({
            'id': s.id,
            'name': s.name,
            'slug': s.slug,
            'code': s.code,
            'region_type': s.region_type,
            'region_label': s.get_region_type_display(),
            'capital': s.capital,
            'districts_count': d_total,
            'verified_districts': d_verified,
            'pending_districts': d_pending,
            'districts_with_dests': d_with,
            'districts_without_dests': d_without,
            'total_destinations': dests_sum,
            'tourism_coverage_pct': cov_pct,
        })

    duplicates = detect_district_duplicates()
    missing = check_missing_registry_districts()

    return {
        'total_states': sum(1 for s in states if s.region_type == 'STATE'),
        'total_uts': sum(1 for s in states if s.region_type == 'UT'),
        'total_districts': len(districts),
        'districts_with_destinations': total_with_dests,
        'districts_without_destinations': total_without_dests,
        'districts_pending_verification': total_pending,
        'total_destinations': total_dests,
        'overall_tourism_coverage_pct': round((total_with_dests / len(districts)) * 100, 1) if districts else 0.0,
        'duplicates': duplicates,
        'missing_from_registry': missing,
        'state_rows': state_rows,
        'districts_detail': districts,
    }
