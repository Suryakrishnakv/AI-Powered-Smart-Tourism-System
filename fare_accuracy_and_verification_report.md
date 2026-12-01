# Fare Accuracy, Distance Honesty & Verification Report — Phase 4

**Verification Architecture:** `core.VerifiableDataModel` + `transport.models` (`DataBasisChoices`, `FareScopeChoices`, `TransportVerificationHistory`)

---

## 1. Straight-Line vs. Road Distance Separation

- **Straight-line (`straight_line_km`):** Computed via `calculate_haversine_km(lat1, lng1, lat2, lng2)` and explicitly labeled `"Straight-line"`.
- **Road Distance (`road_distance_km`, `road_duration_min`):** Resolved strictly by `get_true_road_metrics()` via OSRM (`router.project-osrm.org`) or optional Google Routes API (`compute_route(..., optimize=False)`).
- **No Multiplier Fabrication:** When routing returns `is_fallback=True` or fails, `get_true_road_metrics()` returns `(None, None, 'unavailable')` rather than multiplying straight-line distance by an arbitrary constant.

---

## 2. Transparent Fare & Schedule Attribution

| Enum (`DataBasisChoices` / `FareScopeChoices`) | Meaning & Handling |
| --- | --- |
| `OFFICIAL_SCHEDULE` / `LIVE` | Verified official authority tariff or keyed real-time feed |
| `HISTORICAL_FARE` | Verified historical reference tariff (labeled `"Historical Verified Fare"`) |
| `ESTIMATED_FARE` / `USER_ENTERED` | User-submitted or clearly disclosed approximate range |
| `UNAVAILABLE` | No verified fare/departure present; never filled with guessed ₹ amounts |
| `PER_PERSON` | Multiplied by `SavedTrip.number_of_travellers` when computing group total |
| `PER_VEHICLE` | Applied once per vehicle/group; divided by `travellers` only for per-person share |
| `UNSPECIFIED` | Scope unconfirmed; system outputs `group_total = None` and warns user instead of guessing |

---

## 3. Last-Mile Access Truthfulness

- Verified restricted access (`requires_special_vehicle=True`) is stored in `DestinationTransportConnection` only when backed by official/local advisories (e.g., **900 Kandi** authorized 4x4 ascent, **Silent Valley National Park** forest entry rules).
- Destinations with paved vehicular access (e.g., **Palakkayam Thattu**, **Athirappilly Waterfalls**, **Ponmudi Hill Station**, **Munroe Island**) explicitly set `requires_special_vehicle=False` so non-mandatory 4x4 restrictions are never fabricated.

---

## 4. Coordinate Bounds & Verification Audit Log

- `TransportHub.clean()` validates coordinates strictly against Kerala geographic bounds (`8.0 <= latitude <= 13.0`, `74.5 <= longitude <= 77.8`) and prevents duplicate codes per hub type.
- Staff updates through `/transport/admin-manager/` record immutable entries in `TransportVerificationHistory` tracking `entity_type`, `entity_id`, `changed_by`, `old_status -> new_status`, `change_summary`, and `source_reference`.
