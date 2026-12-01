# Phase 4 Smart Transport API Documentation

**App Namespace:** `transport`  
**Base URL Prefix:** `/transport/`  
**Format:** JSON (`application/json`)

---

## 1. Hub Search & Nearest Gateway APIs

### `GET /transport/api/hubs/search/` (`transport:api_hubs_search`)
- **Query Params:** `q` (name, code, locality, or district), `district` (district slug), `hub_type` (`AIRPORT`, `RAILWAY`, `KSRTC_BUS`, `PRIVATE_BUS`, `FERRY_JETTY`, `WATER_METRO`), `status` (`verified` default; `all` requires staff session).
- **Behavior:** Returns up to `80` verified hubs (`VERIFIED`/`LIVE`). Unverified/expired hubs are excluded for public users.

### `GET /transport/api/hubs/nearest/` (`transport:api_nearest_hubs`)
- **Query Params:** `destination_id=<id>` **OR** `lat=<float>&lng=<float>`, optional `road=1` to compute real OSRM road distances for top gateways.
- **Validation:** Returns `400` if neither valid `destination_id` nor numeric `lat`/`lng` is supplied; `404` if `destination_id` does not exist.
- **Response:** `{ "status": "success", "center": { "lat", "lng" }, "hubs_by_category": { "AIRPORT": [...], "RAILWAY": [...], ... } }`.

### `GET /transport/api/destination/<destination_id>/connectivity/` (`transport:api_destination_connectivity`)
- **Query Params:** optional `road=1`.
- **Response:** Complete `"How to Reach"` connectivity bundle including grouped hubs, verified `routes`, and verified `last_mile` advisories.

---

## 2. Mode-Specific & Search APIs

### `GET /transport/api/bus/routes/` (`transport:api_bus_routes`)
- **Query Params:** `origin`, `destination`.
- **Response:** Matching verified KSRTC/bus corridors plus `live_unavailable_message`.

### `GET /transport/api/rail/connectivity/` (`transport:api_rail_connectivity`)
- **Query Params:** optional `destination_id`, `q`, `road=1`.
- **Response:** Nearest railway stations (with straight-line km and optional OSRM road km) and verified Southern Railway corridors.

### `GET /transport/api/airports/connectivity/` (`transport:api_airport_connectivity`)
- **Query Params:** optional `destination_id`, or `lat` & `lng`, `road=1`.
- **Response:** Comparison across Kerala's 4 international airports (`COK`, `TRV`, `CCJ`, `CNN`).

---

## 3. Multi-Modal Journey, Fare & SavedTrip APIs

### `GET /transport/api/journey/plan/` (`transport:api_multimodal_plan`)
- **Query Params:** `origin` (required), `destination_id` (required integer), `travellers` (default `1`), `road` (default `1`).
- **Response (`400` if invalid):** Multi-modal feeder + transit corridor + last-mile access sequence with distance provenance.

### `GET /transport/api/fare/estimate/` (`transport:api_fare_estimate`)
- **Query Params:** `fare` (decimal >= 0; optional), `scope` (`PER_PERSON`, `PER_VEHICLE`, `UNSPECIFIED`), `travellers` (`>= 1`).
- **Response:** Computes `group_total` & `per_person` strictly matching `scope`. If `fare` is blank, returns `fare_available: false` and `LIVE_UNAVAILABLE_MSG`. If `scope == "UNSPECIFIED"`, avoids assuming multiplier and returns `group_total: null`.

### `GET | POST | DELETE /transport/api/trip/<trip_id>/segments/` (`transport:api_trip_segments`)
- **Auth / Ownership:** Requires logged-in owner of `SavedTrip` (`401` if unauthenticated, `404` if not found or owned by another user).
- **`GET`:** Returns `calculate_segment_transport_summary(trip)`.
- **`POST`:** Accepts JSON `{ mode, origin_label, destination_label, fare_amount?, fare_basis?, charge_scope?, starting_hub_id?, only_set_start_hub?, provider_name?, distance_km?, duration_min? }`, saves `TripTransportSegment`, recalculates `SavedTrip.estimated_transport_cost` & grand total via `calculate_trip_expenses(trip)`.
- **`DELETE`:** Query param `?segment_id=<id>` removes segment and recalculates trip expenses.
