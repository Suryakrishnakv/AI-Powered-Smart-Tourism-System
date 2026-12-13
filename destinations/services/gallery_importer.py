import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q

from core.models import VerificationStatus
from destinations.models import Destination, DestinationImage


UA = {
    'User-Agent': 'IndiaSmartTourism/1.0 (https://github.com/Suryakrishnakv/AI-Powered-Smart-Tourism-System)'
}

GALLERIES_DATA_DIR = os.path.join(settings.BASE_DIR, 'destinations', 'data', 'galleries')

EXCLUDED_IMAGE_TOKENS = (
    'flag_of', 'locator', '_map', 'map_of', 'india_', 'blank_map', 'location_map',
    'logo', 'icon', 'symbol', 'diagram', 'seal_of', 'emblem', 'coat_of_arms',
    'commons-logo', 'wikisource', 'ambox', 'question_book', 'portal', 'stamp_',
    'portrait_of', 'signature_of', 'banner', 'wikivoyage', 'route_map', 'district_map',
)


def _strip_html(raw):
    if not raw:
        return ''
    text = re.sub(r'<[^>]+>', ' ', raw)
    return re.sub(r'\s+', ' ', html.unescape(text)).strip()


def _is_valid_photo_filename(file_title):
    low = (file_title or '').strip().lower()
    if not low.endswith(('.jpg', '.jpeg', '.png', '.webp')):
        return False
    return not any(tok in low for tok in EXCLUDED_IMAGE_TOKENS)


@transaction.atomic
def sync_existing_primary_thumbnails():
    """
    Backfill existing DestinationImage rows and ensure every destination that already has
    a verified main_image / main_image_url holds a corresponding primary DestinationImage row
    without creating duplicate image entries.
    """
    synced = 0
    promoted = 0

    existing_by_dest = {}
    for img in DestinationImage.objects.select_related('destination').order_by('id'):
        existing_by_dest.setdefault(img.destination_id, []).append(img)

    # 1. Ensure each destination that has main_image_url or main_image gets at least one DestinationImage
    for dest in Destination.objects.only(
        'id', 'name', 'main_image', 'main_image_url', 'image_caption',
        'image_attribution', 'source_name', 'source_url', 'verification_status'
    ):
        imgs = existing_by_dest.get(dest.id, [])
        main_url = (dest.main_image_url or '').strip()
        main_file = dest.main_image.name if dest.main_image else ''

        if not imgs and (main_url or main_file):
            is_ver = bool(
                (main_url or main_file)
                and (dest.source_url or 'wikimedia' in main_url.lower() or dest.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LIVE))
            )
            obj = DestinationImage.objects.create(
                destination=dest,
                image=main_file or None,
                image_url=main_url,
                title=dest.name[:200],
                caption=(dest.image_caption or dest.name)[:255],
                alt_text=f"{dest.name} main view"[:255],
                source_name=(dest.source_name or 'Official / Wikimedia Commons')[:200],
                source_url=(dest.source_url or '')[:500],
                photographer_attribution=(dest.image_attribution or '')[:200],
                display_order=1,
                is_primary=True,
                is_verified=is_ver,
            )
            existing_by_dest[dest.id] = [obj]
            synced += 1
        elif imgs:
            has_primary = any(i.is_primary for i in imgs)
            for idx, im in enumerate(imgs):
                changed_fields = []
                if not im.title:
                    im.title = (im.caption or dest.name)[:200]
                    changed_fields.append('title')
                if not im.alt_text:
                    im.alt_text = (im.caption or f"{dest.name} photograph")[:255]
                    changed_fields.append('alt_text')
                if not im.display_order:
                    im.display_order = idx + 1
                    changed_fields.append('display_order')
                if not im.is_verified and (im.image or im.image_url) and (im.source_name or im.source_url):
                    im.is_verified = True
                    changed_fields.append('is_verified')
                if not has_primary and idx == 0:
                    im.is_primary = True
                    changed_fields.append('is_primary')
                    has_primary = True
                    promoted += 1
                if changed_fields:
                    im.save(update_fields=changed_fields + ['updated_at'])

    return {'created_primary': synced, 'promoted_primary': promoted}


def fetch_wikipedia_gallery_candidates(wiki_titles, max_per_title=5, timeout=10):
    """
    Given a list of English Wikipedia article titles, fetches real photographic files embedded
    on each landmark's Wikipedia page + Commons file metadata (thumburl, artist, license, desc).
    Never invents URLs or returns UI logos/maps/flags.
    """
    if not wiki_titles:
        return {}

    article_to_files = {}
    redirects = {}
    normalized = {}

    for i in range(0, len(wiki_titles), 15):
        batch = wiki_titles[i:i + 15]
        q = urllib.parse.urlencode({
            'action': 'query',
            'titles': '|'.join(batch),
            'prop': 'images',
            'imlimit': 50,
            'redirects': 1,
            'format': 'json',
        })
        try:
            req = urllib.request.Request(f'https://en.wikipedia.org/w/api.php?{q}', headers=UA)
            payload = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8'))
            qdata = payload.get('query', {})
            for r in qdata.get('redirects', []):
                redirects[r['from'].lower()] = r['to']
            for n in qdata.get('normalized', []):
                normalized[n['from'].lower()] = n['to']
            for pg in qdata.get('pages', {}).values():
                if 'missing' in pg:
                    continue
                t = (pg.get('title') or '').strip()
                files = [
                    im['title'] for im in pg.get('images', [])
                    if _is_valid_photo_filename(im.get('title', ''))
                ][:max_per_title + 3]
                if t and files:
                    article_to_files[t.lower()] = files
        except Exception:
            pass
        time.sleep(0.05)

    # Supplement with exact Wikimedia Commons Category:<Title> for titles with < max_per_title images
    for orig in wiki_titles:
        k = orig.strip().lower()
        k2 = normalized.get(k, orig).lower()
        k3 = redirects.get(k2, redirects.get(k, k2)).lower()
        cur = article_to_files.get(k) or article_to_files.get(k2) or article_to_files.get(k3) or []
        if len(cur) >= max_per_title:
            continue
        cat_name = re.sub(r'\s*\([^)]*\)$', '', orig).strip()
        q_cm = urllib.parse.urlencode({
            'action': 'query',
            'list': 'categorymembers',
            'cmtitle': f'Category:{cat_name}',
            'cmtype': 'file',
            'cmlimit': max_per_title + 6,
            'format': 'json',
        })
        try:
            req_cm = urllib.request.Request(f'https://commons.wikimedia.org/w/api.php?{q_cm}', headers=UA)
            d_cm = json.loads(urllib.request.urlopen(req_cm, timeout=timeout).read().decode('utf-8'))
            extra = [
                m['title'] for m in d_cm.get('query', {}).get('categorymembers', [])
                if _is_valid_photo_filename(m.get('title', ''))
            ]
            if extra:
                merged = list(dict.fromkeys(cur + extra))[:max_per_title + 3]
                article_to_files[k] = merged
        except Exception:
            pass
        time.sleep(0.03)

    # Deduplicate all file names to query Wikimedia Commons imageinfo in batches of 20
    unique_files = []
    seen_f = set()
    for flist in article_to_files.values():
        for ft in flist:
            if ft not in seen_f:
                seen_f.add(ft)
                unique_files.append(ft)

    file_meta = {}
    for i in range(0, len(unique_files), 20):
        batch = unique_files[i:i + 20]
        q2 = urllib.parse.urlencode({
            'action': 'query',
            'titles': '|'.join(batch),
            'prop': 'imageinfo',
            'iiprop': 'url|extmetadata|mime|size',
            'iiurlwidth': 1000,
            'format': 'json',
        })
        try:
            req2 = urllib.request.Request(f'https://commons.wikimedia.org/w/api.php?{q2}', headers=UA)
            p2 = json.loads(urllib.request.urlopen(req2, timeout=timeout).read().decode('utf-8'))
            for pg in p2.get('query', {}).get('pages', {}).values():
                title = (pg.get('title') or '').strip()
                iis = pg.get('imageinfo') or []
                if not iis:
                    continue
                ii = iis[0]
                width = ii.get('width') or 0
                height = ii.get('height') or 0
                if width and width < 320:
                    continue  # Skip tiny icons
                raw_thumb = (ii.get('thumburl') or ii.get('url') or '').split('?')[0]
                if not raw_thumb:
                    continue
                meta = ii.get('extmetadata', {})
                artist = _strip_html(meta.get('Artist', {}).get('value', ''))[:190]
                lic = _strip_html(meta.get('LicenseShortName', {}).get('value', ''))[:140] or 'Creative Commons'
                desc = _strip_html(meta.get('ImageDescription', {}).get('value', ''))[:240]
                obj_name = _strip_html(meta.get('ObjectName', {}).get('value', ''))[:190]
                clean_fname = re.sub(r'^File:', '', title).rsplit('.', 1)[0].replace('_', ' ').strip()
                file_meta[title] = {
                    'image_url': raw_thumb[:500],
                    'source_url': (ii.get('descriptionurl') or '')[:500],
                    'photographer_attribution': artist or 'Wikimedia Commons Contributor',
                    'license_info': lic,
                    'title': (obj_name or clean_fname)[:200],
                    'caption': (desc or clean_fname)[:255],
                }
        except Exception:
            pass
        time.sleep(0.08)

    resolved = {}
    for orig in wiki_titles:
        k = orig.strip().lower()
        k2 = normalized.get(k, orig).lower()
        k3 = redirects.get(k2, redirects.get(k, k2)).lower()
        files = article_to_files.get(k) or article_to_files.get(k2) or article_to_files.get(k3) or []
        photos = [file_meta[f] for f in files if f in file_meta][:max_per_title]
        if photos:
            resolved[orig] = photos
    return resolved


@transaction.atomic
def import_gallery_records(records):
    """
    Idempotently import verified multi-image DestinationImage records.
    Each record dict must include destination_slug (or destination_id) and image_url.
    Prevents duplicate URLs per destination.
    """
    created = 0
    reused = 0
    skipped = 0

    dest_map = {d.slug: d for d in Destination.objects.only('id', 'slug', 'name', 'main_image_url')}
    existing_urls_by_dest = {}
    for img in DestinationImage.objects.values('destination_id', 'image_url'):
        if img['image_url']:
            existing_urls_by_dest.setdefault(img['destination_id'], set()).add(img['image_url'].split('?')[0].lower())

    for row in records:
        slug = (row.get('destination_slug') or '').strip()
        dest = dest_map.get(slug)
        url = (row.get('image_url') or '').strip()
        if not dest or not url:
            skipped += 1
            continue
        norm_url = url.split('?')[0].lower()
        dest_urls = existing_urls_by_dest.setdefault(dest.id, set())
        if norm_url in dest_urls:
            reused += 1
            continue

        is_pri = bool(row.get('is_primary', False)) and not DestinationImage.objects.filter(destination=dest, is_primary=True).exists()
        DestinationImage.objects.create(
            destination=dest,
            image_url=url[:500],
            title=(row.get('title') or dest.name)[:200],
            caption=(row.get('caption') or dest.name)[:255],
            alt_text=(row.get('alt_text') or row.get('caption') or f"{dest.name} view")[:255],
            source_name=(row.get('source_name') or 'Wikimedia Commons')[:200],
            source_url=(row.get('source_url') or '')[:500],
            license_info=(row.get('license_info') or 'Creative Commons')[:150],
            photographer_attribution=(row.get('photographer_attribution') or '')[:200],
            display_order=int(row.get('display_order') or 1),
            is_primary=is_pri,
            is_verified=bool(row.get('is_verified', True)),
        )
        dest_urls.add(norm_url)
        created += 1

    return {'created': created, 'reused': reused, 'skipped': skipped}


def get_gallery_coverage_report(complete_threshold=3):
    """Return real PostgreSQL gallery coverage metrics across all destinations and images."""
    dests = list(
        Destination.objects.select_related('state', 'district', 'category').annotate(
            gal_cnt=Count('gallery_images', distinct=True),
            ver_gal_cnt=Count('gallery_images', filter=Q(gallery_images__is_verified=True), distinct=True),
        )
    )
    total_dests = len(dests)
    with_any = 0
    with_multiple = 0
    single_only = 0
    complete_galleries = 0
    without_images = 0
    needing_images = []

    for d in dests:
        effective_cnt = max(d.gal_cnt, 1 if (d.main_image or d.main_image_url) else 0)
        if effective_cnt >= 1:
            with_any += 1
        else:
            without_images += 1
        if d.gal_cnt >= 2:
            with_multiple += 1
        elif effective_cnt == 1:
            single_only += 1
        if d.ver_gal_cnt >= complete_threshold:
            complete_galleries += 1
        else:
            needing_images.append({
                'destination': d,
                'gallery_count': d.gal_cnt,
                'verified_count': d.ver_gal_cnt,
                'has_primary_only': effective_cnt == 1 and d.gal_cnt <= 1,
            })

    incomplete_galleries = with_any - complete_galleries
    tot_imgs = DestinationImage.objects.count()
    ver_imgs = DestinationImage.objects.filter(is_verified=True).count()
    pen_imgs = tot_imgs - ver_imgs
    broken_refs = DestinationImage.objects.filter(image='', image_url='').count()
    missing_attr = DestinationImage.objects.filter(
        Q(photographer_attribution='') | Q(source_name='')
    ).count()

    # Prioritize missing-image or single-image popular/major places in admin checklist
    needing_images.sort(key=lambda x: (x['gallery_count'], 0 if x['destination'].is_featured else 1, x['destination'].name))

    return {
        'total_destinations': total_dests,
        'with_any_image': with_any,
        'with_multiple_images': with_multiple,
        'single_image_only': single_only,
        'complete_galleries': complete_galleries,
        'incomplete_galleries': max(0, incomplete_galleries),
        'without_images': without_images,
        'total_gallery_images': tot_imgs,
        'verified_images': ver_imgs,
        'pending_images': pen_imgs,
        'broken_image_refs': broken_refs,
        'missing_attribution': missing_attr,
        'needing_images_sample': needing_images[:80],
    }
