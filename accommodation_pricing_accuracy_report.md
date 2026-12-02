# Accommodation Pricing Accuracy & Non-Double-Counting Report — Phase 5

**Pricing & Budget Modules:** [accommodations/models.py](file:///d:/Surya/SmartTourism/accommodations/models.py), [accommodations/services/pricing.py](file:///d:/Surya/SmartTourism/accommodations/services/pricing.py), [destinations/services/itinerary.py](file:///d:/Surya/SmartTourism/destinations/services/itinerary.py)

---

## 1. Zero Fabricated Pricing Policy

- Dynamic KTDC tariffs hosted on `https://booking.ktdcbooking.com/` and accredited homestay/houseboat seasonal rates are **not invented** locally.
- Unpriced room types explicitly store `published_price = None` with `price_nature = 'UNAVAILABLE'`, rendering `"Not available"` cleanly in room tables, search cards, comparisons, and recommendations.
- Explicit budget filters (`min_budget` / `max_budget`) evaluate strictly against verified `published_price` records and exclude unpriced stays rather than assuming `₹0`.
- `AccommodationRecommendationService` only appends `"Lowest published tariff among comparable verified options"` when `>= 2` comparable properties actually have published prices.

---

## 2. Explicit Pricing Basis & Tax Transparency

| Enum (`PriceBasis` / `PriceNature`) | Behavior |
| --- | --- |
| `PER_ROOM_NIGHT` | Multiplies `published_price × nights × rooms`. |
| `PER_PERSON_NIGHT` | Multiplies `published_price × nights × travellers`. |
| `PER_HOUSEBOAT_TRIP` | Multiplies `published_price × nights × rooms/boats`. |
| `UNSPECIFIED` | `compute_cost()` returns `None` rather than guessing per-room vs per-person. |
| `PUBLISHED_TARIFF` / `INDICATIVE_RANGE` / `SEASONAL_TARIFF` / `UNAVAILABLE` | Displayed alongside tax notes (`tax_percentage` / `tax_notes`) and `meal_inclusion`. |

---

## 3. SavedTrip Non-Double-Counting Protection (`TripAccommodation`)

When tourists attach accommodations to a `SavedTrip` inside [trip_detail.html](file:///d:/Surya/SmartTourism/templates/destinations/trip_detail.html) or via `/stays/api/trip/<trip_id>/stays/`:
- **`TOTAL_BOOKING`:** Treated as the all-in booking bill (`entered_cost`), **never** multiplied again by `nights_count` or `rooms_count`.
- **`PER_NIGHT_PER_ROOM`:** Multiplies `entered_cost × nights_count × rooms_count`.
- **`PER_NIGHT_GROUP`:** Multiplies `entered_cost × nights_count`.
- **`PER_PERSON_NIGHT`:** Multiplies `entered_cost × nights_count × number_of_travellers`.
- **`calculate_trip_expenses(trip)`** syncs `SavedTrip.estimated_accommodation_cost` automatically whenever `TripAccommodation` rows exist and exports `stay_summary` to ReportLab PDFs ([pdf_export.py](file:///d:/Surya/SmartTourism/destinations/services/pdf_export.py)) and [trip_print.html](file:///d:/Surya/SmartTourism/templates/destinations/trip_print.html).
