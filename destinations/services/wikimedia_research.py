import json
import re
import time
import urllib.parse
import urllib.request

from destinations.services.state_importer import norm_geo_key, validate_state_coordinate


UA = {
    'User-Agent': 'IndiaSmartTourism/1.0 (https://github.com/Suryakrishnakv/AI-Powered-Smart-Tourism-System; educational-research)'
}

# Keywords indicating non-attraction administrative/news Wikipedia pages to exclude
EXCLUDE_TITLE_PATTERNS = re.compile(
    r'(assembly constituency|lok sabha constituency|vidhan sabha|election|parliamentary constituency|'
    r'tehsil|taluka|mandal|community development block|subdivision|railway accident|air crash|helicopter crash|'
    r'floods|earthquake|census|district$|municipal corporation|gram panchayat|list of )',
    re.IGNORECASE,
)

# Category inference rules based on attraction title/description
CATEGORY_RULES = [
    (re.compile(r'\b(monastery|gompa|stupa|pagoda|buddha|vihara)\b', re.I), 'Buddhist Sites'),
    (re.compile(r'\b(temple|mandir|devalaya|mandir|mahadev|shiva|vishnu|devi|peeth|kshetra|linga)\b', re.I), 'Temples'),
    (re.compile(r'\b(church|cathedral|basilica|chapel)\b', re.I), 'Churches'),
    (re.compile(r'\b(mosque|masjid|dargah|jama masjid|imambara)\b', re.I), 'Mosques'),
    (re.compile(r'\b(gurudwara|gurdwara|sahib)\b', re.I), 'Gurudwaras'),
    (re.compile(r'\b(national park|tiger reserve|biosphere reserve)\b', re.I), 'National Parks'),
    (re.compile(r'\b(wildlife sanctuary|bird sanctuary|sanctuary)\b', re.I), 'Wildlife Sanctuaries'),
    (re.compile(r'\b(waterfall|falls|cascade)\b', re.I), 'Waterfalls'),
    (re.compile(r'\b(lake|tso|sarovar|tal|kund|talao|beel)\b', re.I), 'Lakes'),
    (re.compile(r'\b(fort|qila|killa|citadel|garhi|garh)\b', re.I), 'Forts'),
    (re.compile(r'\b(palace|mahal|rajbari|haveli|bhawan)\b', re.I), 'Palaces'),
    (re.compile(r'\b(museum|planetarium|science centre|science center|gallery)\b', re.I), 'Museums'),
    (re.compile(r'\b(cave|caves|rock shelter|petroglyph|caverns)\b', re.I), 'Caves'),
    (re.compile(r'\b(beach|sea beach|coast)\b', re.I), 'Beaches'),
    (re.compile(r'\b(island|dvipa|dwip)\b', re.I), 'Islands'),
    (re.compile(r'\b(pass|la\b|peak|mount|hill|hills|ridge|valley|glacier)\b', re.I), 'Mountains & Valleys'),
    (re.compile(r'\b(archaeolog|ruins|excavat|rock edict|pillar|ashoka|harappan|indus)\b', re.I), 'Archaeological Sites'),
    (re.compile(r'\b(memorial|monument|gate|tower|statue|tomb|mausoleum|cenotaph|bridge)\b', re.I), 'Historical Monuments'),
    (re.compile(r'\b(garden|botanical|zoo|zoological park|biological park|tea estate)\b', re.I), 'Gardens'),
    (re.compile(r'\b(view\s?point|sunset|sunrise|peak point|cliff)\b', re.I), 'Scenic Viewpoints'),
    (re.compile(r'\b(trek|trail|hot spring|geyser)\b', re.I), 'Trekking Locations'),
    (re.compile(r'\b(river|sangam|ghat|gorge)\b', re.I), 'Rivers'),
    (re.compile(r'\b(forest|reserve forest|eco)\b', re.I), 'Eco Tourism'),
    (re.compile(r'\b(village|tribal|craft|heritage village)\b', re.I), 'Traditional Villages'),
]


def infer_category_name(title, extract=''):
    text = f"{title} {extract}"
    for pattern, cat_name in CATEGORY_RULES:
        if pattern.search(text):
            return cat_name
    return 'Nature'


def http_get_json(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def nominatim_geocode(query):
    """Return (lat, lng, boundingbox) or None from Nominatim with polite rate limit."""
    q = urllib.parse.urlencode({'q': query, 'format': 'json', 'limit': 1})
    try:
        data = http_get_json(f"https://nominatim.openstreetmap.org/search?{q}", timeout=10)
        time.sleep(1.05)
        if data:
            return float(data[0]['lat']), float(data[0]['lon']), data[0].get('boundingbox')
    except Exception:
        return None
    return None


def wiki_api(params):
    q = urllib.parse.urlencode({**params, 'format': 'json'})
    return http_get_json(f"https://en.wikipedia.org/w/api.php?{q}", timeout=15)


def wiki_geosearch(lat, lng, radius_m=10000, limit=50):
    try:
        res = wiki_api({
            'action': 'query',
            'list': 'geosearch',
            'gscoord': f"{lat}|{lng}",
            'gsradius': min(10000, radius_m),
            'gslimit': min(50, limit),
        })
        return [item['title'] for item in res.get('query', {}).get('geosearch', [])]
    except Exception:
        return []


def wiki_search_titles(query, limit=30):
    try:
        res = wiki_api({
            'action': 'query',
            'list': 'search',
            'srsearch': query,
            'srlimit': min(50, limit),
        })
        return [item['title'] for item in res.get('query', {}).get('search', [])]
    except Exception:
        return []


def wiki_category_members(category_title, limit=50, depth=1):
    titles = []
    subcats = []
    try:
        res = wiki_api({
            'action': 'query',
            'list': 'categorymembers',
            'cmtitle': category_title,
            'cmlimit': min(200, limit),
        })
        for item in res.get('query', {}).get('categorymembers', []):
            t = item.get('title', '')
            if item.get('ns') == 14 and depth > 0:
                subcats.append(t)
            elif item.get('ns') == 0:
                titles.append(t)
        if depth > 0:
            for sc in subcats[:12]:
                titles.extend(wiki_category_members(sc, limit=limit, depth=depth - 1))
    except Exception:
        pass
    return list(dict.fromkeys(titles))


def fetch_verified_wiki_pages(titles, state_code, filter_non_tourist=True):
    """
    Batch-fetch Wikipedia pages returning verified coordinates (validated inside state bounds),
    clean factual summaries, article source URL, and Wikimedia Commons thumbnail URLs.
    """
    results = []
    cleaned_titles = []
    seen = set()
    for t in titles:
        if not t or t in seen:
            continue
        if filter_non_tourist and EXCLUDE_TITLE_PATTERNS.search(t):
            continue
        seen.add(t)
        cleaned_titles.append(t)

    for i in range(0, len(cleaned_titles), 20):
        batch = cleaned_titles[i:i + 20]
        try:
            res = wiki_api({
                'action': 'query',
                'titles': '|'.join(batch),
                'prop': 'coordinates|pageimages|extracts|info',
                'pithumbsize': 900,
                'exintro': 1,
                'explaintext': 1,
                'exchars': 700,
                'inprop': 'url',
                'redirects': 1,
            })
        except Exception:
            continue
        pages = res.get('query', {}).get('pages', {})
        for page in pages.values():
            if 'missing' in page:
                continue
            title = (page.get('title') or '').strip()
            if not title or (filter_non_tourist and EXCLUDE_TITLE_PATTERNS.search(title)):
                continue
            extract = (page.get('extract') or '').strip()
            if not extract or len(extract) < 35:
                continue
            coords_list = page.get('coordinates') or []
            lat = coords_list[0].get('lat') if coords_list else None
            lng = coords_list[0].get('lon') if coords_list else None
            if lat is not None and lng is not None and not validate_state_coordinate(state_code, lat, lng):
                # Reject coordinates outside state borders
                continue
            thumb = (page.get('thumbnail') or {}).get('source') or ''
            pageimage = page.get('pageimage') or ''
            fullurl = page.get('fullurl') or ''
            results.append({
                'title': title,
                'norm_title': norm_geo_key(title),
                'extract': extract,
                'latitude': round(float(lat), 6) if lat is not None else None,
                'longitude': round(float(lng), 6) if lng is not None else None,
                'image_url': thumb,
                'image_attribution': f"Wikimedia Commons / Wikipedia ({pageimage})" if thumb else '',
                'source_url': fullurl,
                'source_name': 'Wikipedia & Wikimedia Commons',
                'category': infer_category_name(title, extract),
            })
        time.sleep(0.15)
    return results
