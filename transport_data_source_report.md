# Transport Data Source Verification & Reachability Report — Phase 4

**Inspected Date:** `2026-12-01`  
**Tracked Authorities (`TransportDataSource`):** `6`

---

## 1. Inspected Official Transport Sources

| Source Name | Authority Type | Portal URL | Live API Available | Live Schedules | Verification Notes |
| --- | --- | --- | :---: | :---: | --- |
| Kerala State Road Transport Corporation (KSRTC) | `STATE_BUS` | `https://www.keralartc.com/` | `False` | `False` | Portal HTTP 200 verified; no public unauthenticated schedule API exposed. Linked for official ticket booking (`online.keralartc.com`). |
| Indian Railways & IRCTC Official Enquiry | `RAILWAY` | `https://www.indianrail.gov.in/` | `False` | `False` | Official station codes (`TVC`, `QLN`, `ERS`, `TCR`, `CLT`, `CAN`, `KGQ`, etc.) verified; IRCTC enquiry linked; no API key configured for live running status. |
| Kerala International Airport Authorities (CIAL / AAI / KIAL) | `AIRPORT` | `https://www.cial.aero/` | `False` | `False` | Official portals reachable (CIAL HTTP 200). Verified metadata for COK, TRV, CCJ, and CNN. |
| Kochi Water Metro Limited (KWML) | `WATERWAY` | `https://watermetro.co.in/` | `False` | `False` | Public portal HTTP 200 verified; verified terminal coordinates across Greater Kochi. |
| Kerala State Water Transport Department (SWTD) | `WATERWAY` | `https://swtd.kerala.gov.in/` | `False` | `False` | Timed out during live reachability test; static verified jetty records maintained from OSM/authority surveys. |
| OpenStreetMap & OSRM Road Routing Engine | `ROUTING_ENGINE` | `https://router.project-osrm.org/` | `True` | `False` | OSRM (`HTTP 200`) and Nominatim (`HTTP 200`) operational for real road-network distances, polylines, and geocoding. Never provides fares or timetables. |

---

## 2. Live Fallback Policy

Because no open, unauthenticated public live timetable API is available from KSRTC, Southern Railway/IRCTC, AAI/CIAL, KWML, or SWTD:

1. No synthetic departure times, train numbers, or invented ticket fares are generated.
2. When official live timetable or fare fields are absent, the UI and JSON APIs explicitly return:
   > `"Live schedule or fare information is currently unavailable. Please verify with the transport provider."`
3. Road-network distance (`road_distance_km`) and driving travel duration (`road_duration_min`) are strictly computed via **OSRM** (`router.project-osrm.org`) or optional keyed Google Routes API; when routing falls back to Haversine geometry, `road_distance_km` stays `null`/`None` and is **never** multiplied by an arbitrary road-sinuosity factor.
