# Phase 4 Environment & Service Configuration Guide

**Stack:** Python `3.13.4` &bull; Django `6.1.3` &bull; PostgreSQL `18` (`smart_tourism_db`)  
**Existing App Configuration:** Reuses `.env` variables documented in [.env.example](file:///d:/Surya/SmartTourism/.env.example) and [config/settings.py](file:///d:/Surya/SmartTourism/config/settings.py).

---

## 1. Active Runtime Configuration (No Private Keys Committed)

| Setting / Env Var | Purpose in Phase 4 | Current Default / Fallback |
| --- | --- | --- |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | PostgreSQL `smart_tourism_db` storage for `TransportHub`, `TransportRoute`, `TripTransportSegment`, `TransportVerificationHistory` | Local PostgreSQL 18 instance |
| `OSRM_BASE_URL` | Road distance (`km`), driving/walking travel duration (`min`), and map polylines | `https://router.project-osrm.org` (active, HTTP 200 verified) |
| `NOMINATIM_BASE_URL` | Location lookup (`resolve_location_point`) when query does not match DB destination/hub | `https://nominatim.openstreetmap.org` (active, HTTP 200 verified) |
| `GOOGLE_MAPS_BROWSER_KEY` | Optional interactive Google Maps JS API visualization | Unset (Leaflet + Esri/OSM active) |
| `GOOGLE_MAPS_SERVER_KEY` | Optional backend Google Routes API routing when enabled | Unset (OSRM active) |

---

## 2. Database & Seed Commands

```powershell
# Apply Phase 4 schema migrations (destinations 0007 + transport 0001)
.\venv\Scripts\python.exe manage.py migrate

# Idempotently seed/refresh Kerala transport authorities, 74 hubs, 10 routes & 6 last-mile advisories
.\venv\Scripts\python.exe manage.py seed_kerala_transport

# Verify clean state and run tests
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py test --noinput
```

No hardcoded API secrets are stored in source control. All live schedule/fare integrations stay gracefully gated behind transparent fallback notices (`LIVE_UNAVAILABLE_MSG`) until official partner keys are configured.
