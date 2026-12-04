"""db.py - saves confirmed orders in a local SQLite database (Python's built-in sqlite3).

Item names and prices are copied into the order at the time it is placed, so old orders
stay correct even if the menu or its prices change later.
"""
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

# Override with the RESTAURANT_DB_PATH environment variable if you want it elsewhere.
DB_PATH = Path(os.getenv("RESTAURANT_DB_PATH", Path(__file__).parent / "restaurant.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT    NOT NULL,
    customer_name TEXT    NOT NULL,
    phone         TEXT    NOT NULL,
    method        TEXT    NOT NULL CHECK (method IN ('Delivery', 'Pickup')),
    address       TEXT    NOT NULL DEFAULT '',
    total         REAL    NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    item_id    TEXT    NOT NULL,
    item_name  TEXT    NOT NULL,
    unit_price REAL    NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity > 0)
);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    item_id     TEXT    NOT NULL,
    item_name   TEXT    NOT NULL,
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    text        TEXT    NOT NULL,
    sentiment   TEXT    NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    theme       TEXT    NOT NULL,
    analyzed_by TEXT    NOT NULL,
    created_at  TEXT    NOT NULL,
    embedding       BLOB,   -- the review's meaning as numbers (for semantic search); NULL = not yet made
    embedding_model TEXT,   -- which model made it (vectors from different models can't be compared)
    UNIQUE (order_id, item_id)  -- one review per item per order
);
CREATE INDEX IF NOT EXISTS idx_reviews_item ON reviews(item_id);
"""


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the tables if they do not exist yet. Safe to call on every run."""
    with closing(_connect()) as conn, conn:
        conn.executescript(SCHEMA)
        # Databases made before semantic search have no embedding columns: add them.
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(reviews)")}
        for column, kind in (("embedding", "BLOB"), ("embedding_model", "TEXT")):
            if column not in existing:
                conn.execute(f"ALTER TABLE reviews ADD COLUMN {column} {kind}")


def save_order(details, lines, total):
    """Save one confirmed order and return its order number.

    details - {"name", "phone", "method", "address"}
    lines   - the cart lines from menu.cart_lines(cart)
    The order and its items are saved together, or not at all.
    """
    with closing(_connect()) as conn, conn:  # `with conn` = one transaction
        cursor = conn.execute(
            "INSERT INTO orders (created_at, customer_name, phone, method, address, total) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),
             details["name"], details["phone"], details["method"], details["address"], total),
        )
        order_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO order_items (order_id, item_id, item_name, unit_price, quantity) "
            "VALUES (?, ?, ?, ?, ?)",
            [(order_id, l["id"], l["name"], l["unit_price"], l["quantity"]) for l in lines],
        )
    return order_id


def get_order(order_id):
    """Return an order (with an 'items' list) as a dict, or None if it does not exist."""
    with closing(_connect()) as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if order is None:
            return None
        items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return {**dict(order), "items": [dict(i) for i in items]}


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------
class DuplicateReview(Exception):
    """This item on this order already has a review."""


def _digits(phone):
    """Digits only, with Ghana's +233 prefix turned into a leading 0, so that
    '+233 24 400 0000' and '024 400 0000' count as the same number."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("233") and len(digits) > 9:
        digits = "0" + digits[3:]
    return digits


def find_order_items(order_id, phone):
    """Verify a customer: return the items of the order only if the phone number matches.

    Returns None for 'no such order' and 'wrong phone' alike, so the app never reveals
    whether an order number exists.
    """
    order = get_order(order_id)
    if order is None or not _digits(phone) or _digits(order["phone"]) != _digits(phone):
        return None
    return order["items"]


def save_review(order_id, item_id, item_name, rating, text, analysis, analyzed_by,
                embedding=None, embedding_model=None):
    """Save one review with its classification (a reviews.ReviewAnalysis). Returns the review id.
    embedding is optional bytes (see review_search); if missing it is filled in later."""
    try:
        with closing(_connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO reviews (order_id, item_id, item_name, rating, text, sentiment, "
                "theme, analyzed_by, created_at, embedding, embedding_model) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (order_id, item_id, item_name, rating, text, analysis.sentiment.value,
                 analysis.theme.value, analyzed_by,
                 datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 embedding, embedding_model if embedding else None),
            )
            return cursor.lastrowid
    except sqlite3.IntegrityError as error:
        if "UNIQUE" in str(error):
            raise DuplicateReview() from error
        raise


_REVIEW_COLUMNS = ("id, order_id, item_id, item_name, rating, text, sentiment, theme, "
                   "analyzed_by, created_at")  # everything except the bulky embedding


def set_review_embedding(review_id, embedding, embedding_model):
    """Store (or replace) a review's embedding."""
    with closing(_connect()) as conn, conn:
        conn.execute("UPDATE reviews SET embedding = ?, embedding_model = ? WHERE id = ?",
                     (embedding, embedding_model, review_id))


def reviews_for_search(item_id=None, sentiment=None):
    """Reviews with their embeddings, for semantic search. Newest first."""
    sql, params = f"SELECT {_REVIEW_COLUMNS}, embedding, embedding_model FROM reviews WHERE 1 = 1", []
    if item_id:
        sql += " AND item_id = ?"
        params.append(item_id)
    if sentiment:
        sql += " AND sentiment = ?"
        params.append(sentiment)
    with closing(_connect()) as conn:
        return [dict(row) for row in conn.execute(sql + " ORDER BY id DESC", params).fetchall()]


def list_reviews(item_id=None, sentiment=None, limit=50):
    """Newest reviews first, optionally filtered by item and/or sentiment."""
    sql, params = f"SELECT {_REVIEW_COLUMNS} FROM reviews WHERE 1 = 1", []
    if item_id:
        sql += " AND item_id = ?"
        params.append(item_id)
    if sentiment:
        sql += " AND sentiment = ?"
        params.append(sentiment)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with closing(_connect()) as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def review_stats(item_id=None):
    """Totals worked out in SQL: count, average rating, and counts by sentiment and theme."""
    where, params = ("WHERE item_id = ?", [item_id]) if item_id else ("", [])
    with closing(_connect()) as conn:
        total, average = conn.execute(
            f"SELECT COUNT(*), AVG(rating) FROM reviews {where}", params).fetchone()
        sentiments = {r["sentiment"]: r["n"] for r in conn.execute(
            f"SELECT sentiment, COUNT(*) AS n FROM reviews {where} GROUP BY sentiment", params)}
        themes = {r["theme"]: r["n"] for r in conn.execute(
            f"SELECT theme, COUNT(*) AS n FROM reviews {where} GROUP BY theme ORDER BY n DESC", params)}
    return {"total": total, "average": average, "sentiments": sentiments, "themes": themes}
