# AI Recommendation Engine Architecture Report

**Service Class:** `RecommendationService` ([recommendations/services/recommender.py](file:///d:/Surya/SmartTourism/recommendations/services/recommender.py))  
**Models:** `TouristPreference`, `RecommendationConfig`, `RecommendationHistory`, `TouristFeedback` ([recommendations/models.py](file:///d:/Surya/SmartTourism/recommendations/models.py))

---

## 1. Hybrid Filtering Design

1. **Strict Grounding Gate (Pre-Filter):** Queries only `VERIFIED` and `LIVE` `Destination` rows (`603` records). `EXPIRED` destinations (`6` rows) are unconditionally excluded; `PENDING` (`18` rows) are excluded unless `include_pending=True` is requested by an authorized staff member (`request.user.is_staff`).
2. **12-to-8 Interest-to-Category & Activity Resolution:** Maps all 12 Phase 3 user preference categories onto Kerala DB categories (`Category.slug`) combined with keyword verification against `name`, `short_description`, `detailed_description`, and `available_activities`.
3. **Origin & Radius Resolution:** Resolves `(lat, lng)` sequentially from: live GPS override -> `TouristPreference.starting_hub` (`TransportHub`) -> `TouristPreference` GPS / city coordinates -> `TouristProfile` GPS / home district -> default Kochi gateway (`9.9312, 76.2673`).
4. **7 Curated Personalized Sections:**
   - **Recommended Near Your Location:** Sorted ascending by Haversine GPS distance.
   - **Based on Your Interests:** Ranked matches matching `preferred_categories`.
   - **Best for Your Budget:** Filtered against `DestinationEntryFee.adult_fee` (Confirmed/Estimated only; missing fees never fabricated).
   - **Nature & Adventure Recommendations:** Hill stations, waterfalls, wildlife/ecotourism, and backwaters/lakes.
   - **Family-Friendly Destinations:** Filters out verified difficult/steep/4x4 terrains.
   - **Hidden Gems of Kerala:** Strictly defined criteria: `verification_status='VERIFIED'`, `is_featured=False`, non-empty provenance metadata (`source_url`, `opening_hours`, `accessibility_info`), and `approved_reviews_cnt <= cfg.hidden_gem_max_reviews`.
   - **Explore Other Districts:** Top verified attractions outside the tourist's immediate primary district cluster.
5. **Caching & Performance:** Recommendations for unchanged saved preferences & feedback states are cached in Django's cache backend (`RECOMMENDATION_CACHE_TTL_MINUTES = 15`) using a deterministic SHA-256 cache key.
