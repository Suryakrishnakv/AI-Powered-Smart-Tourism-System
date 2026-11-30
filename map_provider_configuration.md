# Interactive Map Provider Configuration Guide

**Project:** Kerala Smart Tourism System (`D:\Surya\SmartTourism`)  
**Django / Python / DB:** Django `6.1.3` | Python `3.13.4` | PostgreSQL `18.3` (`smart_tourism_db`)  
**Updated:** `2026-11-30`

---

## 1. Active Dual-Provider Architecture

The interactive map ([kerala_map.html](file:///d:/Surya/SmartTourism/templates/destinations/kerala_map.html)) and backend routing/place proxy ([destinations/services/routing.py](file:///d:/Surya/SmartTourism/destinations/services/routing.py), [destinations/services/places.py](file:///d:/Surya/SmartTourism/destinations/services/places.py)) operate a **Dual-Provider Engine** configured via [config/settings.py](file:///d:/Surya/SmartTourism/config/settings.py):

| Mode | Trigger Condition | Map Rendering & Layers | Routing Engine | Places & Geocoding | Traffic Layer |
|---|---|---|---|---|---|
| **Google Maps Platform (Primary)** | `GOOGLE_MAPS_BROWSER_KEY` configured in `.env` (with active Google Cloud Billing Account) | Google Maps JavaScript API (`v=weekly`) + `@googlemaps/markerclusterer` (**Road**, **Satellite**, **Terrain**, **Hybrid**) | Backend **Routes API v2** (`computeRoutes` + waypoint optimization + steps + alternatives) | Backend **Places API (New)** (`searchNearby` with minimal FieldMask) + **Geocoding API** | Native `google.maps.TrafficLayer` enabled |
| **Licensed Open / Keyless Fallback (Default without Key)** | `GOOGLE_MAPS_BROWSER_KEY` blank or `MAP_PREFERRED_PROVIDER=leaflet` | **Leaflet 1.9.4** + `Leaflet.markercluster 1.5.3` (**Esri Street Road**, **Esri World Imagery Satellite**, **OpenTopoMap Terrain**, **Esri Hybrid Labels**) | Cached **OSRM** (`router.project-osrm.org/route/v1/`) + local 2-opt TSP + `1.35x` Haversine fallback | Verified Kerala DB + cached OpenStreetMap **Overpass** & **Nominatim** | **Disabled transparently** (never simulated) |

---

## 2. Environment Variables (`.env`)

Copy keys into `.env` (never commit `.env` — excluded by [.gitignore](file:///d:/Surya/SmartTourism/.gitignore)):

```env
GOOGLE_MAPS_BROWSER_KEY=
GOOGLE_MAPS_SERVER_KEY=
GOOGLE_MAPS_MAP_ID=
MAP_PREFERRED_PROVIDER=auto
ROUTES_CACHE_TTL_MINUTES=360
PLACES_CACHE_TTL_MINUTES=720
```

### API Key Separation & Restrictions (Mandatory in Production)

1. **`GOOGLE_MAPS_BROWSER_KEY` (Frontend Only):**
   - Rendered in `kerala_map.html` template context **only** when Google Maps mode is active.
   - Restrict in Google Cloud Console under **Application restrictions -> Websites (HTTP referrers)** (`http://127.0.0.1:8000/*`, `https://yourdomain.com/*`).
   - Restrict under **API restrictions** strictly to **Maps JavaScript API**.
2. **`GOOGLE_MAPS_SERVER_KEY` (Backend Only — Never Exposed to Browser):**
   - Accessed solely inside Django backend modules ([routing.py](file:///d:/Surya/SmartTourism/destinations/services/routing.py), [places.py](file:///d:/Surya/SmartTourism/destinations/services/places.py)).
   - Verified by automated security tests (`test_05_map_security_verification_filter_hubs_and_admin_audit`) that `GOOGLE_MAPS_SERVER_KEY` never appears in HTML or JSON responses.
   - Restrict in Google Cloud Console by **IP addresses** and strictly to:
     - **Routes API**
     - **Places API (New)**
     - **Geocoding API**

---

## 3. Billing, Usage Caps & Terms Restrictions

- **Google Maps Platform Billing:** Google requires an active **Cloud Billing Account** on the GCP project for any Google Maps API key to serve responses. Under Google's per-SKU monthly usage framework, each enabled SKU has an independent monthly free allowance (e.g., Dynamic Maps, Geocoding, Routes Essentials, and Places Essentials), after which per-call billing applies. Set Google Cloud **Budget Alerts** before enabling production traffic.
- **Response Caching & Debouncing:**
  - Frontend search debounces `300 ms` before hitting `/destinations/api/smart-search/`.
  - Backend stores routing responses (`MapApiCache`, default 6 hours) and nearby POI/geocoding responses (`MapApiCache`, default 12 hours) to avoid excess public OSRM/Overpass or paid Google requests.
- **No Unverified Auto-Promotion:** External POIs returned from Google Places or OpenStreetMap Overpass are flagged with `is_db_verified: False` and their external provider label (`"Google Places API (External)"` / `"OpenStreetMap (External Unverified)"`), and are **never** inserted automatically into the Kerala verified `Destination` table.
