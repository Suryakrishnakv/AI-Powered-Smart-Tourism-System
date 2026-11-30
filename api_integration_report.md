# API Integration Report — Smart Trip Planner & Advanced Interactive Map

**Project:** Kerala Smart Tourism System (`D:\Surya\SmartTourism`)  
**Updated:** `2026-11-30`

---

## 1. Internal Django JSON & Application Endpoints

All endpoints are wired in [destinations/urls.py](file:///d:/Surya/SmartTourism/destinations/urls.py) above the `<slug:district_slug>/` pattern, enforce CSRF protection on mutating requests, validate coordinates and IDs, and preserve strict tourist ownership:

| Method & URL | View Function | Access Control | Purpose |
|---|---|---|---|
| `GET /destinations/map/` | `kerala_interactive_map_view` | Public | Renders full-screen interactive map defaulting to `VERIFIED` destinations + provider config |
| `GET /destinations/api/destinations/` | `api_destinations_list` | Public | Returns serialized destinations (`status=verified` default; optional `pending`/`expired`/`all`) |
| `GET /destinations/api/nearby/` | `api_nearby_destinations` | Public | Radius query around `(lat, lng)` (`VERIFIED` default; sorted by straight-line Haversine distance) |
| `GET /destinations/api/autocomplete/` | `api_autocomplete` | Public | Fast keyword autocomplete (`VERIFIED` default) |
| `GET /destinations/api/smart-search/` | `api_smart_search` | Public | Debounced search across verified DB attractions, `TransportHub`s, and cached geocoding |
| `GET /destinations/api/route/` | `api_route_proxy` | Public | Unified routing proxy (`Google Routes v2` / `OSRM` / `1.35x Haversine fallback` + `MapApiCache`) |
| `GET /destinations/api/transport-hubs/` | `api_nearest_transport_hubs` | Public | Returns nearest verified Kerala airports, rail junctions, KSRTC stands, ferry jetties |
| `GET /destinations/api/nearby-places/` | `api_nearby_places_discovery` | Public | Discovers nearby verified attractions or cached external hospitals/hotels/ATMs/fuel/parking |
| `POST /destinations/api/favorite/toggle/` | `api_toggle_favorite` | `@login_required` (`401` JSON) | Toggles `FavoriteDestination` bookmark |
| `GET /destinations/trips/` | `my_trips_dashboard_view` | `@login_required` | Displays Upcoming, Draft, Completed trips & Favourites |
| `GET,POST /destinations/trips/new/` | `trip_planner_form_view` | `@login_required` | Multi-day trip creation + 10-interest selector + auto-itinerary generation |
| `GET /destinations/trips/<id>/` | `trip_detail_view` | Owner-only (`404` if other user) | Day-wise schedule, manual editor, dedicated trip map, permit/fee/expense summary |
| `POST /destinations/trips/<id>/mutate/` | `trip_mutate_view` | Owner-only (`@require_POST`) | Move day, reorder up/down, add/remove stop, update logistics, optimize routes |
| `GET /destinations/trips/<id>/pdf/` | `trip_pdf_view` | Owner-only | Streams ReportLab printable PDF (`application/pdf`) |
| `GET /destinations/trips/<id>/print/` | `trip_print_view` | Owner-only | Clean print-friendly HTML itinerary |
| `POST /destinations/trips/<id>/share/` | `trip_share_manage_view` | Owner-only | Generates or revokes cryptographic `TripShare` token (`secrets.token_urlsafe(32)`) |
| `GET /destinations/trips/share/<token>/` | `shared_trip_public_view` | Token-validated (`404` if expired/revoked) | Public read-only view (hides tourist email, phone, and credentials) |
| `GET /destinations/api/trip/<id>/` | `api_trip_detail_json` | Owner-only | JSON payload for overlaying saved Day 1..N routes onto the main interactive map |
| `GET /destinations/admin/map-manager/` | `admin_map_management_view` | `@staff_member_required` | Staff GPS inspection & correction workspace |
| `POST /destinations/admin/map-manager/update-coords/` | `admin_update_coordinates_api` | `@staff_member_required` | Saves GPS edit & logs immutable `CoordinateAuditLog` without auto-promoting verification |

---

## 2. External Service Integrations & Resilience

1. **Routing Services ([destinations/services/routing.py](file:///d:/Surya/SmartTourism/destinations/services/routing.py)):**
   - **Primary (when `GOOGLE_MAPS_SERVER_KEY` set):** `POST https://routes.googleapis.com/directions/v2:computeRoutes` (`6s` timeout, FieldMask restricted to distance, duration, polyline, legs, steps, waypoint optimization).
   - **Secondary / Keyless:** `GET https://router.project-osrm.org/route/v1/{profile}/{coords}?overview=full&geometries=geojson&steps=true` (`5s` timeout) paired with `local_nearest_two_opt()` waypoint optimization.
   - **Failure / Outage Fallback:** `_haversine_fallback_route()` computes `1.35x` Kerala road-factor distance & speed-profile duration and marks `is_fallback=True` transparently.
   - **Caching:** Persistent PostgreSQL cache via `MapApiCache` (TTL `360` mins for live routes, `10` mins for fallbacks).
2. **Nearby POIs & Geocoding ([destinations/services/places.py](file:///d:/Surya/SmartTourism/destinations/services/places.py)):**
   - Verified Kerala DB `Destination` & `TransportHub` records queried first.
   - External POIs queried via Google Places API (New) `searchNearby` or OSM Overpass (`MapApiCache` TTL `720` mins) with explicit external provenance tags and **zero** automatic DB writes.
