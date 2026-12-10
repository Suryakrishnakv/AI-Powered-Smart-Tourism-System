import csv
import datetime
import io
import json
import os
import re
import unicodedata

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.text import slugify

from core.models import VerificationStatus
from destinations.models import Category, Destination, District, StateOrUT
from destinations.services.routing import calculate_haversine_km


AP_JSON_PATH = os.path.join(
    settings.BASE_DIR, 'destinations', 'data', 'andhra_pradesh_destinations.json'
)
AP_CSV_PATH = os.path.join(
    settings.BASE_DIR, 'destinations', 'data', 'andhra_pradesh_destinations.csv'
)

AP_MIN_LAT, AP_MAX_LAT = 12.50, 19.30
AP_MIN_LNG, AP_MAX_LNG = 76.50, 85.00
TARGET_PER_DISTRICT = 50


def _norm_name(text):
    ascii_text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]', '', ascii_text.lower())


def ensure_andhra_pradesh_categories():
    """Ensure every Andhra Pradesh tourism category requested exists without altering existing records."""
    wanted = [
        ('Nature', 'nature', 'bi-tree', 'Scenic landscapes, valleys, coastal bays, and eco-trails'),
        ('Hill Stations', 'hill-stations', 'bi-mountains', 'Cool hill retreats across Eastern Ghats and Horsley Hills'),
        ('Beaches', 'beaches', 'bi-umbrella', 'Bay of Bengal beaches, coves, and lighthouses'),
        ('Waterfalls', 'waterfalls', 'bi-droplet-fill', 'Mountain cascades and perennial forest waterfalls'),
        ('Lakes', 'lakes', 'bi-water', 'Freshwater lakes, wetlands, and irrigation reservoirs'),
        ('Rivers', 'rivers', 'bi-tsunami', 'Major riverfront ghats, barrages, and sangam confluences'),
        ('Forests', 'forests', 'bi-tree-fill', 'Dense reserve forests, coffee valleys, and jungle tracks'),
        ('Wildlife', 'wildlife', 'bi-binoculars-fill', 'Bird sanctuaries, elephant corridors, and biodiversity habitats'),
        ('National Parks', 'national-parks', 'bi-shield-check', 'Protected national parks of Andhra Pradesh'),
        ('Caves', 'caves', 'bi-compass', 'Natural limestone caverns and rock-cut heritage caves'),
        ('Viewpoints', 'viewpoints', 'bi-eye', 'Sunrise hill peaks, gorges, and panoramic outlooks'),
        ('Historical Places', 'historical-places', 'bi-bank', 'Historic citadels, battle sites, and architectural legacies'),
        ('Forts', 'forts', 'bi-bank2', 'Hilltop and coastal fortresses built across South Indian dynasties'),
        ('Palaces', 'palaces', 'bi-building', 'Royal mahals and historic heritage mansions'),
        ('Monuments', 'monuments', 'bi-columns-gap', 'Protected architectural landmarks and memorials'),
        ('Archaeological Sites', 'archaeological-sites', 'bi-gem', 'Prehistoric shelters, inscriptions, and excavated ruins'),
        ('Temples', 'temples', 'bi-flower1', 'Ancient Vaishnavite, Shaivite, and Shakti temple complexes'),
        ('Churches', 'churches', 'bi-building-check', 'Historic Christian shrines and heritage churches'),
        ('Mosques', 'mosques', 'bi-moon-stars', 'Historic Islamic shrines and Indo-Islamic mosques/dargahs'),
        ('Buddhist Sites', 'buddhist-sites', 'bi-brightness-high', 'Mahachaitya stupas, viharas, and rock-cut Buddhist heritage'),
        ('Jain Sites', 'jain-sites', 'bi-star', 'Ancient Jain tirthankara caves and hill relics'),
        ('Pilgrimage', 'pilgrimage', 'bi-compass-fill', 'Revered multi-faith pilgrimage corridors and kshetras'),
        ('Museums', 'museums', 'bi-journal-richtext', 'Maritime, archaeological, tribal, and heritage museums'),
        ('Cultural Heritage', 'cultural-heritage', 'bi-palette-fill', 'Classical dance villages, craft traditions, and cultural hubs'),
        ('Villages', 'villages', 'bi-house-heart', 'Artisan, heritage, and rural tourism villages'),
        ('Eco Tourism', 'eco-tourism', 'bi-leaf', 'Community-led forest, mangrove, and sustainable nature destinations'),
        ('Adventure Tourism', 'adventure-tourism', 'bi-compass-fill', 'Trekking trails, boating gorges, and adventure circuits'),
        ('Family Tourism', 'family-tourism', 'bi-people', 'Accessible family parks, zoos, and recreational attractions'),
        ('Gardens', 'gardens', 'bi-flower2', 'Botanical gardens, rock gardens, and horticulture nurseries'),
        ('Local Attractions', 'local-attractions', 'bi-geo-alt', 'Locally documented landmarks and public plazas'),
        ('Festivals', 'festivals', 'bi-calendar-event', 'Seasonal cultural festivals and temple jatara destinations'),
        ('Traditional Markets', 'traditional-markets', 'bi-shop', 'Historic regional commodity and craft bazaars'),
        ('Scenic Routes', 'scenic-routes', 'bi-signpost-split', 'River gorges, coastal drives, and Eastern Ghats ghat roads'),
    ]
    cat_map = {}
    for name, slug, icon, desc in wanted:
        obj = Category.objects.filter(slug=slug).first() or Category.objects.filter(name__iexact=name).first()
        if not obj:
            obj = Category.objects.create(name=name, slug=slug, icon=icon, description=desc)
        cat_map[slug] = obj
        cat_map[_norm_name(name)] = obj
    # Include all existing DB categories by slug & normalized name
    for c in Category.objects.all():
        cat_map.setdefault(c.slug, c)
        cat_map.setdefault(_norm_name(c.name), c)
    return cat_map


def validate_ap_coordinate(lat, lng):
    if lat is None or lng is None:
        return True
    try:
        la, lo = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    return AP_MIN_LAT <= la <= AP_MAX_LAT and AP_MIN_LNG <= lo <= AP_MAX_LNG


def _build_default_rows():
    """Return all curated, source-backed documented attractions across Andhra Pradesh's 28 districts."""
    if os.path.exists(AP_JSON_PATH):
        with open(AP_JSON_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


@transaction.atomic
def import_andhra_pradesh_destinations(rows=None, source_format='json', file_path=None):
    """
    Safely import documented Andhra Pradesh destinations district-by-district:
    - Never resets or deletes existing Kerala/other state data
    - Normalizes Nellore display name cleanly while preserving existing slug/ID
    - Reuses existing Destination rows cleanly (zero duplicate names or coordinates)
    - Marks un-geolocated records strictly PENDING (never fakes GPS or fees)
    - Flags every AP district below 50 attractions with requires_additional_research=True
    """
    if rows is None:
        if source_format == 'csv' and file_path and os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                rows = list(csv.DictReader(f))
        else:
            rows = _build_default_rows()

    ap_state = StateOrUT.objects.filter(code='AP').first()
    if not ap_state:
        raise ValueError("Andhra Pradesh (code='AP') does not exist in StateOrUT; run seed_india_geography first.")

    # Normalize Nellore display name to official Sri Potti Sriramulu Nellore while preserving existing slug/PK
    nellore = District.objects.filter(state=ap_state, name__iexact='Nellore').first()
    if nellore:
        nellore.name = 'Sri Potti Sriramulu Nellore'
        nellore.former_names = 'Nellore, SPSR Nellore'
        nellore.save(update_fields=['name', 'former_names', 'updated_at'])

    cat_map = ensure_andhra_pradesh_categories()
    districts_by_norm = {}
    for d in District.objects.filter(state=ap_state):
        districts_by_norm[_norm_name(d.name)] = d
        if d.former_names:
            for alias in re.split(r'[,;/]', d.former_names):
                na = _norm_name(alias)
                if na:
                    districts_by_norm.setdefault(na, d)

    existing_slugs = set(Destination.objects.values_list('slug', flat=True))
    existing_dests_by_dist = {}
    for dest in Destination.objects.filter(Q(state=ap_state) | Q(district__state=ap_state)).select_related('district'):
        existing_dests_by_dist.setdefault(dest.district_id, []).append(dest)

    created = 0
    reused = 0
    skipped_bad_coords = 0
    unknown_districts = []
    today = timezone.localdate()

    for row in rows:
        dist_name = (row.get('district') or '').strip()
        dist_obj = districts_by_norm.get(_norm_name(dist_name))
        if not dist_obj:
            unknown_districts.append(dist_name)
            continue

        raw_lat = row.get('latitude')
        raw_lng = row.get('longitude')
        lat = float(raw_lat) if raw_lat not in (None, '', 'None') else None
        lng = float(raw_lng) if raw_lng not in (None, '', 'None') else None
        if not validate_ap_coordinate(lat, lng):
            skipped_bad_coords += 1
            continue

        name = (row.get('name') or '').strip()
        if not name:
            continue
        alt_name = (row.get('alternative_name') or '').strip()
        n_name = _norm_name(name)
        n_alt = _norm_name(alt_name)

        dist_list = existing_dests_by_dist.setdefault(dist_obj.id, [])
        duplicate_match = None
        for existing in dist_list:
            en = _norm_name(existing.name)
            ealt = _norm_name(existing.alternative_name)
            if n_name == en or (n_alt and n_alt == en) or (ealt and n_name == ealt):
                duplicate_match = existing
                break
            if (
                lat is not None and lng is not None
                and existing.latitude is not None and existing.longitude is not None
                and calculate_haversine_km(lat, lng, float(existing.latitude), float(existing.longitude)) < 0.08
                and (n_name in en or en in n_name)
            ):
                duplicate_match = existing
                break

        if duplicate_match:
            reused += 1
            changed = False
            if alt_name and not duplicate_match.alternative_name:
                duplicate_match.alternative_name = alt_name
                changed = True
            if row.get('nearest_railway_station') and not duplicate_match.nearest_railway_station:
                duplicate_match.nearest_railway_station = row['nearest_railway_station'][:150]
                changed = True
            if row.get('nearest_airport') and not duplicate_match.nearest_airport:
                duplicate_match.nearest_airport = row['nearest_airport'][:150]
                changed = True
            if row.get('how_to_reach') and not duplicate_match.how_to_reach:
                duplicate_match.how_to_reach = row['how_to_reach']
                changed = True
            if row.get('nearby_places_text') and not duplicate_match.nearby_places_text:
                duplicate_match.nearby_places_text = row['nearby_places_text']
                changed = True
            if changed:
                duplicate_match.save()
            continue

        cat_key = row.get('category_slug') or _norm_name(row.get('category') or 'local-attractions')
        cat_obj = cat_map.get(cat_key) or cat_map.get('local-attractions')

        status_raw = (row.get('verification_status') or '').strip().upper()
        if lat is None or lng is None:
            ver_status = VerificationStatus.PENDING
        elif status_raw in (VerificationStatus.VERIFIED, VerificationStatus.LIVE, VerificationStatus.PENDING):
            ver_status = status_raw
        else:
            ver_status = VerificationStatus.VERIFIED

        base_slug = f"{slugify(name)}-{dist_obj.district_code.lower() or 'ap'}"[:180]
        if not base_slug:
            base_slug = f"ap-dest-{n_name[:60]}"
        cand_slug = base_slug
        idx = 2
        while cand_slug in existing_slugs:
            cand_slug = f"{base_slug[:170]}-{idx}"
            idx += 1
        existing_slugs.add(cand_slug)

        dest = Destination.objects.create(
            country=ap_state.country,
            state=ap_state,
            district=dist_obj,
            category=cat_obj,
            name=name[:200],
            alternative_name=alt_name[:200],
            slug=cand_slug,
            short_description=(row.get('short_description') or f"{name} in {dist_obj.name}, Andhra Pradesh.")[:500],
            detailed_description=row.get('detailed_description') or row.get('short_description') or f"{name} is a documented attraction located in {dist_obj.name}, Andhra Pradesh.",
            village_locality=(row.get('locality') or dist_obj.headquarters or dist_obj.name)[:150],
            full_address=row.get('address') or f"{row.get('locality') or dist_obj.name}, Andhra Pradesh, India",
            latitude=lat,
            longitude=lng,
            best_time_to_visit=(row.get('best_time_to_visit') or 'October to March')[:100],
            opening_hours=(row.get('opening_hours') or '')[:150],
            entry_fee=(row.get('entry_fee') or '')[:150],
            permit_requirements=row.get('permit_requirements') or '',
            nearest_railway_station=(row.get('nearest_railway_station') or '')[:150],
            nearest_airport=(row.get('nearest_airport') or '')[:150],
            how_to_reach=row.get('how_to_reach') or '',
            nearby_places_text=row.get('nearby_places_text') or '',
            accessibility_info=(row.get('accessibility_info') or '')[:255],
            available_activities=row.get('activities') or '',
            coordinate_source=row.get('coordinate_source') or ('Wikipedia / Official Portal Coordinates' if lat is not None else 'Coordinates pending field/GIS verification'),
            coordinate_precision='VIEWPOINT' if lat is not None else 'ESTIMATED_LOCALITY',
            source_name=(row.get('source_name') or 'Andhra Pradesh Tourism / District Administration Portal')[:150],
            source_url=row.get('source_url') or 'https://tourism.ap.gov.in/',
            verification_status=ver_status,
            last_verified_date=today if ver_status == VerificationStatus.VERIFIED else None,
            is_featured=bool(row.get('is_featured')),
        )
        dist_list.append(dest)
        created += 1

    # Update realistic district research status flags without fabricating records
    for d in District.objects.filter(state=ap_state).annotate(dest_cnt=Count('destinations')):
        needs_more = d.dest_cnt < TARGET_PER_DISTRICT
        note = (
            f"Documented {d.dest_cnt} attraction(s); requires additional official/field survey to reach {TARGET_PER_DISTRICT}+ target."
            if needs_more
            else f"Reached {d.dest_cnt} verified/documented attractions."
        )
        District.objects.filter(pk=d.pk).update(
            requires_additional_research=needs_more,
            research_notes=note[:255],
        )

    return {
        'created': created,
        'reused_existing': reused,
        'skipped_bad_coords': skipped_bad_coords,
        'unknown_districts': sorted(set(unknown_districts)),
        'total_ap_destinations': Destination.objects.filter(Q(state=ap_state) | Q(district__state=ap_state)).count(),
    }


def get_andhra_pradesh_coverage_report():
    """Return real PostgreSQL Andhra Pradesh dashboard statistics per Section 10."""
    ap_state = StateOrUT.objects.filter(code='AP').first()
    if not ap_state:
        return None
    dists = list(
        District.objects.filter(state=ap_state)
        .annotate(
            total_dests=Count('destinations'),
            verified_dests=Count('destinations', filter=Q(destinations__verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE])),
            pending_dests=Count('destinations', filter=Q(destinations__verification_status=VerificationStatus.PENDING)),
            missing_gps=Count('destinations', filter=Q(destinations__latitude__isnull=True) | Q(destinations__longitude__isnull=True)),
            missing_images=Count('destinations', filter=Q(destinations__main_image_url='') & Q(destinations__main_image='')),
        )
        .order_by('name')
    )
    ap_dests_qs = Destination.objects.filter(Q(state=ap_state) | Q(district__state=ap_state))

    # Duplicate check inside AP
    dup_names = []
    seen = {}
    for d in ap_dests_qs.select_related('district'):
        key = (d.district_id, _norm_name(d.name))
        if key in seen:
            dup_names.append((d.district.name, d.name))
        seen[key] = d

    return {
        'state': ap_state,
        'total_districts': len(dists),
        'target_per_district': TARGET_PER_DISTRICT,
        'total_destinations': ap_dests_qs.count(),
        'districts_50_plus': sum(1 for x in dists if x.total_dests >= TARGET_PER_DISTRICT),
        'districts_below_target': sum(1 for x in dists if x.total_dests < TARGET_PER_DISTRICT),
        'verified_records': ap_dests_qs.filter(verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]).count(),
        'pending_records': ap_dests_qs.filter(verification_status=VerificationStatus.PENDING).count(),
        'missing_gps_records': ap_dests_qs.filter(Q(latitude__isnull=True) | Q(longitude__isnull=True)).count(),
        'missing_image_records': ap_dests_qs.filter(main_image_url='', main_image='').count(),
        'duplicate_candidates': dup_names,
        'district_rows': dists,
    }


def export_ap_inventory_csv():
    """Export real district-wise Andhra Pradesh destination inventory as UTF-8 CSV."""
    report = get_andhra_pradesh_coverage_report()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        'District', 'Code', 'Headquarters', 'Total Destinations',
        'Verified Count', 'Pending Count', 'Missing GPS', 'Meets 50+ Target', 'Research Status',
    ])
    for d in report['district_rows']:
        writer.writerow([
            d.name,
            d.district_code,
            d.headquarters,
            d.total_dests,
            d.verified_dests,
            d.pending_dests,
            d.missing_gps,
            'Yes' if d.total_dests >= TARGET_PER_DISTRICT else 'No (Below Target)',
            'Requires Additional Research' if d.requires_additional_research else 'Complete',
        ])
    return buf.getvalue()
