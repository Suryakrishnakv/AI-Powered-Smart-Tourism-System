# Travel Safety Data Report (`TravelAlert` & `DestinationSafetyNotice`)

## 1. Travel Warnings & Official Advisories (`TravelAlert`)
- **Current Verified Records:** `2` baseline Kerala advisories seeded (`IMD_TVM` / `KSDMA` references) with `is_live_source_feed=False` to transparently distinguish verified portal checks from automated real-time alert streams.
- **Validity Filtering (`get_active_alerts`):** Automatically excludes `PENDING`, `EXPIRED`, `REJECTED`, `is_active=False`, and any alert whose `valid_until` timestamp is earlier than `timezone.now()`.
- **Severity Tiers:** `ADVISORY` (Yellow), `WATCH` (Orange), `WARNING` (Red), `EXTREME`.

## 2. Terrain & Destination Safety Instructions (`DestinationSafetyNotice`)
- **Current Verified Records:** `7` verified terrain guidelines covering:
  - `BEACH` — Beach & Coastal Rip Currents
  - `HILL_STATION` — Hill Station ghat fog & hairpin bends
  - `WATERFALL` — Monsoon flash surge & slippery boulders
  - `FOREST_WILDLIFE` — Authorized guide rules, wildlife buffer & zero plastic zones
  - `BACKWATER` — Lifejacket & authorized licensed boat compliance
  - `TREKKING` — Forest pass & daylight cutoff schedules
  - `REMOTE` — Offline emergency preparedness in low-signal belts
- Linked automatically in `get_destination_safety_bundle(destination)` onto both `destination_detail.html` (`Live Weather & Travel Safety Brief`) and the dedicated `/safety/destination/<id>/` page alongside existing `DestinationOperatingSchedule` closures and `DestinationPermit` requirements.

## 3. Tourist Itinerary & Recommendation Safeguards
- **No Unfounded Closures:** A weather forecast alone never automatically flips `DestinationOperatingSchedule.is_temporarily_closed=True`.
- **No Auto-Cancellation:** `evaluate_trip_weather_and_safety` flags closures, warnings, and storm forecasts per stop on `trip_detail.html` and suggests indoor/open district alternatives, leaving every **Accept Alternative** or **Reject** choice strictly to the tourist via an explicit POST action (`accept_alternative`).
