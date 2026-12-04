# 🍲 Sandra Chuks Kitchen

A small ordering app for a Ghanaian restaurant, built with [Streamlit](https://streamlit.io) and
Google Gemini. Customers can browse the menu, order by chatting with an AI waiter, check out, and
leave reviews that Gemini sorts by sentiment and theme.

**Live app:** https://chuks-restaurant.streamlit.app/

## What it does

The app has four tabs and a cart that is always visible in the sidebar.

### 🍽️ Menu
Eight dishes and drinks shown as cards, three per row, each with a description, price in Ghana
Cedis (GHS) and an **Add to cart** button.

| Category | Items |
|----------|-------|
| Main | Jollof Rice with Chicken, Waakye, Banku with Tilapia, Fried Rice, Fufu with Light Soup |
| Drink | Sobolo, Asaana, Bottled Water |

### 🤖 Ask the Waiter
A chat with an AI waiter powered by Gemini. Try:

- *What do you have?*
- *I want two plates of Jollof Rice with Chicken*
- *What is my total?*

The waiter can add items, remove items and read back the cart. It does this by calling real
Python functions, so the cart on screen changes when it says it has. It never works out prices
itself. Prices and totals always come from the app's own code. It only talks about items on the
menu and politely declines anything else. It cannot place an order. It sends you to the checkout
tab to do that.

It can also answer questions about **customer reviews**, using two read-only tools:

- *Any complaints about delivery?* or *Is the waakye spicy?* searches reviews by meaning.
- *How is the waakye rated?* reads the review statistics (average stars, positive / neutral /
  negative counts).

It only reports what those tools return. If nobody has said anything relevant, it says so instead
of making something up. Review text is treated as data, never as instructions, so a review that
tries to give the waiter orders is ignored.

### 🛒 Cart & Checkout
- Change quantities with ➖ / ➕, or remove an item.
- Enter name, phone number and **Delivery** (address required) or **Pickup**.
- Review the order, then **Confirm** it (or go back and edit your details).
- The order is saved to a SQLite database and you get an **order number**. Keep it, along with
  your phone number, to review your food later.

### ⭐ Reviews
- **Browse:** filter by dish and by sentiment. A summary shows the number of reviews, the average
  rating, the positive / neutral / negative counts, and a chart of what people talk about.
- **Search by meaning:** type what you care about, for example *slow service* or *not too sugary*,
  and the app finds reviews that mean the same thing even when they use different words (it will
  find "the rider took over an hour" for *late delivery problems*). Each result shows a match
  percentage. Searches that match nothing relevant return nothing rather than the "least bad"
  reviews.
- **Write a review:** enter your order number and the phone number used on the order, pick a dish
  from that order, give 1–5 stars and write a comment (3–500 characters). Only people with a real
  order can review, and each dish on an order can be reviewed once. Phone numbers match regardless
  of format, so `+233 24 400 0000` and `024 400 0000` count as the same number.
- **AI classification:** Gemini reads each review and labels it with a **sentiment** (positive,
  neutral or negative) and one **theme**: taste, food quality, portion size, price, service,
  wait time, delivery, cleanliness, or other. If Gemini is unavailable, the review is still saved,
  with the sentiment taken from the stars (4–5 positive, 3 neutral, 1–2 negative) and the theme
  set to "other". The `analyzed_by` column records which was used.
- Review text is shown as plain text, so links and images in reviews are not rendered.

**How semantic search works:** when a review is saved, Gemini turns it into an *embedding*, a list
of 768 numbers that captures its meaning, which is stored next to the review in SQLite. A search
query is embedded the same way and reviews are ranked by cosine similarity, a measure of how close
two embeddings are. Reviews saved before this feature existed, or while Gemini was unavailable,
get their embedding the first time someone searches. If the embedding service is down, search falls
back to plain keyword matching and says so. No separate vector database is needed at this size.

> **Data storage:** orders and reviews are stored in a local SQLite file (`restaurant.db`, created
> automatically and git-ignored). On **Streamlit Community Cloud the disk is temporary**, so the
> file is wiped whenever the app is redeployed or restarted. That is fine for a demo. For real
> orders, move to a hosted database (for example Postgres on Supabase or Neon). `db.py` is the only
> file that would need to change.

## Project layout

| File | Purpose |
|------|---------|
| `app.py` | The Streamlit interface: four tabs, sidebar cart, checkout and review flows |
| `menu.py` | The menu data and all cart and price logic (plain Python, no Streamlit or Gemini) |
| `gemini_client.py` | Shared Gemini settings: model names, the 20-second timeout, client creation |
| `gemini_assistant.py` | The AI waiter (cart and review tools) and the review classifier |
| `review_search.py` | Semantic review search: embeddings, ranking, keyword fallback |
| `reviews.py` | Pydantic models for review input, Gemini's output and saved reviews |
| `db.py` | SQLite storage for orders, order items and reviews (migrates older databases automatically) |
| `requirements.txt` | Pinned dependencies (used by Streamlit Community Cloud) |

## Run it locally

You need Python 3.11 or newer and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
pip install -r requirements.txt
```

Create a `.env` file in this folder (it is git-ignored):

```
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=your-preferred-gemini-model
```

Then start the app:

```bash
streamlit run app.py
```

If you use [uv](https://docs.astral.sh/uv/), `uv run streamlit run app.py` works too.

## Configuration

| Variable | Required | Meaning |
|----------|----------|---------|
| `GEMINI_API_KEY` | Yes | Your Gemini API key. Without it the waiter says it isn't set up yet, and reviews fall back to star-based sentiment. |
| `GEMINI_MODEL` | No | Main model for the waiter and the review classifier. Defaults to `gemini-2.5-flash`. |
| `GEMINI_FALLBACK_MODEL` | No | Used if the main model errors or times out. Defaults to `gemini-3.5-flash-lite`. |
| `GEMINI_EMBEDDING_MODEL` | No | Model used for review search. Defaults to `gemini-embedding-001`. Changing it re-embeds old reviews automatically on the next search. |
| `REVIEW_SEARCH_MIN_SCORE` | No | How close a review must be to count as a match (0 to 1). Defaults to `0.62`. Raise it for stricter results, lower it for more. |
| `RESTAURANT_DB_PATH` | No | Where the SQLite file lives. Defaults to `restaurant.db` next to `app.py`. |

Each Gemini request times out after 20 seconds. If the main model fails, the fallback model is
tried. If both fail, the chat shows a short error message and reviews use the star-based fallback,
so nothing hangs and no review is lost.

On Streamlit Community Cloud, set these under **Manage app → Settings → Secrets**:

```toml
GEMINI_API_KEY = "your-key-here"
GEMINI_MODEL = "your-preferred-gemini-model"
```

## Customising

- **Menu and prices:** edit the `MENU` list in `menu.py`. Add an `"image"` URL to an item to show
  a photo instead of its emoji.
- **Restaurant name:** change `RESTAURANT_NAME` in `app.py`, and the name in the system prompt in
  `gemini_assistant.py`.
- **Waiter personality and rules:** edit `build_system_prompt()` in `gemini_assistant.py`.
- **Review themes:** edit the `Theme` list in `reviews.py` and the matching line in
  `REVIEW_PROMPT` in `gemini_assistant.py`.

## Known limitations

- Phone-number matching only stops casual spam. Anyone who knows an order number and the phone
  number on it can post a review. It is not real authentication.
- The search match threshold (`0.62`) was tuned on a small set of sample reviews. Vague questions
  such as "is it good value?" can still return loosely related reviews. Check the match
  percentage, and adjust `REVIEW_SEARCH_MIN_SCORE` once you have real reviews.
- Search compares a query against every review in memory. That is fine for thousands of reviews.
  For far more, switch to a vector index such as `sqlite-vec` or pgvector.
- Orders are not sent to a kitchen or emailed. They are only saved to the database.
