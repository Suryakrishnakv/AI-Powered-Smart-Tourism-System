import json
import os
import time
import urllib.parse
import urllib.request

from django.conf import settings

from destinations.services.state_importer import (
    STATES_DATA_DIR,
    validate_state_coordinate,
)


UA = {
    'User-Agent': 'IndiaSmartTourism/1.0 (https://github.com/Suryakrishnakv/AI-Powered-Smart-Tourism-System)'
}


def wiki_batch_fetch(titles, exchars=600, timeout=8):
    """Fetch Wikipedia coordinates, Commons thumbnails, extracts, and canonical URLs for <= 20 titles."""
    if not titles:
        return {}, {}
    q = urllib.parse.urlencode({
        'action': 'query',
        'titles': '|'.join(titles[:20]),
        'prop': 'coordinates|pageimages|extracts|info',
        'pithumbsize': 900,
        'exintro': 1,
        'explaintext': 1,
        'exchars': exchars,
        'inprop': 'url',
        'redirects': 1,
        'format': 'json',
    })
    req = urllib.request.Request(f'https://en.wikipedia.org/w/api.php?{q}', headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode('utf-8'))
    qdata = payload.get('query', {})
    pages = qdata.get('pages', {})
    redirects = {r['from'].lower(): r['to'] for r in qdata.get('redirects', []) if 'from' in r and 'to' in r}
    normalized = {n['from'].lower(): n['to'] for n in qdata.get('normalized', []) if 'from' in n and 'to' in n}
    by_title = {}
    for pg in pages.values():
        if 'missing' in pg:
            continue
        t = (pg.get('title') or '').strip()
        if t:
            by_title[t.lower()] = pg
    return by_title, {'redirects': redirects, 'normalized': normalized}


def resolve_wiki_page(wtitle, by_title, alias_maps):
    if not wtitle:
        return None
    key = wtitle.strip().lower()
    if key in by_title:
        return by_title[key]
    norm_to = alias_maps.get('normalized', {}).get(key, wtitle).lower()
    if norm_to in by_title:
        return by_title[norm_to]
    red_to = alias_maps.get('redirects', {}).get(norm_to, alias_maps.get('redirects', {}).get(key))
    if red_to and red_to.lower() in by_title:
        return by_title[red_to.lower()]
    return None


def enrich_curated_places(state_slug, state_code, state_name, curated_places, write_json=True):
    """
    Takes a list of verified place dicts:
      {name, district, locality, category, wiki_title, official_website, permit_requirements, short_description, [latitude, longitude]}
    Enriches verified WGS84 GPS coordinates, Wikimedia Commons photos, extracts, and Wikipedia URLs via Wikipedia API.
    Never invents coordinates or unrelated photos. Ungeolocated places stay strict PENDING.
    """
    titles = sorted({p['wiki_title'] for p in curated_places if p.get('wiki_title')})
    by_title = {}
    all_redirects = {}
    all_normalized = {}

    for i in range(0, len(titles), 20):
        batch = titles[i:i + 20]
        try:
            bt, amap = wiki_batch_fetch(batch)
            by_title.update(bt)
            all_redirects.update(amap.get('redirects', {}))
            all_normalized.update(amap.get('normalized', {}))
        except Exception:
            pass
        time.sleep(0.1)

    alias_maps = {'redirects': all_redirects, 'normalized': all_normalized}
    out_rows = []
    for item in curated_places:
        name = item['name'].strip()
        dist = item['district'].strip()
        wtitle = (item.get('wiki_title') or '').strip()
        pg = resolve_wiki_page(wtitle, by_title, alias_maps)

        lat = item.get('latitude')
        lng = item.get('longitude')
        official = item.get('official_website') or ''
        src_url = official
        src_name = f"{dist} District Administration / {state_name} Tourism"
        img_url = item.get('image_url') or ''
        img_attr = item.get('image_attribution') or ''
        desc = item.get('short_description') or f"{name} is a documented tourism attraction in {dist} district, {state_name}."
        detailed = desc

        if pg:
            coords = pg.get('coordinates') or []
            if coords and (lat is None or lng is None):
                c_lat, c_lng = coords[0].get('lat'), coords[0].get('lon')
                if validate_state_coordinate(state_code, c_lat, c_lng):
                    lat = round(float(c_lat), 6)
                    lng = round(float(c_lng), 6)
            if pg.get('fullurl'):
                src_url = pg['fullurl']
                src_name = f"Wikipedia & {state_name} Tourism"
            thumb = (pg.get('thumbnail') or {}).get('source') or ''
            if thumb and not img_url:
                img_url = thumb
                img_attr = f"Wikimedia Commons ({pg.get('pageimage', 'verified photo')})"
            ext = (pg.get('extract') or '').strip()
            if len(ext) > 50 and not item.get('keep_custom_desc'):
                detailed = ext[:650]
                if not item.get('short_description'):
                    desc = ext[:290]

        has_gps = lat is not None and lng is not None and validate_state_coordinate(state_code, lat, lng)
        urls_list = [u for u in (official, pg.get('fullurl') if pg else '', item.get('research_source_urls') or '') if u]
        merged_sources = '\n'.join(dict.fromkeys(urls_list))
        out_rows.append({
            'name': name,
            'alternative_name': item.get('alternative_name') or '',
            'local_language_name': item.get('local_language_name') or '',
            'district': dist,
            'locality': item.get('locality') or dist,
            'category': item.get('category') or 'Nature',
            'subcategory': item.get('subcategory') or '',
            'attraction_type': item.get('attraction_type') or 'POPULAR',
            'tourist_significance': item.get('tourist_significance') or '',
            'latitude': round(float(lat), 6) if has_gps else None,
            'longitude': round(float(lng), 6) if has_gps else None,
            'image_url': img_url,
            'image_attribution': img_attr,
            'image_source': 'Wikimedia Commons' if img_url else '',
            'source_url': src_url,
            'source_name': src_name,
            'research_source_urls': merged_sources,
            'official_website': official,
            'permit_requirements': item.get('permit_requirements') or '',
            'short_description': desc[:290],
            'detailed_description': detailed,
            'best_time_to_visit': item.get('best_time_to_visit') or 'October to April',
            'verification_status': 'VERIFIED' if (has_gps and src_url) else 'PENDING',
        })

    out_path = os.path.join(STATES_DATA_DIR, f"{state_slug}.json")
    if write_json:
        os.makedirs(STATES_DATA_DIR, exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(out_rows, f, indent=2, ensure_ascii=False)
    return out_path, out_rows
