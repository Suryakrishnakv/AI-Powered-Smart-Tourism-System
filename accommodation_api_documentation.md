# Phase 5 Accommodation UI Routes & JSON API Documentation

**App Namespace:** `accommodations`  
**URL Mount:** `/stays/` ([accommodations/urls.py](file:///d:/Surya/SmartTourism/accommodations/urls.py))

---

## 1. Web Views

| Route | Name | Auth | Purpose |
| --- | --- | :---: | --- |
| `/stays/` | `accommodations:search` | Public | **Find Your Stay in Kerala** (search, 14 categories, 14 districts, occupancy, facilities, budget, sort, compare bar, Add to Trip) |
| `/stays/list/` | `accommodations:list` | Public | 14-district grouped directory listing |
| `/stays/detail/<slug>/` | `accommodations:detail` | Public (`VERIFIED`) / Staff (`all`) | Property photos/placeholder, room types & pricing, official portal/contact, directions, Add to Trip, Favourite toggle |
| `/stays/nearby/` | `accommodations:nearby` | Public | Destination / browser GPS nearby stay finder + lazy OSRM road distances |
| `/stays/compare/` | `accommodations:compare` | Public | Side-by-side comparison matrix for up to 4 verified properties |
| `/stays/map/` | `accommodations:map` | Public | Interactive Leaflet map with 7 category layers, district & tariff filters |
| `/stays/favourites/` | `accommodations:favourites` | `@login_required` | **My Favourite Stays** private tourist shortlist |
| `/stays/admin-manager/` | `accommodations:admin_manager` | `@staff_member_required` | Admin verification console, room pricing, photo uploads, audit log |

---

## 2. JSON APIs

- **`GET /stays/api/search/` (`accommodations:api_search`):** Query params `q`, `district`, `category`, `destination_id`, `location`, `adults`, `children`, `rooms`, `min_budget`, `max_budget`, `facility`, `family_friendly`, `accessible`, `ac`, `sort`, `road=1`. Excludes non-verified stays unless authenticated staff passes `?status=all`.
- **`GET /stays/api/nearby/` (`accommodations:api_nearby`):** Requires `destination_id` or `lat` & `lng`; optional `road=1` computes OSRM road distances (`null` when unavailable). Returns `400` / `404` on invalid inputs.
- **`GET /stays/api/recommend/` (`accommodations:api_recommend`):** Runs `AccommodationRecommendationService.recommend()` using logged-in `TouristPreference` + query overrides (`destination_id`, `budget`, `nights`, `travellers`, `rooms`, `accessible`, `family_friendly`).
- **`GET /stays/api/compare/` (`accommodations:api_compare`):** Query param `ids=1,2,3,4` (max 4 verified stays).
- **`POST /stays/api/favourite/toggle/` (`accommodations:api_toggle_favourite`):** Auth-required (`401` JSON if unauthenticated); body `{"accommodation_id": <id>}`.
- **`GET | POST | DELETE /stays/api/trip/<trip_id>/stays/` (`accommodations:api_trip_stays`):** Strict owner-only SavedTrip endpoint (`401` if unauthenticated, `404` if not owner). Recalculates `calculate_trip_expenses(trip)` on `POST` / `DELETE`.
