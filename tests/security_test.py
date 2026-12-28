"""Unit tests for the sign-in protections; no database or server needed.

    python -m unittest tests.security_test
"""

import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest import mock

from bson.objectid import ObjectId
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token, decode_token, verify_jwt_in_request

from server import api, db
from server.api import signed_in_before_password_change
from server.restore import restore
from server.routes import auth
from server.security import LoginThrottle, PasswordChangeThrottle, SysadminThrottle, hash_password, password_problem


class LoginThrottleTest(unittest.TestCase):
    def test_blocks_an_account_after_five_failures(self):
        throttle = LoginThrottle()
        for _ in range(LoginThrottle.MAX_PER_ACCOUNT):
            self.assertEqual(throttle.attempt("1.2.3.4", "cashier"), 0)
        self.assertGreater(throttle.attempt("1.2.3.4", "cashier"), 0)
        # Another account from the same address is still allowed.
        self.assertEqual(throttle.attempt("1.2.3.4", "admin"), 0)
        # The same account from another address is still allowed.
        self.assertEqual(throttle.attempt("5.6.7.8", "cashier"), 0)

    def test_account_names_ignore_case(self):
        throttle = LoginThrottle()
        for _ in range(LoginThrottle.MAX_PER_ACCOUNT):
            throttle.attempt("1.2.3.4", "Cashier")
        self.assertGreater(throttle.attempt("1.2.3.4", "cashier"), 0)

    def test_blocks_an_address_trying_many_accounts(self):
        throttle = LoginThrottle()
        for n in range(LoginThrottle.MAX_PER_ADDRESS):
            throttle.attempt("1.2.3.4", f"user{n}")
        self.assertGreater(throttle.attempt("1.2.3.4", "someone-new"), 0)

    def test_success_clears_the_account_count(self):
        throttle = LoginThrottle()
        for _ in range(LoginThrottle.MAX_PER_ACCOUNT - 1):
            throttle.attempt("1.2.3.4", "cashier")
        throttle.succeeded("1.2.3.4", "cashier")
        throttle.attempt("1.2.3.4", "cashier")
        self.assertEqual(throttle.attempt("1.2.3.4", "cashier"), 0)

    def test_memory_stays_bounded(self):
        throttle = LoginThrottle()
        throttle.MAX_KEYS = 50
        for n in range(500):
            throttle.attempt(f"10.0.{n // 256}.{n % 256}", "x" * 5000)
        self.assertLessEqual(len(throttle._failures), throttle.MAX_KEYS)
        self.assertTrue(all(len(key) < 300 for key in throttle._failures))

    def test_flooding_cannot_lift_a_lockout(self):
        throttle = LoginThrottle()
        throttle.MAX_KEYS = 50
        for _ in range(LoginThrottle.MAX_PER_ACCOUNT):
            throttle.attempt("1.2.3.4", "admin")
        for n in range(500):
            throttle.attempt(f"10.0.{n // 256}.{n % 256}", f"junk{n}")
        self.assertGreater(throttle.attempt("1.2.3.4", "admin"), 0)

    def test_failures_expire_after_the_window(self):
        throttle = LoginThrottle()
        start = time.monotonic()
        with mock.patch("server.security.time.monotonic", return_value=start):
            for _ in range(LoginThrottle.MAX_PER_ACCOUNT):
                throttle.attempt("1.2.3.4", "cashier")
        later = start + LoginThrottle.WINDOW_SECONDS + 1
        with mock.patch("server.security.time.monotonic", return_value=later):
            self.assertEqual(throttle.attempt("1.2.3.4", "cashier"), 0)


    def test_attempts_sent_at_once_cannot_pass_the_limit(self):
        throttle = LoginThrottle()
        with ThreadPoolExecutor(20) as pool:
            waits = list(pool.map(lambda _: throttle.attempt("1.2.3.4", "cashier"), range(100)))
        self.assertEqual(waits.count(0), LoginThrottle.MAX_PER_ACCOUNT)

    def test_right_passwords_never_block_an_address(self):
        throttle = LoginThrottle()
        for n in range(LoginThrottle.MAX_PER_ADDRESS * 2):
            self.assertEqual(throttle.attempt("1.2.3.4", f"user{n}"), 0)
            throttle.succeeded("1.2.3.4", f"user{n}")
        self.assertEqual(throttle._failures, {})


class SysadminThrottleTest(unittest.TestCase):
    def test_blocks_one_address_after_five_failures(self):
        throttle = SysadminThrottle()
        for _ in range(SysadminThrottle.MAX_PER_ADDRESS):
            self.assertEqual(throttle.attempt("1.2.3.4", "sysadmin"), 0)
        self.assertGreater(throttle.attempt("1.2.3.4", "sysadmin"), 0)
        self.assertEqual(throttle.attempt("5.6.7.8", "sysadmin"), 0)

    def test_guessing_from_many_addresses_pauses_it_for_everyone(self):
        throttle = SysadminThrottle()
        for n in range(SysadminThrottle.MAX_GLOBAL):
            throttle.attempt(f"10.0.0.{n}", "sysadmin")
        self.assertGreater(throttle.attempt("192.168.1.1", "sysadmin"), 0)

    def test_a_right_password_does_not_count_towards_the_pause(self):
        throttle = SysadminThrottle()
        for _ in range(SysadminThrottle.MAX_GLOBAL * 2):
            self.assertEqual(throttle.attempt("1.2.3.4", "sysadmin"), 0)
            throttle.succeeded("1.2.3.4", "sysadmin")

    def test_separate_from_the_staff_login(self):
        staff, sysadmin = LoginThrottle(), SysadminThrottle()
        for _ in range(SysadminThrottle.MAX_PER_ADDRESS):
            sysadmin.attempt("1.2.3.4", "sysadmin")
        staff.succeeded("1.2.3.4", "sysadmin")
        self.assertGreater(sysadmin.attempt("1.2.3.4", "sysadmin"), 0)
        self.assertEqual(staff.attempt("1.2.3.4", "cashier"), 0)


class ChangePasswordLimitTest(unittest.TestCase):
    def test_changing_address_does_not_give_endless_guesses(self):
        throttle = PasswordChangeThrottle()
        waits = [throttle.attempt(f"10.0.0.{n}", "user-1") for n in range(100)]
        self.assertEqual(waits.count(0), PasswordChangeThrottle.MAX_PER_ACCOUNT_ANYWHERE)
        self.assertEqual(throttle.attempt("10.0.0.1", "user-2"), 0)

    def test_wrong_current_passwords_are_limited(self):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "test-secret-key-long-enough-for-hs256-signing"
        JWTManager(app)
        app.register_blueprint(auth.bp)
        user = {"_id": ObjectId(), "role": "cashier", "username": "cashier1"}
        users = mock.MagicMock()
        users.find_one.return_value = {"password": hash_password("right-one-1")}
        with app.app_context():
            headers = {"Authorization": f"Bearer {create_access_token(identity=str(user['_id']))}"}

        def change(current, address="1.2.3.4"):
            body = {"currentPassword": current, "newPassword": "another-one-2"}
            return app.test_client().post("/api/auth/password", json=body, headers=headers,
                                          environ_base={"REMOTE_ADDR": address}).status_code

        with mock.patch.multiple(db, client=object(), users=users), \
                mock.patch.object(api, "current_user", return_value=user), \
                mock.patch.object(api.killswitch, "state", return_value={"on": False}), \
                mock.patch.object(auth, "password_change_throttle", PasswordChangeThrottle()):
            self.assertEqual(change("right-one-1"), 200)
            for _ in range(LoginThrottle.MAX_PER_ACCOUNT):
                self.assertEqual(change("wrong"), 400)
            self.assertEqual(change("right-one-1"), 429)
            self.assertEqual(change("right-one-1", "5.6.7.8"), 200, "the owner elsewhere is not blocked")


class RestoredAccountTest(unittest.TestCase):
    def test_a_restored_account_has_no_password(self):
        database = mock.MagicMock()
        old = datetime(2026, 1, 1, tzinfo=timezone.utc)
        restore(database, {"collections": {"users": [
            {"_id": 1, "username": "gone", "role": "cashier", "password": "x", "passwordSealed": "y",
             "passwordChangedAt": old},
            {"_id": 2, "username": "boss", "role": "sysadmin", "password": "x"},
        ]}})
        added = [op._doc for call in database["users"].bulk_write.call_args_list for op in call.args[0]]
        self.assertEqual([a["username"] for a in added], ["gone"])
        self.assertNotIn("password", added[0])
        self.assertNotIn("passwordSealed", added[0])
        self.assertGreater(added[0]["passwordChangedAt"], old)


class UserCacheTest(unittest.TestCase):
    def test_a_deleted_account_is_noticed_within_seconds(self):
        self.assertLessEqual(api.USER_CACHE_SECONDS, 2)


class PasswordChangeSignsOutTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config["JWT_SECRET_KEY"] = "test-secret-key-long-enough-for-hs256-signing"
        JWTManager(self.app)
        with self.app.app_context():
            self.token = create_access_token(identity="user-1")
            self.issued = datetime.fromtimestamp(decode_token(self.token)["iat"], timezone.utc)

    def _check(self, user):
        with self.app.test_request_context(headers={"Authorization": f"Bearer {self.token}"}):
            verify_jwt_in_request()
            return signed_in_before_password_change(user)

    def test_token_from_before_the_change_is_refused(self):
        self.assertTrue(self._check({"passwordChangedAt": self.issued + timedelta(minutes=5)}))

    def test_token_issued_after_the_change_is_kept(self):
        self.assertFalse(self._check({"passwordChangedAt": self.issued - timedelta(minutes=5)}))

    def test_token_issued_in_the_same_second_is_kept(self):
        self.assertFalse(self._check({"passwordChangedAt": self.issued + timedelta(milliseconds=400)}))

    def test_stored_time_without_a_zone_is_read_as_utc(self):
        naive = (self.issued + timedelta(minutes=5)).replace(tzinfo=None)
        self.assertTrue(self._check({"passwordChangedAt": naive}))

    def test_account_never_changed_is_kept(self):
        self.assertFalse(self._check({}))


class PasswordRulesTest(unittest.TestCase):
    def test_short_numeric_and_common_passwords_are_refused(self):
        for password in ("123456", "short", "12345678", "aaaaaaaa", "Password123", "admin2026", "Biryani@123", None):
            with self.subTest(password):
                self.assertIsNotNone(password_problem(password))

    def test_an_ordinary_password_is_accepted(self):
        self.assertIsNone(password_problem("rice-lamp-42"))

    def test_only_numbers_is_accepted_unless_easy(self):
        for number in ("407193", "40714071", "111111", "11111111"):
            self.assertIsNone(password_problem(number), number)
        for number in ("123456", "12345678", "87654321", "12345600", "40719"):
            with self.subTest(number):
                self.assertIsNotNone(password_problem(number))

    def test_staff_and_the_sys_admin_have_opposite_number_rules(self):
        for role in ("admin", "cashier"):
            self.assertIsNone(password_problem("123456", role), role)
            self.assertIsNotNone(password_problem("111111", role), role)
        self.assertIsNotNone(password_problem("123456", "sysadmin"))
        self.assertIsNone(password_problem("111111", "sysadmin"))


if __name__ == "__main__":
    unittest.main()
