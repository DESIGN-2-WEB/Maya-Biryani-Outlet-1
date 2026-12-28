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
  6 characters, not a common word or an easy number; a sign-in lasts 7 days;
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

## 29 Dec 2026: Security audit

- **Bills:** the server checks every price against the menu; a wrong or old one
  is refused and the till shows the current price. Only one-off items keep the
  typed price. Only admins can read past bills.
- **Sign-in:** an attempt is counted before the password is checked, and
  changing a password has the same limit of 5 wrong tries.
- **Accounts:** a deleted account loses access within 2 seconds, and one that
  comes back from a backup has no password until a new one is set.
- **Python packages** are fixed to the versions that were tested.

## 29 Dec 2026: Ready for Vercel

- **Discounts** are saved in whole rupees, as the till prints them. Before, ₹155
  less 5% printed ₹147 and was saved as ₹147.25.
- **Database:** if it cannot be reached when the API starts, the next request
  tries again. Before, that copy of the API kept failing.
- **Malformed requests** and damaged backup files get a clear refusal instead of
  a server error.
- `MONGO_DB_NAME` is in the list of variables to set on Vercel.
- **After an update** of the live site, a till left open reloads itself when it
  needs a page from the new version. Before, Analytics opened blank.
- The login page no longer repeats "An Andhra Original" under the logo, and the
  tagline is now "An Andhra Original" everywhere.
- Unused styles, a delete pop-up that could not open and the old round logo
  were removed.

## 29 Dec 2026: Faster

- **Till:** the menu shows at once from the copy the device saw last, then the
  current one replaces it. The server still checks every price.
- An admin's till loads the menu once instead of twice, and gets Analytics ready
  in the background.
- The login logo is 47 KB instead of 138 KB, and browsers keep the icons.

### Open items

- Deploy to Vercel (README, Deploy to Vercel) and print one bill on the real
  printer.
- Add the menu items and prices, the phone number and, if there is one, the GST
  number.
- Code: https://github.com/DESIGN-2-WEB/Maya-Biryani-Outlet-1
