# Chatbot Architecture Report — Kerala Smart Travel Assistant

**Core Engine:** `TourismChatbotService` ([recommendations/services/chatbot.py](file:///d:/Surya/SmartTourism/recommendations/services/chatbot.py))  
**Optional LLM Adapter:** `format_with_optional_llm()` ([recommendations/services/llm_adapter.py](file:///d:/Surya/SmartTourism/recommendations/services/llm_adapter.py))  
**Persistence:** `ChatSession` & `ChatMessage` ([recommendations/models.py](file:///d:/Surya/SmartTourism/recommendations/models.py))

---

## 1. Controlled Retrieval Workflow

```text
Tourist Message (/ai/api/chat/)
   │
   ├─► [1] Rate Limiter (25 req/min per user ID or client IP -> HTTP 429)
   ├─► [2] Prompt-Injection & Mutation Filter (blocks instruction overrides / SQL / verification tampering)
   ├─► [3] Unsupported Live-Data Check (bus/train timings, hotel availability/tariffs, weather -> exact refusal)
   ├─► [4] Deterministic Intent + Entity Extraction:
   │       ├─ User's private SavedTrip lookup (authenticated only)
   │       ├─ Origin → Destination Route + nearest TransportHubs (OSRM / Google Routes)
   │       ├─ Budget & N-Day Trip Suggestion (TripSuggestionService)
   │       ├─ Nearby GPS Lookup (browser GPS coords or polite manual fallback prompt)
   │       ├─ Verified Destination Lookup (hours, closing days, entry fee, permits)
   │       ├─ 14-District & 12-Category Exploration
   │       └─ Grounded Keyword Search across VERIFIED DB rows
   ├─► [5] Optional External LLM Formatter (ONLY when LLM_PROVIDER + key configured; read-only verified context, zero PII)
   └─► [6] Persisted Response (links to /destinations/<district>/<slug>/ & /destinations/map/?place=...)
```

---

## 2. Accessibility Across the Portal

- Full-screen workspace at `/ai/chat/` ([chatbot.html](file:///d:/Surya/SmartTourism/recommendations/templates/recommendations/chatbot.html)) with quick starter prompts and live browser GPS nearby support.
- Embedded floating widget (`#keralaChatWidgetRoot`) in [templates/base.html](file:///d:/Surya/SmartTourism/templates/base.html), accessible across the homepage/public portal, Tourist Dashboard, Destination Detail pages, District lists, Interactive Map, and Trip Planner pages.
