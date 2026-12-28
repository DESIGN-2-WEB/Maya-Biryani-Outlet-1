# Project Log: Maaya Biryani POS

What was changed, why, and what is still open. Newest first. The project is
not under version control yet, so this file is its only history.

## 28 Dec 2026: Set up as Maaya Biryani's own project

Started from an earlier D2W billing project. That project's history, database,
keys and documents are not part of this one.

- **Separate from the start:** the old database connection was removed and new
  `JWT_SECRET_KEY` and `PASSWORD_VIEW_KEY` were generated. `MONGO_URI` is blank
  until Maaya's own database exists.
- **First-time setup** (`python -m server.starter`): the settings, the
  categories Biryanis and Beverages (no items), and the accounts `admin`,
  `cashier1` and `cashier2`. It refuses a database that is in use.
- **Look:** the yellow and indigo banner logo, icons made from it, and matching
  colours in both themes. Login page: turning yellow and indigo rays, details on
  a framed plate, three cards with titles only.
- **Bills:** "An Andhra Original" under the name (`billTagline`, editable in
  Management). Payment methods: Cash and UPI.
- **Phones:** zoom is off. Right-click is off except in text boxes.
- **Security audit:** no other website may call the live API; new passwords need
  8 characters, not only numbers and not a common word; a sign-in lasts 7 days;
  `python app.py` listens on this computer only; browsers are told to use https.
  No known flaws in the npm or Python packages.
- **Removed:** code that only served the earlier project's old data (base64
  pictures, a second copy of the bill date, an unused index, old sign-in keys)
  and its client document.

## 29 Dec 2026: Code tidied, nothing changed on screen

- `src/styles/index.css` (3,677 lines) is now a list of 17 files, one per part
  of the screen. Its order matters. Rules that could never apply were removed.
- The add, edit and delete item dialogs, and the bill register's print and
  delete dialogs, each have their own file.
- Checked by comparing every element's computed style before and after.

### Open items

- Create the database, set `MONGO_URI` and run the starter.
- Then run `tests/bill_number_test.py` and `tests/smoke_test.py`, and print one
  bill on the real printer. None of these has been done for this project.
- Add the menu items and prices, the phone number and, if there is one, the GST
  number.
- Code: https://github.com/DESIGN-2-WEB/Maya-Biryani-Outlet-1
