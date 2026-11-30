# Phase 3 Environment & AI Provider Configuration

**File Updated:** [.env.example](file:///d:/Surya/SmartTourism/.env.example) & [config/settings.py](file:///d:/Surya/SmartTourism/config/settings.py)

---

## 1. Environment Variables

```env
# Optional Phase 3 AI Natural-Language Formatting (100% deterministic & functional without any key)
LLM_PROVIDER=none
GEMINI_API_KEY=
OPENAI_API_KEY=
CHATBOT_RATE_LIMIT_PER_MIN=25
RECOMMENDATION_CACHE_TTL_MINUTES=15
```

---

## 2. Operating Modes

1. **Standalone Deterministic Mode (Default: `LLM_PROVIDER=none`):**
   - Requires **zero external LLM API keys** or external charges.
   - All scoring (`RecommendationService`), trip planning (`TripSuggestionService`), and grounded retrieval responses (`TourismChatbotService`) execute locally against PostgreSQL `smart_tourism_db` and Phase 2 OSRM/Google routing.
2. **Optional LLM Formatting Mode (`LLM_PROVIDER=gemini` + `GEMINI_API_KEY=...`):**
   - Strictly backend-only (`recommendations/services/llm_adapter.py`) — never exposed to browser templates or JS.
   - Receives **only retrieved verified destination context** (never user emails, phone numbers, credentials, or passwords).
   - Configured with `6.0s` HTTP timeout, low temperature (`0.1`), and automatic fallback to deterministic grounded DB formatting on errors or rate limits.
