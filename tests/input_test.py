"""Unit tests for crafted input: amounts, long texts, spreadsheet formulas and
what a cashier may add to the menu. No database or server needed.

    python -m unittest tests.input_test
"""

import gzip
import io
import json
import unittest
from datetime import date, datetime, timezone
from unittest import mock

from bson.objectid import ObjectId
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token
from openpyxl import load_workbook
from werkzeug.datastructures import MultiDict

from server import api, db
from server.db import BILL_RETENTION_DAYS
from server.reports import build_sales_workbook
from server.restore import RestoreError, read_backup
from server.routes import bills, menu
from server.routes.bills import MAX_PAGE_SIZE, bills_query
from server.security import hash_password, verify_account
from server.validation import CUSTOM_CATEGORY, MAX_NAME_CHARS, MAX_PRICE, check_prices, parse_price, validate_bill

SETTINGS = {"title": "Test", "paymentMethods": ["Cash"], "orderTypes": ["Dine-in"]}


class BillInputTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("server.settings.get", return_value=SETTINGS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _bill(self, item='{"name": "Tea", "price": 10, "qty": 2}', extra=""):
        return validate_bill(json.loads(f'{{"items": [{item}]{extra}}}'))[0]

    def test_an_ordinary_bill_is_accepted(self):
        self.assertEqual(self._bill()["total"], 20)

    def test_prices_that_are_not_ordinary_numbers_are_refused(self):
        for price in ("NaN", "Infinity", "-Infinity", "-1", "1e308", '"abc"', "null"):
            self.assertIsNone(self._bill(f'{{"name": "Tea", "price": {price}, "qty": 1}}'), price)

    def test_quantities_out_of_range_are_refused(self):
        for qty in ("NaN", "Infinity", "0", "-1", "1e30"):
            self.assertIsNone(self._bill(f'{{"name": "Tea", "price": 1, "qty": {qty}}}'), qty)

    def test_a_discount_is_rounded_to_whole_rupees_like_the_till(self):
        for price, discount, total in ((155, 5, 147), (150, 5, 142), (99.5, 10, 89.5), (200, 0, 200)):
            bill = self._bill(f'{{"name": "Rice", "price": {price}, "qty": 1}}', f', "discount": {discount}')
            self.assertEqual(bill["total"], total)

    def test_a_discount_that_is_not_a_number_is_refused(self):
        self.assertIsNone(self._bill(extra=', "discount": NaN'))

    def test_very_long_texts_are_refused(self):
        name = "x" * (MAX_NAME_CHARS + 1)
        self.assertIsNone(self._bill(f'{{"name": "{name}", "price": 1, "qty": 1}}'))
        self.assertIsNone(self._bill(extra=f', "tableNo": "{name}"'))

    def test_price_limits(self):
        self.assertEqual(parse_price("99.5"), 99.5)
        self.assertEqual(parse_price(MAX_PRICE), MAX_PRICE)
        self.assertIsNone(parse_price("nan"))


MENU = [
    {"name": "Chicken Biryani", "category": "biryanis", "is_group": False, "price": 250},
    {"name": "Family Pack", "category": "biryanis", "is_group": True, "price": None,
     "group_prices": {"duo": 400.0, "family": 799.5}},
]


class MenuPriceTest(unittest.TestCase):
    def _check(self, name, price, category="biryanis"):
        line = {"name": name, "price": price, "qty": 1, "category": category}
        return (*check_prices([line], MENU, CUSTOM_CATEGORY), line)

    def test_menu_prices_are_accepted(self):
        for name, price in (("Chicken Biryani", 250), ("Family Pack (duo)", 400), ("Family Pack (family)", 799.5)):
            self.assertEqual(self._check(name, price)[0], "", name)

    def test_another_price_is_refused_with_the_right_one(self):
        problem, prices, _ = self._check("Chicken Biryani", 1)
        self.assertTrue(problem)
        self.assertEqual(prices, {"Chicken Biryani": 250})

    def test_calling_it_a_one_off_or_changing_capitals_does_not_help(self):
        for name in ("Chicken Biryani", "chicken  BIRYANI", "family pack (DUO)"):
            self.assertTrue(self._check(name, 1, CUSTOM_CATEGORY)[0], name)

    def test_hidden_or_look_alike_characters_do_not_help(self):
        for name in ("Chicken\u200b Biryani", "Chicken\u00a0Biryani", "\uff23hicken Biryani", "Chicken Biryani\u00ad"):
            self.assertTrue(self._check(name, 1, CUSTOM_CATEGORY)[0], ascii(name))

    def test_a_one_off_item_cannot_replace_a_menu_price(self):
        fakes = [{"name": n, "category": CUSTOM_CATEGORY, "is_group": False, "price": 1}
                 for n in ("Family Pack (duo)", "Chicken  Biryani")]
        for menu_items in (MENU + fakes, fakes + MENU):
            for name in ("Family Pack (duo)", "Chicken Biryani"):
                line = {"name": name, "price": 1, "qty": 1, "category": CUSTOM_CATEGORY}
                self.assertTrue(check_prices([line], menu_items, CUSTOM_CATEGORY)[0], name)

    def test_the_menu_decides_the_category(self):
        self.assertEqual(self._check("Chicken Biryani", 250, "beverages")[2]["category"], "biryanis")

    def test_only_one_off_items_may_be_missing_from_the_menu(self):
        self.assertEqual(self._check("Special Thali", 99, CUSTOM_CATEGORY)[0], "")
        self.assertTrue(self._check("Special Thali", 99)[0])
        self.assertTrue(self._check("Family Pack", 1)[0], "a size must be named")

    def test_a_refused_bill_is_not_saved_and_takes_no_number(self):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "test-secret-key-long-enough-for-hs256-signing"
        JWTManager(app)
        app.register_blueprint(bills.bp)
        with app.app_context():
            headers = {"Authorization": f"Bearer {create_access_token(identity=str(ObjectId()))}"}
        items, saved = mock.MagicMock(), mock.MagicMock()
        items.find.return_value = MENU
        saved.insert_one.return_value.inserted_id = ObjectId()
        user = {"_id": ObjectId(), "role": "cashier", "username": "cashier1"}
        with mock.patch.multiple(db, client=object(), custom_items=items, bills=saved), \
                mock.patch.object(api, "current_user", return_value=user), \
                mock.patch.object(api.killswitch, "state", return_value={"on": False}), \
                mock.patch("server.settings.get", return_value=SETTINGS), \
                mock.patch.object(bills, "_next_bill_number", return_value=1) as number:
            def send(price):
                body = {"items": [{"name": "Chicken Biryani", "price": price, "qty": 2, "category": "biryanis"}]}
                return app.test_client().post("/api/bill", json=body, headers=headers)

            refused = send(1)
            self.assertEqual((refused.status_code, refused.get_json()["prices"]), (409, {"Chicken Biryani": 250}))
            number.assert_not_called()
            saved.insert_one.assert_not_called()
            accepted = send(250)
            self.assertEqual((accepted.status_code, accepted.get_json()["bill"]["total"]), (201, 500))


class BillRegisterAccessTest(unittest.TestCase):
    def test_only_an_admin_reads_past_bills(self):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "test-secret-key-long-enough-for-hs256-signing"
        JWTManager(app)
        app.register_blueprint(bills.bp)
        with app.app_context():
            headers = {"Authorization": f"Bearer {create_access_token(identity=str(ObjectId()))}"}
        saved = mock.MagicMock()
        saved.find.return_value.sort.return_value.limit.return_value = []
        saved.find_one.return_value = None
        for role, expected in (("cashier", [403, 403]), ("admin", [200, 404])):
            with mock.patch.multiple(db, client=object(), bills=saved), \
                    mock.patch.object(api, "current_user", return_value={"_id": ObjectId(), "role": role}), \
                    mock.patch.object(api.killswitch, "state", return_value={"on": False}):
                got = [app.test_client().get(path, headers=headers).status_code
                       for path in ("/api/bills", f"/api/bill/{ObjectId()}")]
            self.assertEqual(got, expected, role)


class BillListLimitTest(unittest.TestCase):
    def test_limit_stays_within_the_page_size(self):
        for asked, given in (("-50000", 1), ("99999999", MAX_PAGE_SIZE), ("5", 5)):
            self.assertEqual(bills_query(MultiDict({"limit": asked}))[1], given)

    def test_a_huge_number_of_days_does_not_fail(self):
        query, _ = bills_query(MultiDict({"days": "999999999"}))
        age = datetime.now(timezone.utc) - query["createdAt"]["$gte"]
        self.assertLessEqual(age.days, BILL_RETENTION_DAYS + 1)


class ReportTextTest(unittest.TestCase):
    def _workbook(self, text):
        bill = {
            "createdAt": datetime(2026, 12, 1, 6, tzinfo=timezone.utc), "billNumber": 1, "total": 10,
            "items": [{"name": text, "price": 10, "qty": 1}],
            "payment": text, "orderType": text, "tableNo": text, "createdBy": text,
        }
        data = build_sales_workbook([bill], date(2026, 12, 1), date(2026, 12, 1), {**SETTINGS, "title": text})
        return [cell for sheet in load_workbook(io.BytesIO(data)) for row in sheet for cell in row]

    def test_names_never_become_formulas(self):
        formula = '=HYPERLINK("http://example.com","x")'
        cells = self._workbook(formula)
        self.assertEqual([c.coordinate for c in cells if c.data_type == "f"], [])
        self.assertIn(formula, [c.value for c in cells], "the text itself is kept")

    def test_control_characters_do_not_stop_the_report(self):
        self.assertIn("Tea", [c.value for c in self._workbook("T\x01ea")])


class CreateItemTest(unittest.TestCase):
    def _create(self, role, menu_items=(), **form):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "test-secret-key-long-enough-for-hs256-signing"
        JWTManager(app)
        app.register_blueprint(menu.bp)
        with app.app_context():
            token = create_access_token(identity=str(ObjectId()))
        items = mock.MagicMock()
        items.find_one.return_value = None
        items.find.return_value = list(menu_items)
        items.insert_one.return_value.inserted_id = ObjectId()
        user = {"_id": ObjectId(), "role": role, "email": "t@example.com"}
        with mock.patch.multiple(db, client=object(), custom_items=items, categories=mock.MagicMock()), \
                mock.patch.object(api, "current_user", return_value=user), \
                mock.patch.object(menu, "_next_position", return_value=1), \
                mock.patch.object(api.killswitch, "state", return_value={"on": False}):
            reply = app.test_client().post(
                "/api/custom-items", data=form, headers={"Authorization": f"Bearer {token}"})
        return reply.status_code, (reply.get_json() or {}).get("item")

    def test_a_cashier_adds_only_one_off_items(self):
        status, item = self._create("cashier", name="A", price="5", category="biryani", image_url="https://x.test/a.png")
        self.assertEqual((status, item["category"], item["imageUrl"]), (201, "custom", None))

    def test_a_one_off_item_cannot_take_a_menu_name(self):
        for name in ("Family Pack (duo)", "chicken  biryani"):
            self.assertEqual(self._create("cashier", MENU, name=name, price="1")[0], 400, name)
        self.assertEqual(self._create("cashier", MENU, name="Special Thali", price="99")[0], 201)

    def test_an_admin_chooses_category_and_picture(self):
        status, item = self._create("admin", name="A", price="5", category="biryani", image_url="https://x.test/a.png")
        self.assertEqual((status, item["category"], item["imageUrl"]), (201, "biryani", "https://x.test/a.png"))

    def test_bad_prices_and_names_are_refused(self):
        for form in ({"price": "nan"}, {"price": "inf"}, {"price": "0"}, {"price": "5", "name": "x" * 500},
                     {"is_group": "1", "group_prices": '{"solo": NaN, "duo": 5}'}):
            self.assertEqual(self._create("admin", **{"name": "A", **form})[0], 400, form)


class MissingAccountTest(unittest.TestCase):
    def test_only_the_right_password_of_a_real_account_passes(self):
        user = {"password": hash_password("secret-123")}
        self.assertTrue(verify_account("secret-123", user))
        self.assertFalse(verify_account("wrong", user))
        self.assertFalse(verify_account("secret-123", None))
        self.assertFalse(verify_account("secret-123", {}))

    def test_a_missing_account_still_costs_a_password_check(self):
        with mock.patch("server.security.bcrypt.checkpw", return_value=True) as check:
            self.assertFalse(verify_account("anything", None))
        check.assert_called_once()


class OddRequestTest(unittest.TestCase):
    def test_json_that_is_not_an_object_counts_as_empty(self):
        app = Flask(__name__)
        for body, expected in (("[1]", {}), ('"x"', {}), ("not json", {}), ('{"a": 1}', {"a": 1})):
            with app.test_request_context(method="POST", data=body, content_type="application/json"):
                self.assertEqual(api.json_body(), expected)

    def test_a_damaged_backup_is_refused(self):
        whole = gzip.compress(b'{"format": "restaurant-pos-backup"}' * 50)
        for damaged in (whole[:-12], whole[:12] + b"\xff" * 20, b"\x1f\x8b"):
            with self.assertRaises(RestoreError):
                read_backup(damaged)


class ReconnectTest(unittest.TestCase):
    def test_a_failed_start_is_tried_again_but_not_on_every_request(self):
        with mock.patch.multiple(db, client=None, _retry_at=100.0), \
                mock.patch.object(db, "connect") as connect, \
                mock.patch("server.db.time.monotonic", return_value=99.0) as clock:
            self.assertFalse(db.available())
            connect.assert_not_called()
            clock.return_value = 101.0
            db.available()
            connect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
