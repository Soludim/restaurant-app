"""review_search.py - search reviews by MEANING, not just matching words.

How it works:
  1. Every review is turned into an "embedding": a list of numbers that captures its meaning
     (made by Gemini). Reviews that mean similar things get similar numbers.
  2. A search query is embedded the same way.
  3. We rank reviews by how close their numbers are to the query's (cosine similarity).
     So "late delivery problems" finds "the rider took over an hour" with no shared words.

If Gemini is unavailable, search falls back to plain keyword matching so it never just breaks.
"""
import os
import re

import numpy as np
from google.genai import types

import db
from gemini_client import EMBEDDING_MODEL, make_client

DIMENSIONS = 768          # size of each embedding (smaller = less storage, still accurate)
BACKFILL_LIMIT = 50       # most missing embeddings we will create during one search
# Matches scoring below MIN_SCORE are treated as "not really related". Measured on sample
# reviews with gemini-embedding-001: unrelated questions top out around 0.52-0.59 and genuine
# matches start around 0.65, so 0.62 sits between them. Tune it with REVIEW_SEARCH_MIN_SCORE
# if you change the embedding model or have a lot more reviews.
MIN_SCORE = float(os.getenv("REVIEW_SEARCH_MIN_SCORE", "0.62"))
# Also drop anything much weaker than the best match, so one strong hit isn't padded with noise.
RELATIVE_WINDOW = 0.06
MAX_QUERY_CHARS = 200

_STOPWORDS = {"the", "and", "for", "are", "was", "were", "this", "that", "with", "have", "has",
              "what", "who", "how", "does", "do", "did", "any", "about", "people", "say", "said",
              "is", "it", "its", "too", "not", "very", "from", "they", "them", "there", "their"}


def _normalize(values):
    vector = np.asarray(values, dtype=np.float32)
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


def to_bytes(vector):
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_bytes(blob):
    return np.frombuffer(blob, dtype=np.float32)


def embed_texts(texts, task_type):
    """Embed a list of texts. Returns a list of unit-length vectors, or None if Gemini is unavailable.

    task_type is "RETRIEVAL_DOCUMENT" for stored reviews and "RETRIEVAL_QUERY" for searches;
    the model is tuned to match a query against documents.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or not texts:
        return None
    try:
        # Keep the client in a variable: if only `.models` were kept, the client would be
        # garbage-collected and its connection closed before the request is sent.
        client = make_client(api_key)
        response = client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=list(texts),
            config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=DIMENSIONS),
        )
        vectors = [_normalize(e.values) for e in response.embeddings]
        # Safety check: one vector per text (some models merge a list into a single vector)
        return vectors if len(vectors) == len(texts) else None
    except Exception:
        return None


def embed_review(text):
    """Embedding bytes for one new review, or None if Gemini is unavailable (filled in later)."""
    vectors = embed_texts([text], "RETRIEVAL_DOCUMENT")
    return to_bytes(vectors[0]) if vectors else None


def _keyword_search(query, rows, k):
    """Fallback: rank by the share of the query's words found in each review."""
    words = {w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2 and w not in _STOPWORDS}
    if not words:
        return []
    scored = []
    for row in rows:
        text_words = set(re.findall(r"[a-z]+", row["text"].lower()))
        score = len(words & text_words) / len(words)
        if score > 0:
            scored.append({**row, "score": score})
    scored.sort(key=lambda r: r["score"], reverse=True)
    return scored[:k]


def _backfill(rows):
    """Create embeddings for reviews that have none (or were made by a different model)."""
    todo = [r for r in rows if r["embedding"] is None or r["embedding_model"] != EMBEDDING_MODEL]
    todo = todo[:BACKFILL_LIMIT]
    vectors = embed_texts([r["text"] for r in todo], "RETRIEVAL_DOCUMENT") if todo else None
    if vectors:
        for row, vector in zip(todo, vectors):
            blob = to_bytes(vector)
            db.set_review_embedding(row["id"], blob, EMBEDDING_MODEL)
            row["embedding"], row["embedding_model"] = blob, EMBEDDING_MODEL


def search_reviews(query, item_id=None, sentiment=None, k=5):
    """Find the reviews that best match the meaning of `query`.

    Returns (results, mode). Each result is a review dict plus a "score" (0-1, higher = closer).
    mode is "semantic", or "keyword" if the embedding service was unavailable.
    """
    query = " ".join((query or "").split())[:MAX_QUERY_CHARS]
    rows = db.reviews_for_search(item_id, sentiment)
    if not query or not rows:
        return [], "semantic"

    query_vectors = embed_texts([query], "RETRIEVAL_QUERY")
    if query_vectors is None:
        return _keyword_search(query, rows, k), "keyword"

    _backfill(rows)
    usable = [r for r in rows if r["embedding"] is not None and r["embedding_model"] == EMBEDDING_MODEL]
    if not usable:
        return _keyword_search(query, rows, k), "keyword"

    matrix = np.stack([from_bytes(r["embedding"]) for r in usable])
    scores = matrix @ query_vectors[0]  # unit vectors, so this dot product IS cosine similarity
    results = [{**row, "score": float(score)} for row, score in zip(usable, scores) if score >= MIN_SCORE]
    results.sort(key=lambda r: r["score"], reverse=True)
    if results:
        results = [r for r in results if r["score"] >= results[0]["score"] - RELATIVE_WINDOW]
    return results[:k], "semantic"
