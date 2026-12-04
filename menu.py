"""menu.py - the food menu plus all cart and price functions.

Everything here is plain Python (no Streamlit, no Gemini), so it is easy to read
and test. The cart is a simple dictionary: {item_id: quantity}.
"""

# ---------------------------------------------------------------------------
# The menu: a simple list of dictionaries. Prices are in Ghana Cedis (GHS).
# "emoji" is shown on the card. Add an optional "image" URL to an item and the
# app will show that photo instead of the emoji.
# ---------------------------------------------------------------------------
MENU = [
    {"id": "jollof_chicken", "name": "Jollof Rice with Chicken", "emoji": "🍛", "price": 65.00,
     "category": "Main",
     "description": "Smoky party-style jollof rice served with grilled chicken and shito.",
     "ingredients": "rice, tomatoes, onions, pepper, spices, chicken, shito"},
    {"id": "waakye", "name": "Waakye", "emoji": "🍚", "price": 45.00,
     "category": "Main",
     "description": "Rice and beans with spaghetti, gari, boiled egg, salad and stew.",
     "ingredients": "rice, black-eyed beans, spaghetti, gari, egg, salad, tomato stew"},
    {"id": "banku_tilapia", "name": "Banku with Tilapia", "emoji": "🐟", "price": 80.00,
     "category": "Main",
     "description": "Fermented corn-and-cassava banku with grilled tilapia and hot pepper sauce.",
     "ingredients": "corn dough, cassava dough, tilapia, pepper, tomatoes, onions"},
    {"id": "fried_rice", "name": "Fried Rice", "emoji": "🍤", "price": 60.00,
     "category": "Main",
     "description": "Vegetable fried rice with chicken and a side of coleslaw.",
     "ingredients": "rice, carrots, green peas, spring onions, chicken, soy sauce"},
    {"id": "fufu_light_soup", "name": "Fufu with Light Soup", "emoji": "🥣", "price": 70.00,
     "category": "Main",
     "description": "Pounded cassava and plantain fufu in spicy goat light soup.",
     "ingredients": "cassava, plantain, goat meat, tomatoes, pepper, ginger, garden eggs"},
    {"id": "sobolo", "name": "Sobolo", "emoji": "🥤", "price": 15.00,
     "category": "Drink",
     "description": "Chilled hibiscus drink spiced with ginger and cloves.",
     "ingredients": "hibiscus leaves, ginger, cloves, sugar"},
    {"id": "asaana", "name": "Asaana", "emoji": "🧃", "price": 15.00,
     "category": "Drink",
     "description": "Refreshing fermented corn drink, lightly sweet and spiced.",
     "ingredients": "corn, ginger, cloves, sugar"},
    {"id": "bottled_water", "name": "Bottled Water", "emoji": "💧", "price": 5.00,
     "category": "Drink",
     "description": "500ml bottled water.",
     "ingredients": "water"},
]


def get_item(item_id):
    """Return the menu item with this id, or None if it does not exist."""
    for item in MENU:
        if item["id"] == item_id:
            return item
    return None


def format_price(amount):
    """Format a number as Ghana Cedis, e.g. 130 -> 'GHS 130.00'."""
    return f"GHS {amount:,.2f}"


# ---------------------------------------------------------------------------
# Cart operations. Each one takes the cart dictionary and changes it directly.
# ---------------------------------------------------------------------------
def add_to_cart(cart, item_id, quantity=1):
    """Add `quantity` of an item. Returns (success, message)."""
    item = get_item(item_id)
    if item is None:
        return False, f"'{item_id}' is not on our menu."
    if quantity < 1:
        return False, "Quantity must be at least 1."
    cart[item_id] = cart.get(item_id, 0) + quantity
    return True, f"Added {quantity} x {item['name']}."


def change_quantity(cart, item_id, change):
    """Increase (+1) or decrease (-1) an item. Reaching 0 removes it."""
    if item_id not in cart:
        return
    cart[item_id] += change
    if cart[item_id] <= 0:
        del cart[item_id]


def remove_from_cart(cart, item_id, quantity=None):
    """Remove `quantity` of an item, or the whole line if quantity is None.
    Returns (success, message)."""
    item = get_item(item_id)
    if item is None or item_id not in cart:
        return False, "That item is not in the cart."
    if quantity is None or quantity >= cart[item_id]:
        del cart[item_id]
        return True, f"Removed {item['name']} from the cart."
    cart[item_id] -= quantity
    return True, f"Removed {quantity} x {item['name']}."


def cart_lines(cart):
    """Turn the cart into a list of lines with prices calculated in Python."""
    lines = []
    for item_id, qty in cart.items():
        item = get_item(item_id)
        lines.append({"id": item_id, "name": item["name"], "quantity": qty,
                      "unit_price": item["price"], "line_total": item["price"] * qty})
    return lines


def cart_total(cart):
    """Subtotal/total of the cart (no extra fees, so they are the same)."""
    return sum(line["line_total"] for line in cart_lines(cart))


def cart_summary_text(cart):
    """A readable summary of the cart (used by the AI and the checkout page)."""
    if not cart:
        return "The cart is empty. Total: GHS 0.00"
    rows = [f"{l['quantity']} x {l['name']} @ {format_price(l['unit_price'])} = "
            f"{format_price(l['line_total'])}" for l in cart_lines(cart)]
    return "\n".join(rows) + f"\nTotal: {format_price(cart_total(cart))}"
