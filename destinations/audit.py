import json
import math
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from core.models import VerificationStatus
from .models import Destination, District


RESTRICTED_KEYWORDS = (
    'closed', 'prohibited', 'restricted', 'private', 'permit mandatory',
    'not allowed', 'decommissioned', 'barricaded',
)


@lru_cache(maxsize=1)
def _load_district_polygons():
    """Load official Kerala district boundaries from static GeoJSON once per process."""
    geojson_path = Path(settings.BASE_DIR) / 'static' / 'data' / 'kerala_districts.geojson'
    with open(geojson_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return {
        ft['properties']['slug']: ft['geometry']
        for ft in data.get('features', [])
        if ft.get('properties', {}).get('slug')
    }


def _point_in_ring(lon, lat, ring):
    """Standard ray-casting point-in-polygon check on a linear coordinate ring."""
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _point_in_geometry(lon, lat, geometry):
    """Evaluate point-in-polygon across Polygon and MultiPolygon GeoJSON geometries."""
    if not geometry:
        return True
    gtype = geometry.get('type')
    coords = geometry.get('coordinates', [])
    polygons = [coords] if gtype == 'Polygon' else coords
    return any(_point_in_ring(lon, lat, poly[0]) for poly in polygons if poly)


def _haversine_meters(lat1, lon1, lat2, lon2):
    """Return great-circle distance in meters between two WGS84 coordinates."""
    earth_r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * earth_r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def build_destination_audit_report(district_slug='', verification_status='', issue_type=''):
    """
    Execute a strictly read-only data quality audit across all destination records.
    Returns statewide summary metrics plus rows filtered by district, verification
    status, and anomaly type for administrative review.
    """
    all_destinations = list(
        Destination.objects.select_related('district', 'category').order_by('district__name', 'name')
    )
    all_districts = list(District.objects.all().order_by('name'))
    district_polygons = _load_district_polygons()
    today = timezone.now().date()

    # Pre-pass groupings for duplicate names, coordinates, and shared image URLs
    norm_name_groups = defaultdict(list)
    exact_coord_groups = defaultdict(list)
    image_url_groups = defaultdict(list)

    for dest in all_destinations:
        base_name = re.sub(r'\s*\([^)]*\)', '', dest.name).strip().lower()
        norm_name_groups[base_name].append(dest)
        if dest.latitude is not None and dest.longitude is not None:
            exact_coord_groups[(dest.latitude, dest.longitude)].append(dest)
        if dest.main_image_url:
            image_url_groups[dest.main_image_url].append(dest)

    # Detect close proximity pairs (< 80 m) in a spatial window pass
    close_pair_ids = set()
    close_proximity_pairs = []
    n_total = len(all_destinations)
    for i in range(n_total):
        d1 = all_destinations[i]
        if d1.latitude is None or d1.longitude is None:
            continue
        la1, lo1 = float(d1.latitude), float(d1.longitude)
        for j in range(i + 1, n_total):
            d2 = all_destinations[j]
            if d2.latitude is None or d2.longitude is None:
                continue
            la2, lo2 = float(d2.latitude), float(d2.longitude)
            if abs(la1 - la2) < 0.002 and abs(lo1 - lo2) < 0.002:
                dist_m = _haversine_meters(la1, lo1, la2, lo2)
                if dist_m < 80.0:
                    close_pair_ids.add(d1.id)
                    close_pair_ids.add(d2.id)
                    close_proximity_pairs.append({
                        'distance_m': round(dist_m, 1),
                        'first': d1,
                        'second': d2,
                        'is_exact': (d1.latitude == d2.latitude and d1.longitude == d2.longitude),
                    })

    status_counts = {choice[0]: 0 for choice in VerificationStatus.choices}
    dist_stats_map = {
        d.slug: {
            'district': d,
            'total': 0,
            'verified': 0,
            'pending': 0,
            'estimated': 0,
            'expired': 0,
            'missing_gps': 0,
            'out_of_district': 0,
            'missing_image': 0,
            'missing_ver_date': 0,
            'flags': 0,
        }
        for d in all_districts
    }

    missing_gps_count = 0
    out_of_district_count = 0
    cross_district_overlap_count = 0
    missing_image_count = 0
    missing_desc_count = 0
    missing_source_url_count = 0
    missing_ver_date_count = 0
    restricted_access_count = 0

    all_rows = []
    for dest in all_destinations:
        st_key = dest.verification_status
        status_counts[st_key] = status_counts.get(st_key, 0) + 1
        dstat = dist_stats_map.get(dest.district.slug)
        if dstat is not None:
            dstat['total'] += 1
            if st_key == VerificationStatus.VERIFIED:
                dstat['verified'] += 1
            elif st_key == VerificationStatus.PENDING:
                dstat['pending'] += 1
            elif st_key == VerificationStatus.ESTIMATED:
                dstat['estimated'] += 1
            elif st_key == VerificationStatus.EXPIRED:
                dstat['expired'] += 1

        issues = []
        issue_codes = set()

        # 1. Duplicate normalized name
        base_name = re.sub(r'\s*\([^)]*\)', '', dest.name).strip().lower()
        if len(norm_name_groups[base_name]) > 1:
            issue_codes.add('duplicate_name')
            issues.append('Duplicate / Matching Base Name')

        # 2. Missing GPS or zero coordinates
        if dest.latitude is None or dest.longitude is None or (float(dest.latitude) == 0.0 and float(dest.longitude) == 0.0):
            missing_gps_count += 1
            if dstat:
                dstat['missing_gps'] += 1
            issue_codes.add('missing_gps')
            issues.append('Missing GPS Coordinates')
        else:
            la, lo = float(dest.latitude), float(dest.longitude)
            # 3. GeoJSON District Boundary Check
            assigned_geom = district_polygons.get(dest.district.slug)
            if assigned_geom and not _point_in_geometry(lo, la, assigned_geom):
                out_of_district_count += 1
                if dstat:
                    dstat['out_of_district'] += 1
                issue_codes.add('out_of_district')
                matching_other = [
                    slug for slug, geom in district_polygons.items()
                    if slug != dest.district.slug and _point_in_geometry(lo, la, geom)
                ]
                if matching_other:
                    cross_district_overlap_count += 1
                    issue_codes.add('cross_district')
                    issues.append(f"Coordinate inside {', '.join(matching_other)} polygon")
                else:
                    issues.append('Coordinate slightly outside coastal/border polygon')

            # 4. Exact or close (<80m) coordinates
            if len(exact_coord_groups[(dest.latitude, dest.longitude)]) > 1:
                issue_codes.add('duplicate_coords')
                issues.append('Exact Duplicate GPS Coordinate')
            elif dest.id in close_pair_ids:
                issue_codes.add('close_coords')
                issues.append('Shares Proximity (<80 m) with Nearby Landmark')

        # 5. Images check (missing or reused external URL)
        if not dest.main_image_url and not dest.main_image:
            missing_image_count += 1
            if dstat:
                dstat['missing_image'] += 1
            issue_codes.add('missing_image')
            issues.append('Fallback SVG Only (No External Photo)')
        elif dest.main_image_url and len(image_url_groups[dest.main_image_url]) > 1:
            issue_codes.add('duplicate_image')
            issues.append('Shared External Image URL')

        # 6. Description / Locality / Address / Source URL / Date / Fee / Hours
        if not dest.short_description.strip() or not dest.detailed_description.strip():
            missing_desc_count += 1
            issue_codes.add('missing_desc')
            issues.append('Missing Description')
        if not dest.source_url.strip():
            missing_source_url_count += 1
            issue_codes.add('missing_source')
            issues.append('Missing Source URL')
        if not dest.last_verified_date:
            missing_ver_date_count += 1
            if dstat:
                dstat['missing_ver_date'] += 1
            issue_codes.add('missing_ver_date')
            issues.append('Missing Last Verified Date')
        if dest.valid_until and dest.valid_until < today and dest.verification_status == VerificationStatus.VERIFIED:
            issue_codes.add('expired_validity')
            issues.append('Validity Date Passed')

        # 7. Access & status review
        if dest.verification_status != VerificationStatus.VERIFIED:
            issue_codes.add('non_verified')
            issues.append(f'Status is {dest.verification_status} (Manual Review Required)')

        access_blob = f"{dest.short_description} {dest.entry_fee} {dest.opening_hours} {dest.permit_requirements}".lower()
        if any(kw in access_blob for kw in RESTRICTED_KEYWORDS):
            restricted_access_count += 1
            issue_codes.add('restricted_access')
            if dest.verification_status == VerificationStatus.VERIFIED:
                issues.append('Contains Access/Permit/Closure Advisory')

        if issues and dstat:
            dstat['flags'] += 1

        all_rows.append({
            'destination': dest,
            'issues': issues,
            'issue_codes': issue_codes,
            'has_issues': bool(issues),
            'admin_edit_url': reverse('admin:destinations_destination_change', args=[dest.id]),
            'detail_url': dest.get_absolute_url(),
        })

    # Apply requested UI filters without altering global summary KPIs
    filtered_rows = []
    for row in all_rows:
        d = row['destination']
        if district_slug and d.district.slug != district_slug:
            continue
        if verification_status and d.verification_status != verification_status:
            continue
        if issue_type and issue_type != 'all':
            if issue_type == 'any_flag':
                if not row['has_issues']:
                    continue
            elif issue_type not in row['issue_codes']:
                continue
        filtered_rows.append(row)

    duplicate_images = [
        {'url': url, 'destinations': dests}
        for url, dests in image_url_groups.items()
        if len(dests) > 1
    ]
    exact_duplicate_coords = [
        {'lat': lat, 'lng': lng, 'destinations': dests}
        for (lat, lng), dests in exact_coord_groups.items()
        if len(dests) > 1
    ]

    return {
        'generated_at': timezone.now(),
        'total_destinations': len(all_destinations),
        'districts_count': len(all_districts),
        'all_districts': all_districts,
        'status_choices': VerificationStatus.choices,
        'status_counts': status_counts,
        'district_summary': list(dist_stats_map.values()),
        'kpis': {
            'verified': status_counts.get(VerificationStatus.VERIFIED, 0),
            'pending': status_counts.get(VerificationStatus.PENDING, 0),
            'estimated': status_counts.get(VerificationStatus.ESTIMATED, 0),
            'expired': status_counts.get(VerificationStatus.EXPIRED, 0),
            'duplicate_names': sum(1 for v in norm_name_groups.values() if len(v) > 1),
            'exact_duplicate_coords': len(exact_duplicate_coords),
            'close_proximity_pairs': len(close_proximity_pairs),
            'out_of_district_gps': out_of_district_count,
            'cross_district_overlap': cross_district_overlap_count,
            'missing_gps': missing_gps_count,
            'missing_images': missing_image_count,
            'duplicate_images': len(duplicate_images),
            'missing_descriptions': missing_desc_count,
            'missing_source_urls': missing_source_url_count,
            'missing_verified_dates': missing_ver_date_count,
            'restricted_access': restricted_access_count,
            'manual_verification_total': sum(
                1 for d in all_destinations if d.verification_status != VerificationStatus.VERIFIED
            ),
        },
        'exact_duplicate_coords': exact_duplicate_coords,
        'close_proximity_pairs': close_proximity_pairs,
        'duplicate_images': duplicate_images,
        'filtered_rows': filtered_rows,
        'filtered_count': len(filtered_rows),
        'selected_district': district_slug,
        'selected_status': verification_status,
        'selected_issue': issue_type or 'all',
    }
