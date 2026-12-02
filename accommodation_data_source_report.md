# Accommodation Data Source Verification Report — Phase 5

**Inspected Date:** `2026-12-02`  
**Registered Sources (`AccommodationDataSource`):** `6`

---

## 1. Official & Authoritative Portals Checked

| Source Name | Authority Type | Official URL | Live HTTP Probe | Live Room API? | Usage Policy |
| --- | --- | --- | :---: | :---: | --- |
| Kerala Tourism Development Corporation (KTDC) | `STATE_CORP` | `https://www.ktdc.com/` | **200 OK** | `False` | Property names, localities, published contact numbers, check-in notes (`12 noon` where published), and outbound booking portal links (`booking.ktdcbooking.com`). |
| Department of Tourism, Govt. of Kerala — Where to Stay | `GOVT_DEPT` | `https://www.keralatourism.org/where-to-stay` | **200 OK** | `False` | Classified hotel/resort/heritage property links and directory verification. |
| Kerala Tourism Accredited Homestays Directory | `HOMESTAY_CLASS` | `https://www.keralatourism.org/homestays` | **200 OK** | `False` | Registered Kerala homestays (e.g. `7's Castle Homestay`, `Aromal Homestay`, Fort Kochi & Varkala clusters). |
| Kerala Tourism & DTPC Forest Eco-Tourism | `FOREST_ECO` | `https://www.keralatourism.org/ecotourism` | **200 OK** | `False` | Verified forest/nature eco-stays (`Gavi`, `Thenmala`); note: `forest.kerala.gov.in` returned `503` and `keralaforestecotourism.com` refused connection during audit. |
| Authorized Kerala Backwater Houseboats | `HOUSEBOAT_AUTH` | `https://www.keralatourism.org/houseboat` | **200 OK** | `False` | Licensed houseboat boarding terminal metadata (Punnamada / Alappuzha). |
| Government Guest Houses & DTPC Accommodation | `GOVT_DEPT` | `https://www.keralatourism.org/` | **200 OK** | `False` | State PWD & Government Guest Houses (`Ernakulam`, `Kozhikode`). |
| OpenStreetMap Nominatim & OSRM Routing Engine | Routing / Geocoding | `https://router.project-osrm.org/` | **200 OK** | `N/A` | Exact GPS validation & live OSRM road distances (`km`) / durations (`min`). Overpass API timed out during initial probe so Nominatim/verified DB coords were used. |

---

## 2. External Booking & Non-Fabrication Boundaries

1. **No Live PMS / OTA Booking Feed Configured:** `AccommodationDataSource.api_available = False` and `provides_live_availability = False` for all 6 sources.
2. **Never Claims Confirmed Availability:** `AccommodationAvailability.is_live_api_verified` defaults to `False` and displays `"Live room availability is currently unavailable. Please confirm on the official portal or contact the property."`.
3. **No Card Collection & External Portal Transparency:** Visiting an external booking link (`booking.ktdcbooking.com`, `keralatourism.org`) never triggers a `"booking confirmed"` state, and zero payment-card fields are stored.
4. **Placeholder Imagery Honesty:** When no verified photograph is uploaded or linked via `main_image` / `main_image_url`, `display_image_url` serves a clearly labelled local category SVG (`/static/images/fallbacks/*.svg`) tagged `"Official Category Placeholder"` rather than AI-generated images.
