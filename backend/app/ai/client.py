"""
One lazily created Gemini client for the whole process.

The old code built a client at import time, so a missing key crashed the
whole API on startup. Now the API starts without a key; AI features
answer "not configured" and everything else works.
"""

import threading

from app.config import get_settings
from app.errors import ApiError

_client = None
_lock = threading.Lock()


def ai_configured() -> bool:
    return get_settings().ai_enabled


def get_client():
    global _client
    if not ai_configured():
        raise ApiError(503, "assistant_not_configured",
                       "AI features are not set up on this server (GEMINI_API_KEY is empty).")
    if _client is None:
        with _lock:
            if _client is None:  # double-checked: only one thread creates it
                from google import genai  # imported lazily: optional dependency at runtime
                _client = genai.Client(api_key=get_settings().gemini_api_key)
    return _client


def model_name() -> str:
    return get_settings().gemini_model
