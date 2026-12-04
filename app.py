"""app.py - the Streamlit user interface. Run with: uv run streamlit run app.py"""
import pandas as pd
import streamlit as st
from pydantic import ValidationError

import db
import menu
import review_search
import reviews
from gemini_assistant import chat_with_waiter, classify_review
from gemini_client import EMBEDDING_MODEL

RESTAURANT_NAME = "Sandra Chuks Kitchen"

st.set_page_config(page_title=RESTAURANT_NAME, page_icon="🍲", layout="wide")


@st.cache_resource
def setup_database():
    db.init_db()  # creates restaurant.db and its tables on first run


setup_database()

# ---------------------------------------------------------------------------
# Session state: Streamlit re-runs this file on every click, so anything we
# want to remember (cart, chat, orders) lives in st.session_state.
# ---------------------------------------------------------------------------
st.session_state.setdefault("cart", {})            # {item_id: quantity}
st.session_state.setdefault("chat", [])            # [{"role": ..., "content": ...}]
st.session_state.setdefault("pending_order", None)  # order waiting for confirmation
st.session_state.setdefault("last_order", None)     # most recent confirmed order (confirmed orders live in SQLite)
cart = st.session_state.cart


# ---------------------------------------------------------------------------
# Button callbacks (run before the page re-draws, so the cart is always fresh)
# ---------------------------------------------------------------------------
def add_item(item_id):
    menu.add_to_cart(cart, item_id, 1)
    st.toast(f"Added {menu.get_item(item_id)['name']} to cart")


def plus_minus(item_id, change):
    menu.change_quantity(cart, item_id, change)


def remove_item(item_id):
    menu.remove_from_cart(cart, item_id)


# ---------------------------------------------------------------------------
# Header + sidebar mini-cart
# ---------------------------------------------------------------------------
st.title(f"🍲 {RESTAURANT_NAME}")
st.write("Akwaaba! Welcome to authentic Ghanaian food, cooked fresh. "
         "Browse the menu, chat with our AI waiter, or order straight from the cards.")

with st.sidebar:
    st.header("🛒 Your cart")
    if cart:
        for line in menu.cart_lines(cart):
            st.write(f"{line['quantity']} × {line['name']} — {menu.format_price(line['line_total'])}")
        st.subheader(f"Total: {menu.format_price(menu.cart_total(cart))}")
    else:
        st.write("Your cart is empty.")

tab_menu, tab_chat, tab_cart, tab_reviews = st.tabs(
    ["🍽️ Menu", "🤖 Ask the Waiter", "🛒 Cart & Checkout", "⭐ Reviews"])

# ---------------------------------------------------------------------------
# Tab 1: Menu cards (3 per row)
# ---------------------------------------------------------------------------
with tab_menu:
    columns_per_row = 3
    for start in range(0, len(menu.MENU), columns_per_row):
        cols = st.columns(columns_per_row)
        for col, item in zip(cols, menu.MENU[start:start + columns_per_row]):
            with col, st.container(border=True):
                if item.get("image"):
                    st.image(item["image"], use_container_width=True)
                else:
                    st.markdown(f"<div style='font-size:72px;text-align:center'>{item['emoji']}</div>",
                                unsafe_allow_html=True)
                st.subheader(item["name"])
                st.caption(item["category"])
                st.write(item["description"])
                st.markdown(f"**{menu.format_price(item['price'])}**")
                st.button("Add to cart", key=f"add_{item['id']}",
                          on_click=add_item, args=(item["id"],), use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 2: Chat with the Gemini waiter
# ---------------------------------------------------------------------------
with tab_chat:
    st.write("Try: *What do you have?*  •  *I want two plates of Jollof Rice with Chicken*  •  *What is my total?*")
    for message in st.session_state.chat:
        with st.chat_message(message["role"]):
            st.write(message["content"])

    user_text = st.chat_input("Talk to the waiter...")
    if user_text:
        with st.chat_message("user"):
            st.write(user_text)
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                reply = chat_with_waiter(cart, st.session_state.chat, user_text)
            st.write(reply)
        st.session_state.chat.append({"role": "user", "content": user_text})
        st.session_state.chat.append({"role": "assistant", "content": reply})
        st.rerun()  # redraw so the sidebar cart shows what the AI added

# ---------------------------------------------------------------------------
# Tab 3: Cart + checkout
# ---------------------------------------------------------------------------
with tab_cart:
    # Show the success message after an order is confirmed
    if st.session_state.last_order:
        order = st.session_state.last_order
        st.success(f"🎉 Order #{order['number']} confirmed! Thank you, {order['name']}.")
        st.write(f"**{order['method']}** • Phone: {order['phone']}")
        if order["method"] == "Delivery":
            st.write(f"Delivery address: {order['address']}")
        st.text(order["summary"])
        if st.button("Start a new order"):
            st.session_state.last_order = None
            st.rerun()

    elif not cart:
        st.info("Your cart is empty. Add something from the menu!")

    else:
        st.subheader("Your items")
        for line in menu.cart_lines(cart):
            c1, c2, c3, c4, c5 = st.columns([4, 1, 1, 1, 2])
            c1.write(f"**{line['name']}**  \n{menu.format_price(line['unit_price'])} each")
            c2.button("➖", key=f"minus_{line['id']}", on_click=plus_minus, args=(line["id"], -1))
            c3.write(f"**{line['quantity']}**")
            c4.button("➕", key=f"plus_{line['id']}", on_click=plus_minus, args=(line["id"], 1))
            c5.button("🗑️ Remove", key=f"rm_{line['id']}", on_click=remove_item, args=(line["id"],))
        st.write(f"Subtotal: {menu.format_price(menu.cart_total(cart))}")
        st.subheader(f"Total: {menu.format_price(menu.cart_total(cart))}")

        st.divider()
        st.subheader("Checkout")

        if st.session_state.pending_order is None:
            # Step 1: collect the customer's details
            name = st.text_input("Name")
            phone = st.text_input("Phone number")
            method = st.radio("Delivery or pickup?", ["Delivery", "Pickup"], horizontal=True)
            address = st.text_input("Delivery address") if method == "Delivery" else ""

            if st.button("Review order", type="primary"):
                if not name.strip() or not phone.strip():
                    st.error("Please enter your name and phone number.")
                elif method == "Delivery" and not address.strip():
                    st.error("Please enter a delivery address.")
                else:
                    st.session_state.pending_order = {
                        "name": name.strip(), "phone": phone.strip(),
                        "method": method, "address": address.strip(),
                    }
                    st.rerun()
        else:
            # Step 2: show the summary and ask the customer to confirm
            p = st.session_state.pending_order
            st.write("**Please check your order:**")
            st.write(f"Name: {p['name']}  \nPhone: {p['phone']}  \nMethod: {p['method']}")
            if p["method"] == "Delivery":
                st.write(f"Address: {p['address']}")
            st.text(menu.cart_summary_text(cart))

            b1, b2 = st.columns(2)
            if b1.button("✅ Confirm order", type="primary", use_container_width=True):
                try:
                    number = db.save_order(p, menu.cart_lines(cart), menu.cart_total(cart))
                except Exception as error:  # keep the cart so nothing is lost; let them retry
                    st.error(f"Sorry, we couldn't save your order. Please try again. ({error})")
                else:
                    order = dict(p)
                    order["number"] = number
                    order["summary"] = menu.cart_summary_text(cart)  # snapshot before clearing
                    st.session_state.last_order = order
                    st.session_state.pending_order = None
                    cart.clear()
                    st.rerun()
            if b2.button("✏️ Edit details", use_container_width=True):
                st.session_state.pending_order = None
                st.rerun()

# ---------------------------------------------------------------------------
# Tab 4: Reviews. Gemini labels each review (positive / neutral / negative) and gives it a theme.
# ---------------------------------------------------------------------------
with tab_reviews:
    item_names = {i["id"]: i["name"] for i in menu.MENU}

    # --- Summary + filters ---
    f1, f2 = st.columns(2)
    chosen_item = f1.selectbox("Dish", [None] + list(item_names), format_func=lambda i: "All dishes" if i is None else item_names[i])
    chosen_sentiment = f2.selectbox("Sentiment", [None] + [s.value for s in reviews.Sentiment],
                                    format_func=lambda s: "All" if s is None else f"{reviews.SENTIMENT_EMOJI[reviews.Sentiment(s)]} {s.title()}")

    stats = db.review_stats(chosen_item)
    m = st.columns(5)
    m[0].metric("Reviews", stats["total"])
    m[1].metric("Average rating", f"{stats['average']:.1f} / 5" if stats["total"] else "–")
    for col, sentiment in zip(m[2:], reviews.Sentiment):
        col.metric(f"{reviews.SENTIMENT_EMOJI[sentiment]} {sentiment.value.title()}", stats["sentiments"].get(sentiment.value, 0))
    if stats["themes"]:
        st.caption("What people talk about")
        st.bar_chart(pd.Series({reviews.THEME_LABELS[reviews.Theme(t)]: n for t, n in stats["themes"].items()}))

    # --- Search by meaning (e.g. "slow delivery" also finds "the rider took over an hour") ---
    search_text = st.text_input("🔎 Search reviews by meaning", max_chars=review_search.MAX_QUERY_CHARS,
                                placeholder="e.g. spicy and flavourful, slow delivery, good value")
    searching = bool(search_text.strip())
    if searching:
        with st.spinner("Searching..."):
            saved_reviews, search_mode = review_search.search_reviews(
                search_text, chosen_item, chosen_sentiment, k=10)
        if search_mode == "keyword":
            st.caption("Smart search is unavailable right now, so this is a plain word match.")
    else:
        saved_reviews = db.list_reviews(chosen_item, chosen_sentiment)

    # --- The reviews ---
    if not saved_reviews:
        st.info("No reviews match that search." if searching
                else "No reviews yet. Order something, then tell us what you thought!")
    for row in saved_reviews:
        review = reviews.Review.model_validate(row)
        with st.container(border=True):
            match = f"  ·  🎯 {row['score']:.0%} match" if searching and search_mode == "semantic" else ""
            st.write(f"{'⭐' * review.rating} **{review.item_name}**  ·  "
                     f"{reviews.SENTIMENT_EMOJI[review.sentiment]} {review.sentiment.value.title()}  ·  "
                     f"🏷️ {reviews.THEME_LABELS[review.theme]}{match}")
            st.text(review.text)  # plain text, so customers cannot post links or images

    # --- Write a review (only for people with a real order: order number + phone number) ---
    st.divider()
    st.subheader("Write a review")
    st.caption("Use the order number and phone number from your order.")
    if st.session_state.get("review_order") is None:
        with st.form("find_order"):
            order_number = st.number_input("Order number", min_value=1, step=1)
            phone = st.text_input("Phone number used on the order")
            if st.form_submit_button("Find my order"):
                order_items = db.find_order_items(int(order_number), phone)
                if order_items is None:
                    st.error("We couldn't find an order with that number and phone number.")
                else:
                    st.session_state.review_order = {"id": int(order_number), "items": order_items}
                    st.rerun()
    else:
        review_order = st.session_state.review_order
        with st.form("write_review"):
            item_id = st.selectbox("Which dish?", [i["item_id"] for i in review_order["items"]],
                                   format_func=lambda i: item_names.get(i, i))
            rating = st.select_slider("Rating", options=[1, 2, 3, 4, 5], value=5,
                                      format_func=lambda n: "⭐" * n)
            text = st.text_area("Your review", max_chars=500)
            if st.form_submit_button("Submit review", type="primary"):
                try:
                    submission = reviews.ReviewSubmission(
                        order_number=review_order["id"], item_id=item_id, rating=rating, text=text)
                except ValidationError as error:
                    st.error("; ".join(e["msg"] for e in error.errors()))
                else:
                    with st.spinner("Reading your review..."):
                        analysis, source = classify_review(submission.text, submission.rating)
                        embedding = review_search.embed_review(submission.text)  # None if unavailable
                    item = next(i for i in review_order["items"] if i["item_id"] == item_id)
                    try:
                        db.save_review(submission.order_number, item_id, item["item_name"],
                                       submission.rating, submission.text, analysis, source,
                                       embedding=embedding, embedding_model=EMBEDDING_MODEL)
                    except db.DuplicateReview:
                        st.error("You've already reviewed this dish on this order.")
                    except Exception as error:
                        st.error(f"Sorry, we couldn't save your review. Please try again. ({error})")
                    else:
                        st.session_state.review_order = None
                        st.toast("Thank you for your review!")
                        st.rerun()
        if st.button("Use a different order"):
            st.session_state.review_order = None
            st.rerun()
