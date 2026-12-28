"""Unit tests for the first-time setup; no database or server needed.

    python -m unittest tests.starter_test
"""

import unittest
from unittest import mock

from server import db, settings, starter
from server.security import verify_password

COLLECTIONS = ("settings", "categories", "custom_items", "users", "bills")
PASSWORDS = {"admin": "test-admin", "cashier1": "test-one", "cashier2": "test-two"}


class StarterTest(unittest.TestCase):
    def setUp(self):
        self.fakes = {name: mock.MagicMock() for name in COLLECTIONS}
        for fake in self.fakes.values():
            fake.find_one.return_value = None
        patcher = mock.patch.multiple(db, **self.fakes)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_empty_database_gets_the_two_categories_in_order(self):
        starter.run(PASSWORDS)
        rows = self.fakes["categories"].insert_many.call_args.args[0]
        self.assertEqual([(r["name"], r["position"]) for r in rows], [("biryanis", 1), ("beverages", 2)])
        self.fakes["custom_items"].insert_many.assert_not_called()

    def test_every_setting_is_one_the_app_knows(self):
        starter.run(PASSWORDS)
        doc = self.fakes["settings"].insert_one.call_args.args[0]
        self.assertEqual(doc.pop("_id"), settings.DOC_ID)
        for field, value in doc.items():
            self.assertIsInstance(value, settings.FIELDS[field][0], field)

    def test_one_admin_and_two_cashiers_with_hashed_passwords(self):
        starter.run(PASSWORDS)
        saved = [call.args[1]["$set"] for call in self.fakes["users"].update_one.call_args_list]
        self.assertEqual(
            [(u["username"], u["role"]) for u in saved],
            [("admin", "admin"), ("cashier1", "cashier"), ("cashier2", "cashier")],
        )
        for user in saved:
            self.assertTrue(verify_password(PASSWORDS[user["username"]], user["password"]))
            self.assertNotIn(PASSWORDS[user["username"]], str(user))

    def test_a_bad_or_mistyped_password_is_asked_again(self):
        typed = ["short", "good-one", "different", "good-one", "good-one", "pass-two", "pass-two", "pass-three", "pass-three"]
        with mock.patch("getpass.getpass", side_effect=typed), mock.patch("builtins.print"):
            self.assertEqual(
                starter.ask_passwords(),
                {"admin": "good-one", "cashier1": "pass-two", "cashier2": "pass-three"},
            )

    def test_a_database_in_use_is_left_alone(self):
        for name in COLLECTIONS:
            with self.subTest(name):
                self.fakes[name].find_one.return_value = {"_id": 1}
                with self.assertRaises(SystemExit):
                    starter.run(PASSWORDS)
                self.fakes[name].find_one.return_value = None
        self.fakes["categories"].insert_many.assert_not_called()
        self.fakes["settings"].insert_one.assert_not_called()
        self.fakes["users"].update_one.assert_not_called()


if __name__ == "__main__":
    unittest.main()
