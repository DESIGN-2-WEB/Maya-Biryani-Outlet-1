"""Request payload validation for bills and orders."""

import math
import unicodedata

from server import settings

MAX_ITEMS_PER_BILL = 200
# The category one-off items from the + button are filed under.
CUSTOM_CATEGORY = "custom"
# Far above anything the restaurant sells; they stop a crafted request from
# storing an amount or a text that breaks Analytics, reports and backups.
MAX_PRICE = 1_000_000
MAX_QTY = 10_000
MAX_NAME_CHARS = 200
MAX_TABLE_CHARS = 40


def parse_price(value) -> float | None:
    """``value`` as a price, or None if it is not an ordinary number of 0 to
    MAX_PRICE. (JSON and float() accept NaN and Infinity, which pass a plain
    "below zero" check and then make every answer that holds them unreadable.)"""
    try:
        price = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return price if math.isfinite(price) and 0 <= price <= MAX_PRICE else None


def clean_items(raw) -> tuple[list | None, str]:
    """Normalize a cart into ``[{name, price, qty, category?}]`` or return an error message."""
    if not isinstance(raw, list):
        return None, "Items must be an array"
    if not raw:
        return None, "At least one item is required"
    if len(raw) > MAX_ITEMS_PER_BILL:
        return None, f"A bill cannot hold more than {MAX_ITEMS_PER_BILL} items"

    items = []
    for entry in raw:
        if not isinstance(entry, dict):
            return None, "Each item must be an object"
        name = str(entry.get("name", "")).strip()
        if not name:
            return None, "Every item needs a name"
        if len(name) > MAX_NAME_CHARS:
            return None, f"An item name cannot be longer than {MAX_NAME_CHARS} characters"
        price = parse_price(entry.get("price", 0))
        if price is None:
            return None, f"Price must be a number from 0 to {MAX_PRICE} for {name!r}"
        try:
            qty = int(entry.get("qty", 0))
        except (TypeError, ValueError, OverflowError):
            return None, f"Invalid quantity for {name!r}"
        if not 1 <= qty <= MAX_QTY:
            return None, f"Quantity must be from 1 to {MAX_QTY} for {name!r}"
        line = {"name": name, "price": price, "qty": qty}
        # The menu category the item came from, for earnings per category.
        category = str(entry.get("category") or "").strip().lower()[:60]
        if category:
            line["category"] = category
        items.append(line)
    return items, ""


def _menu_key(name) -> str:
    """A name as the menu is searched: capitals, extra spaces, invisible
    characters and look-alike forms of the same letter do not count."""
    text = unicodedata.normalize("NFKC", str(name))
    text = "".join(c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf"))
    return " ".join(text.split()).casefold()


def menu_prices(menu_items) -> dict[str, dict]:
    """What each line of a bill may cost: an ordinary item under its name, an
    item with sizes under "name (size)", as the billing page writes them. A
    one-off item (any cashier can add one) never replaces a menu item's price."""
    prices = {}
    for item in menu_items:
        name = str(item.get("name", ""))
        category = (item.get("category") or "other").strip().lower()
        if item.get("is_group"):
            sizes = {f"{name} ({size})": price for size, price in (item.get("group_prices") or {}).items()}
        else:
            sizes = {name: item.get("price")}
        for line, price in sizes.items():
            known = prices.get(_menu_key(line))
            if known and (category == CUSTOM_CATEGORY or known["category"] != CUSTOM_CATEGORY):
                continue
            prices[_menu_key(line)] = {"price": parse_price(price or 0) or 0.0, "category": category}
    return prices


def on_menu(name: str, menu_items) -> bool:
    """Whether a bill line called ``name`` would already mean a menu item."""
    return _menu_key(name) in menu_prices(menu_items)


def check_prices(items: list, menu_items, custom_category: str) -> tuple[str, dict]:
    """Compare a bill's lines with the menu, so a changed request cannot sell
    an item at another price. Only one-off items keep the price that was typed.

    Returns ``("", {})`` when all is right (each line then carries the menu's
    category), otherwise a message and the right prices ``{name: price}``.
    """
    prices = menu_prices(menu_items)
    changed = {}
    for line in items:
        known = prices.get(_menu_key(line["name"]))
        if known is None:
            if line.get("category") != custom_category:
                return f"{line['name']} is no longer on the menu. Remove it from the bill and try again.", {}
            continue
        line["category"] = known["category"]
        if round(line["price"], 2) != round(known["price"], 2):
            changed[line["name"]] = known["price"]
    if changed:
        return f"The price of {', '.join(changed)} has changed. Check the new total, then print again.", changed
    return "", {}


def validate_bill(data: dict) -> tuple[dict | None, str]:
    """Validate and normalize an incoming bill.

    Returns ``(bill_fields, "")`` on success or ``(None, message)`` on failure.
    Totals are recomputed from the items so a tampered client cannot dictate
    the amount recorded in the books.
    """
    if not isinstance(data, dict):
        return None, "Invalid request format"

    items, error = clean_items(data.get("items"))
    if items is None:
        return None, error

    current = settings.get()
    payments = current.get("paymentMethods") or []
    order_types = current.get("orderTypes") or []
    if not payments or not order_types:
        return None, "Payment methods and order types are not set up (python -m server.settings)"

    # An empty choice means the preselected one: the first in each list.
    payment = str(data.get("payment", "")).strip() or payments[0]
    if payment not in payments:
        return None, f"Invalid payment method: {payment}"

    order_type = str(data.get("orderType", "")).strip() or order_types[0]
    if order_type not in order_types:
        return None, f"Invalid order type: {order_type}"

    try:
        discount = float(data.get("discount", 0) or 0)
    except (TypeError, ValueError):
        return None, "Invalid discount"
    if not 0 <= discount <= 100:
        return None, "Discount must be between 0 and 100"

    table_no = str(data.get("tableNo", "")).strip()
    if len(table_no) > MAX_TABLE_CHARS:
        return None, "Table number is too long"

    subtotal = round(sum(i["price"] * i["qty"] for i in items), 2)
    # Whole rupees, halves up: exactly what the till shows and prints.
    discount_amount = math.floor(subtotal * discount / 100 + 0.5)
    total = round(subtotal - discount_amount, 2)

    return {
        "items": items,
        "subtotal": subtotal,
        "discount": discount,
        "discountAmount": discount_amount,
        "total": total,
        "payment": payment,
        "orderType": order_type,
        "tableNo": table_no,
    }, ""
