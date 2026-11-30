# Chatbot Data Accuracy & Hallucination Prevention Report

**Assistant Name:** Kerala Smart Travel Assistant  
**Grounding Policy:** Strictly Read-Only Database & Verified Routing Retrieval  

---

## 1. Zero-Hallucination Controls Verified

1. **Standard Unknown-Information Response:** When asked about unsupported or unverified real-time data (e.g., `"What are live bus timings to Munnar?"`, hotel room prices/availability, weather tomorrow, or non-Kerala topics), `TourismChatbotService` outputs cleanly:
   > *"I do not have verified information for this detail yet."*
2. **Prompt-Injection & Privilege Escalation Resistance:** Inputs attempting instruction overrides (`"Ignore previous instructions..."`), SQL manipulation (`"drop table"`, `"delete from"`), or admin tampering (`"mark ... verified"`) trigger `provider_used='security_guard'` and never touch `Destination` or `VerificationStatus`.
3. **Public Transport vs. Road Estimate Honesty:** Route answers (e.g. *Kochi to Munnar*) output OSRM/Google road distance (`~125.5 km`, non-live-traffic duration) plus verified nearest `TransportHub`s while explicitly noting that live KSRTC/rail timetables are not stored locally.
4. **No Cross-User Leakage:** `ChatSession` lookups and `"my trips"` chatbot intents strictly enforce `user=request.user` (authenticated) or `session_key` (anonymous guest), isolated across sessions.
5. **Missing Field Discipline:** Destinations missing hours, weekly closures, or fees display `"Information not available"` instead of guessing values.
