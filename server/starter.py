"""First-time setup of Maaya Biryani's own, empty database.

    python -m server.starter

Adds the restaurant settings, the two menu categories (Biryanis and Beverages)
and three staff accounts: admin, cashier1 and cashier2. It asks for each
account's password first, without showing it; passwords are never written in
the code. It adds no items or prices: those are added on screen.

It refuses to touch a database that already has settings, categories, menu
items, accounts or bills, so it cannot change a restaurant that is in use.
"""

import getpass
import sys

from server import db, settings
from server.passwords import set_password
from server.roles import ADMIN, CASHIER
from server.security import password_problem
from server.timeutil import utc_now

# In menu order. The app keeps category names in lower case.
CATEGORIES = ("biryanis", "beverages")

# (username on the login list, role). The email only identifies the account
# in the database; nothing is ever sent to it.
ACCOUNTS = (("admin", ADMIN), ("cashier1", CASHIER), ("cashier2", CASHIER))
EMAIL_DOMAIN = "maayabiryani.local"

SETTINGS = {
    "name": "Maaya Biryani",
    "title": "Maaya Biryani",
    "shortName": "Maaya Biryani",
    "tagline": "Biryani untey life set anthe",
    "billTagline": "An Andhra Original",
    "location": "Near ANITS College, opp. Akshari Kakathiya Apartment, Tagarapuvalasa",
    "owner": "Veera Sai Koushik",
    "credit": "© D2W 2026",
    "receiptFooter": ["Thank you!", "Visit again"],
    "loginHeadline": ["Every order,", "*perfectly* billed."],
    "loginFeatures": [
        "receipt|Counter billing",
        "chart|Sales analytics",
        "menu|Menu & categories",
    ],
    "paymentMethods": ["Cash", "UPI"],
    "orderTypes": ["Dine-In", "Takeaway"],
    "tableCount": 10,
}


def require_empty() -> None:
    """Raise SystemExit if the connected database already holds anything."""
    in_use = [
        name
        for name, collection in (
            ("settings", db.settings),
            ("categories", db.categories),
            ("menu items", db.custom_items),
            ("accounts", db.users),
            ("bills", db.bills),
        )
        if collection.find_one({}, {"_id": 1})
    ]
    if in_use:
        raise SystemExit(f"Nothing changed: this database already has {', '.join(in_use)}.")


def ask_passwords() -> dict[str, str]:
    """A password for every account, typed twice; asks again until it is valid."""
    passwords = {}
    for username, role in ACCOUNTS:
        while username not in passwords:
            password = getpass.getpass(f"Password for {username}: ")
            problem = password_problem(password, role)
            if problem:
                print(f"{problem}. Try again.")
            elif getpass.getpass(f"Repeat it for {username}: ") != password:
                print("The two did not match. Try again.")
            else:
                passwords[username] = password
    return passwords


def run(passwords: dict[str, str]) -> None:
    """Fill the connected database, which must be empty."""
    require_empty()
    now = utc_now()
    db.categories.insert_many(
        [
            {"name": name, "position": position, "createdAt": now, "createdBy": "starter"}
            for position, name in enumerate(CATEGORIES, start=1)
        ]
    )
    db.settings.insert_one({"_id": settings.DOC_ID, **SETTINGS})
    settings.forget_cache()
    for username, role in ACCOUNTS:
        set_password(f"{username}@{EMAIL_DOMAIN}", passwords[username], role=role, username=username)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not db.connect():
        raise SystemExit("Cannot reach MongoDB")
    require_empty()
    run(ask_passwords())
    print(f"Added the settings for {SETTINGS['name']} and the categories: {', '.join(CATEGORIES)}")
    print(f"Accounts ready to sign in: {', '.join(name for name, _ in ACCOUNTS)}")


if __name__ == "__main__":
    main()
