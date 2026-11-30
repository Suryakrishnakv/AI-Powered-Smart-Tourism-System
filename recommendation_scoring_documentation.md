# Recommendation Scoring & Ranking Documentation

**Formula Owner:** `RecommendationConfig` (`Default Kerala Hybrid Scorer`, editable cleanly in `/ai/admin/analytics/` and Django Admin)

---

## 1. Configurable Scoring Components (Total Baseline = `100.0` Points)

Each destination score is calculated deterministically as the sum of weighted component sub-scores (`0.0` floor) and persisted alongside `RecommendationHistory.score_breakdown_json`:

| Component | Model Weight Field | Default Weight | Scoring Calculation Rule |
|---|---|---:|---|
| **Interest Match** | `weight_interest` | `30.0` | `(matched_interests / total_selected_interests) * weight`; defaults to `0.4 * weight` when no interests selected |
| **DB Category Alignment** | `weight_category` | `15.0` | `min(1.0, category_slug_hits / total_selected_interests) * weight` |
| **GPS Proximity** | `weight_distance` | `20.0` | `1.0` if `<= 25 km`; linear decay down to `0.15` across `max_distance_km` horizon; `0.05` beyond horizon |
| **Budget Compatibility** | `weight_budget` | `10.0` | `1.0` for confirmed/estimated free entry; `0.9` if `<= 25%` of daily budget; `0.25` if above; `0.55` neutral if fee unavailable |
| **Season & Month Fit** | `weight_season` | `10.0` | `1.0` when `preferred_month` or `preferred_season` intersects parsed `best_time_to_visit`; `0.15` when off-season |
| **Accessibility Fit** | `weight_accessibility` | `8.0` | `1.0` for verified gentle/step-free/paved keywords when requested; penalized to `0.05` if `steep`/`4x4`/`trek` detected under accessibility needs |
| **Verified Public Rating** | `weight_rating` | `4.0` | `(approved_rating_avg / 5.0) * weight` strictly when `approved_reviews_cnt > 0`; otherwise **`0.0`** (never fabricated) |
| **Personal Feedback Signal** | `weight_feedback` | `3.0` | `+weight` if `INTERESTED` or in `FavoriteDestination`; `-2x` if `VISITED`/`ALREADY_VISITED`; `-3x` if `NOT_INTERESTED`/`NOT_RELEVANT` |

---

## 2. Privacy & Separation of Signals

- `TouristFeedback` adjusts **only** that individual user's ranking (`feedback_map` queried strictly with `user=request.user`).
- Personal feedback **never** modifies `DestinationReview.rating`, `Destination.verification_status`, or another tourist's ranking.
