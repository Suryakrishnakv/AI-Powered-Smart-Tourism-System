# Phase 3 API & Route Documentation

**URL Prefix:** `/ai/` ([recommendations/urls.py](file:///d:/Surya/SmartTourism/recommendations/urls.py))

| Method & Endpoint | View Function | Auth / Guard | Description |
|---|---|---|---|
| `GET,POST /ai/preferences/` | `preferences_view` | `@login_required` | Create/update `TouristPreference` (12 categories, budget, duration, origin, distance, season, accessibility) |
| `GET /ai/recommendations/` | `recommendations_dashboard_view` | `@login_required` | Renders **Recommended for You** 7-section dashboard (`?refresh=1` refreshes cache; `?include_pending=1` staff-only) |
| `GET /ai/api/recommendations/` | `api_recommendations_json` | `@login_required` | Returns JSON recommendations with `?district=`, `?category=`, `?include_pending=1` (staff-gated) |
| `POST /ai/api/feedback/` | `api_feedback_toggle` | `@login_required`, CSRF, `@require_POST` | Records/toggles `TouristFeedback` (`INTERESTED`, `NOT_INTERESTED`, `ALREADY_VISITED`, `VISITED`, `NOT_RELEVANT`) |
| `GET,POST /ai/trip-suggestor/` | `ai_trip_suggestor_view` | `@login_required` | Generates day-wise budget/route trip suggestions and saves directly to `SavedTrip` (`save_trip=1`) |
| `GET /ai/chat/` | `chatbot_page_view` | Public (session-scoped) | Dedicated full-page **Kerala Smart Travel Assistant** UI |
| `POST /ai/api/chat/` | `api_chatbot_message` | CSRF, `@require_POST`, Rate Limit (`25/min`) | Processes grounded chat query + optional `(lat, lng)` GPS coords (`429` when rate limit hit) |
| `GET,POST /ai/admin/analytics/` | `admin_recommendation_analytics_view` | `@staff_member_required` | Staff monitoring of top picks, feedback aggregates, incomplete metadata, chat metrics, and configurable weights |
| `GET /destinations/map/?recommended=1` | `kerala_interactive_map_view` | Public / Personalized | Pre-filters map markers to AI Recommended destinations |
