import json
import urllib.request
from django.conf import settings


def format_with_optional_llm(user_question, grounded_context_text):
    """
    Optional read-only natural language polish using an external LLM configured via .env.
    Never exposes PII or API keys to clients, and safely falls back to grounded DB text.
    """
    provider = getattr(settings, 'LLM_PROVIDER', 'none').lower()
    if provider == 'gemini' and getattr(settings, 'GEMINI_API_KEY', ''):
        try:
            key = settings.GEMINI_API_KEY
            url = f'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}'
            system_instruction = (
                'You are Kerala Smart Travel Assistant. Summarize ONLY the verified database facts provided below. '
                'Do NOT invent attractions, coordinates, hotel rates, timings, or phone numbers. '
                'If a requested fact is absent from the context, say: "I do not have verified information for this detail yet."'
            )
            payload = {
                'contents': [{
                    'parts': [{'text': f'{system_instruction}\n\nQuestion: {user_question}\n\nVerified Context:\n{grounded_context_text}'}]
                }],
                'generationConfig': {'temperature': 0.1, 'maxOutputTokens': 350},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            text = (
                data.get('candidates', [{}])[0]
                .get('content', {})
                .get('parts', [{}])[0]
                .get('text', '')
                .strip()
            )
            if text:
                return text, 'gemini'
        except Exception:
            pass

    return grounded_context_text, 'grounded_db'
