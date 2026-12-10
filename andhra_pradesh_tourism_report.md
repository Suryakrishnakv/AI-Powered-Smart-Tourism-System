# Andhra Pradesh Tourism Database — Implementation & Inventory Report

## 1. Executive Summary
- **Project:** AI-Powered All India Smart Tourism & Intelligent Travel Management System (`D:\Surya\SmartTourism`)
- **Database:** PostgreSQL 18 (`smart_tourism_db`) | Framework: Django 6.1.3 / Python 3.13.4
- **Backup Taken:** `backups/pre_ap_tourism_backup.json` (created via `manage.py dumpdata` prior to schema & data changes)
- **Existing Data Preserved:** Kerala's **14** districts and **627** curated destinations, existing national anchors, tourist accounts, and admin accounts remain untouched (**826** total `Destination` records in PostgreSQL).
- **Honest Completion Status:**
  - All **28** currently recognized official districts of Andhra Pradesh (including newly formed **Markapuram** and **Polavaram**, plus normalized **Sri Potti Sriramulu Nellore**) are verified and active in PostgreSQL with **0 duplicates**.
  - **157** genuine, source-backed documented Andhra Pradesh destinations (`156` newly imported via structured JSON/CSV + `1` preserved Tirumala anchor) are live in PostgreSQL across all **28** districts (`88 VERIFIED` with GPS coordinates; `69 PENDING` awaiting GPS survey).
  - **Target Gap Notice (Honest Reporting):** Every AP district currently has between `3` and `9` documented places (`0` districts at `50+`; all `28` districts marked `requires_additional_research=True`). Outbound Python network access from the workspace environment (`URLError [Errno 11001]`) prevented programmatic bulk harvesting from Overpass/OSM or Wikipedia APIs during this session, so only real, verified attractions checked via `search_web` were imported. No fabricated destinations, synthetic coordinates, fake fees, or invented opening hours were generated to pad counts.

---

## 2. Official Andhra Pradesh District List (28 Districts Verified)

| # | District Name | Code | Headquarters | Total | Verified | Pending | Missing GPS | 50+ Target Status |
|---:|---|---:|---|---:|---:|---:|---:|---|
| 1 | Alluri Sitharama Raju | `AS` | Paderu | 9 | 5 | 4 | 4 | Below 50 — Requires Additional Research |
| 2 | Anakapalli | `AK` | Anakapalli | 5 | 2 | 3 | 3 | Below 50 — Requires Additional Research |
| 3 | Ananthapuramu | `AN` | Ananthapuramu | 5 | 2 | 3 | 3 | Below 50 — Requires Additional Research |
| 4 | Annamayya | `AM` | Madanapalle | 6 | 2 | 4 | 4 | Below 50 — Requires Additional Research |
| 5 | Bapatla | `BP` | Bapatla | 4 | 2 | 2 | 2 | Below 50 — Requires Additional Research |
| 6 | Chittoor | `CH` | Chittoor | 5 | 3 | 2 | 2 | Below 50 — Requires Additional Research |
| 7 | Dr. B.R. Ambedkar Konaseema | `KN` | Amalapuram | 7 | 4 | 3 | 3 | Below 50 — Requires Additional Research |
| 8 | East Godavari | `EG` | Rajamahendravaram | 4 | 2 | 2 | 2 | Below 50 — Requires Additional Research |
| 9 | Eluru | `EL` | Eluru | 3 | 2 | 1 | 1 | Below 50 — Requires Additional Research |
| 10 | Guntur | `GU` | Guntur | 5 | 3 | 2 | 2 | Below 50 — Requires Additional Research |
| 11 | Kakinada | `KK` | Kakinada | 8 | 5 | 3 | 3 | Below 50 — Requires Additional Research |
| 12 | Krishna | `KR` | Machilipatnam | 5 | 2 | 3 | 3 | Below 50 — Requires Additional Research |
| 13 | Kurnool | `KU` | Kurnool | 5 | 3 | 2 | 2 | Below 50 — Requires Additional Research |
| 14 | Markapuram | `—` | Markapuram | 4 | 2 | 2 | 2 | Below 50 — Requires Additional Research |
| 15 | Nandyal | `NN` | Nandyal | 7 | 5 | 2 | 2 | Below 50 — Requires Additional Research |
| 16 | NTR | `NT` | Vijayawada | 7 | 3 | 4 | 4 | Below 50 — Requires Additional Research |
| 17 | Palnadu | `PL` | Narasaraopet | 6 | 4 | 2 | 2 | Below 50 — Requires Additional Research |
| 18 | Parvathipuram Manyam | `PM` | Parvathipuram | 4 | 1 | 3 | 3 | Below 50 — Requires Additional Research |
| 19 | Polavaram | `—` | Rampachodavaram | 5 | 4 | 1 | 1 | Below 50 — Requires Additional Research |
| 20 | Prakasam | `PR` | Ongole | 3 | 0 | 3 | 3 | Below 50 — Requires Additional Research |
| 21 | Sri Potti Sriramulu Nellore | `NE` | Nellore | 7 | 2 | 5 | 5 | Below 50 — Requires Additional Research |
| 22 | Sri Sathya Sai | `SS` | Puttaparthi | 4 | 3 | 1 | 1 | Below 50 — Requires Additional Research |
| 23 | Srikakulam | `SR` | Srikakulam | 7 | 6 | 1 | 1 | Below 50 — Requires Additional Research |
| 24 | Tirupati | `TR` | Tirupati | 9 | 5 | 4 | 4 | Below 50 — Requires Additional Research |
| 25 | Visakhapatnam | `VS` | Visakhapatnam | 9 | 8 | 1 | 1 | Below 50 — Requires Additional Research |
| 26 | Vizianagaram | `VZ` | Vizianagaram | 5 | 3 | 2 | 2 | Below 50 — Requires Additional Research |
| 27 | West Godavari | `WG` | Bhimavaram | 3 | 2 | 1 | 1 | Below 50 — Requires Additional Research |
| 28 | YSR Kadapa | `CU` | Kadapa | 6 | 3 | 3 | 3 | Below 50 — Requires Additional Research |
| **Total** | **28 Official Districts** | — | — | **157** | **88** | **69** | **69** | **0 at 50+ / 28 Below Target** |

---

## 3. Architecture & Changes Implemented

### Database Models & Migrations
- **`destinations/models.py`** (`destinations/migrations/0012_destination_alternative_name_and_more.py`):
  - Extended `District` with `requires_additional_research` (`BooleanField`) and `research_notes` (`CharField`).
  - Extended `Destination` with `alternative_name`, `nearest_railway_station`, `nearest_airport`, `how_to_reach`, `nearby_places_text`, and nullable GPS fields (`latitude`, `longitude` with `null=True, blank=True`) so un-surveyed attractions remain strictly `PENDING` without placeholder coordinates.

### Reusable Import Pipeline & Dataset
- **`destinations/services/andhra_pradesh.py`**:
  - `ensure_andhra_pradesh_categories()`: creates/ensures all 33 tourism categories cleanly without altering existing Kerala category records.
  - `validate_ap_coordinate()`: enforces AP geographic bounds (`12.50..19.30 N`, `76.50..85.00 E`).
  - `import_andhra_pradesh_destinations()`: idempotent JSON/CSV importer with normalized name + `0.08 km` proximity duplicate guard, safe normalization (`Nellore` → `Sri Potti Sriramulu Nellore` preserving PK & `slug='nellore-ap'`), and automatic `requires_additional_research` tracking.
  - `get_andhra_pradesh_coverage_report()` & `export_ap_inventory_csv()`.
- **`destinations/data/andhra_pradesh_destinations.json`** & **`destinations/data/andhra_pradesh_destinations.csv`**
- **`destinations/management/commands/import_andhra_pradesh_destinations.py`** (supports `--csv` option)

### Website, Map & Null-Coordinate Safety
- **`destinations/views.py`** & **`templates/destinations/state_detail.html`**: Added Tourism Category Explorer (`?cat=<slug>`), state-level keyword search (`?q=`), verified/pending counts, honest research progress badge, and up to 300 GPS-verified markers on `#stateDistrictsMap` for `/destinations/in/andhra-pradesh/`.
- **`templates/destinations/destination_detail.html`**: Displays `alternative_name`, nearest railway station, nearest airport, how to reach, nearby places, external Directions button, safe `state.tourism_helpline` fallback, and a clean GPS-pending UI notice when coordinates are null.
- **`templates/destinations/kerala_map.html`**: Added `?state=` deep-link filtering and `fitBounds` support plus null-coordinate filtering inside distance calculations and Leaflet `latLngBounds` calls.
- **Null-Coordinate Guards Across Modules**: Updated `destinations/admin_map_views.py`, `recommendations/services/recommender.py`, `destinations/trip_views.py`, `destinations/views.py` (`api_nearby_destinations`, `india_search_view`, `api_list_trips`, `api_offline_bundle`), and `safety/services/safety_engine.py` (`get_destination_safety_bundle`, `evaluate_trip_weather_and_safety`) so destinations lacking GPS coordinates never raise `TypeError` when viewed, searched, favorited, or saved into multi-day trips.

### Admin Dashboard & Exports
- **`analytics/urls.py`**, **`analytics/views.py`**, **`templates/analytics/_admin_nav.html`**, **`templates/analytics/andhra_pradesh_dashboard.html`**:
  - Added staff/superuser-protected `/analytics/andhra-pradesh/` displaying live DB counts for all 28 districts, `50+` target progress, verified/pending/missing-GPS/missing-image filters, JSON sync control, and `/analytics/andhra-pradesh/export/` downloadable CSV (logged in `AdminAuditLog`).
- **`destinations/admin.py`**: Exposed `requires_additional_research`, `alternative_name`, `nearest_railway_station`, `nearest_airport`, `how_to_reach`, and `nearby_places_text`.

---

## 4. Verification & Test Results

- `.\venv\Scripts\python.exe manage.py check` → `System check identified no issues (0 silenced).`
- `.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run` → `No changes detected`
- `.\venv\Scripts\python.exe manage.py import_andhra_pradesh_destinations` → `Created=156, ReusedExisting=0, SkippedBadCoords=0, UnknownDistricts=[], TotalAPDestinationsNow=157`
- `.\venv\Scripts\python.exe manage.py test --noinput` → **`Ran 196 tests in 300.493s` — `OK`** (includes `5` dedicated tests in `destinations/tests_andhra_pradesh.py` covering 28 districts, idempotent re-import, GPS bounds, null-GPS UI & safety endpoints, tourist wishlist & `SavedTrip` + offline bundle, and staff-only `/analytics/andhra-pradesh/` + CSV export).

---

## 5. Next Steps to Reach 50+ Destinations per District
1. Run additional curated CSV/JSON imports via `python manage.py import_andhra_pradesh_destinations --csv <file>` or Django Admin `/analytics/andhra-pradesh/` once verified district gazetteers / AP Tourism district handbooks / verified OpenStreetMap extracts are available outside the sandbox network block.
2. Survey and fill missing GPS coordinates (`69` `PENDING` rows) and licensed photographs (`157` rows currently falling back to category SVGs) before flipping `verification_status` to `VERIFIED`.
