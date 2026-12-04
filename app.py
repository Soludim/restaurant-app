"""app.py - the Streamlit user interface. Run with: uv run streamlit run app.py"""
import streamlit as st

import menu
from gemini_assistant import chat_with_waiter

RESTAURANT_NAME = "Sandra Chuks Kitchen"

st.set_page_config(page_title=RESTAURANT_NAME, page_icon="🍲", layout="wide")

# ---------------------------------------------------------------------------
# Session state: Streamlit re-runs this file on every click, so anything we
# want to remember (cart, chat, orders) lives in st.session_state.
# ---------------------------------------------------------------------------
st.session_state.setdefault("cart", {})            # {item_id: quantity}
st.session_state.setdefault("chat", [])            # [{"role": ..., "content": ...}]
st.session_state.setdefault("pending_order", None)  # order waiting for confirmation
st.session_state.setdefault("last_order", None)     # most recent confirmed order
st.session_state.setdefault("orders", [])           # all confirmed orders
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

tab_menu, tab_chat, tab_cart = st.tabs(["🍽️ Menu", "🤖 Ask the Waiter", "🛒 Cart & Checkout"])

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
                order = dict(p)
                order["number"] = len(st.session_state.orders) + 1
                order["summary"] = menu.cart_summary_text(cart)  # snapshot before clearing
                st.session_state.orders.append(order)
                st.session_state.last_order = order
                st.session_state.pending_order = None
                cart.clear()
                st.rerun()
            if b2.button("✏️ Edit details", use_container_width=True):
                st.session_state.pending_order = None
                st.rerun()
