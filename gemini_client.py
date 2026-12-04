"""gemini_client.py - shared Gemini settings and client, used by the waiter, the review
classifier and the review search."""
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()  # reads GEMINI_API_KEY and friends from the .env file

MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
REQUEST_TIMEOUT_SECONDS = 20
# Main model first; the fallback is only used if the main one errors or times out.
MODELS_TO_TRY = [MODEL] if FALLBACK_MODEL == MODEL else [MODEL, FALLBACK_MODEL]


def make_client(api_key):
    """Gemini client that fails fast instead of hanging: short timeout, no SDK-level retries.
    If the main model is overloaded (503) or slow, callers try the fallback model."""
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_SECONDS * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
