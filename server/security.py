"""Password hashing and verification, the sys admin's viewable copy of each
password, and the sign-in attempt limit."""

import logging
import threading
import time

import bcrypt
from cryptography.fernet import Fernet, InvalidToken

from server.config import config
from server.roles import ADMIN, CASHIER
from server.timeutil import utc_now

logger = logging.getLogger(__name__)


# bcrypt truncates at 72 bytes; reject longer input rather than silently
# accepting a password whose tail is ignored.
MAX_PASSWORD_BYTES = 72
MIN_PASSWORD_LENGTH = 6
# Tried first by anyone guessing. Compared in lower case, digits at the end ignored.
COMMON_PASSWORDS = {"password", "passw0rd", "p@ssword", "qwerty", "qwertyuiop", "welcome", "admin", "administrator",
                    "cashier", "biryani", "maayabiryani", "maaya", "iloveyou", "letmein", "abcdefgh"}


def _easy_number(number: str, role: str | None) -> bool:
    """Which numbers are refused, as the owner chose: for admins and
    cashiers one digit repeated (111111), for the sys admin a run (123456)."""
    if role in (ADMIN, CASHIER):
        return len(set(number)) == 1
    return any(run in number for run in ("123456", "654321", "234567", "765432", "345678", "876543", "456789", "987654"))


def password_problem(password, role: str | None = None) -> str | None:
    """Why ``password`` cannot be a new password for an account with ``role``,
    or None if it can."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return f"Password must be at most {MAX_PASSWORD_BYTES} bytes"
    if password.isdigit():
        return "This number is too easy to guess" if _easy_number(password, role) else None
    if len(set(password)) < 4 or password.lower().rstrip("0123456789@!#") in COMMON_PASSWORDS:
        return "This password is too easy to guess"
    return None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password, hashed) -> bool:
    if not password or not hashed:
        return False
    try:
        stored = hashed if isinstance(hashed, bytes) else str(hashed).encode("utf-8")
        supplied = str(password).encode("utf-8")[:MAX_PASSWORD_BYTES]
        return bcrypt.checkpw(supplied, stored)
    except (ValueError, TypeError) as exc:
        logger.warning("Password verification failed: %s", exc)
        return False


# Checked when the account does not exist, so that answer takes as long as a
# wrong password does and its timing does not tell which emails have accounts.
_NO_ACCOUNT_HASH = "$2b$12$" + "." * 21 + "u" + "." * 31


def verify_account(password, user: dict | None) -> bool:
    """Whether ``password`` is ``user``'s; always one bcrypt check of work."""
    stored = (user or {}).get("password")
    matches = verify_password(password, stored or _NO_ACCOUNT_HASH)
    return bool(stored) and matches


def _vault() -> Fernet | None:
    """The lock for viewable passwords, or None when PASSWORD_VIEW_KEY is
    missing or not a valid key."""
    if not config.PASSWORD_VIEW_KEY:
        return None
    try:
        return Fernet(config.PASSWORD_VIEW_KEY.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        logger.error("PASSWORD_VIEW_KEY is not a valid key; passwords will not be viewable.")
        return None


def can_view_passwords() -> bool:
    return _vault() is not None


def seal_password(password: str) -> str | None:
    """The password locked with PASSWORD_VIEW_KEY (None without a key)."""
    vault = _vault()
    return vault.encrypt(password.encode("utf-8")).decode("ascii") if vault else None


def open_password(sealed) -> str | None:
    """A sealed password back as text; None if missing or sealed with
    another key."""
    vault = _vault()
    if not vault or not isinstance(sealed, str):
        return None
    try:
        return vault.decrypt(sealed.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def password_fields(password: str) -> dict:
    """Everything stored when a password is set: the bcrypt hash that sign-in
    checks, when it changed (older sign-ins end), and the sys admin's
    viewable copy."""
    return {
        "password": hash_password(password),
        "passwordChangedAt": utc_now(),
        "passwordSealed": seal_password(password),
    }


class LoginThrottle:
    """Slow down password guessing: after too many failed sign-ins from one
    address, further attempts are refused for a while.

    Counted per address *and* per address + account, so one shop's shared
    connection is not locked out by a single mistyped account. Kept in
    memory: on a host that runs several copies of the API each copy counts
    on its own, which still caps guessing well below what bcrypt alone allows.
    """

    WINDOW_SECONDS = 15 * 60
    MAX_PER_ACCOUNT = 5
    MAX_PER_ADDRESS = 20
    # Memory bound: account names are cut to this length, and the table holds
    # about MAX_KEYS entries: expired ones are swept first, then the oldest
    # entries that are *not* locked out. A lockout still in its window is never
    # dropped to make room, so flooding the table cannot lift one.
    MAX_ACCOUNT_CHARS = 254
    MAX_KEYS = 10_000

    def __init__(self):
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _limits(self, address: str, account: str) -> list[tuple[str, int]]:
        return [
            (f"addr:{address}", self.MAX_PER_ADDRESS),
            (f"acct:{address}:{account[:self.MAX_ACCOUNT_CHARS].lower()}", self.MAX_PER_ACCOUNT),
        ]

    def _recent(self, key: str, now: float) -> list[float]:
        stamps = [t for t in self._failures.get(key, []) if now - t < self.WINDOW_SECONDS]
        if stamps:
            self._failures[key] = stamps
        else:
            self._failures.pop(key, None)
        return stamps

    def attempt(self, address: str, account: str) -> int:
        """Count an attempt, or refuse it: the seconds until another one is
        allowed, 0 when this one may go ahead.

        It is counted here, before the password is checked and in one step, so
        many attempts sent at the same moment cannot all pass the limit.
        ``succeeded`` takes it back when the password was right.
        """
        now = time.monotonic()
        wait = 0.0
        with self._lock:
            limits = self._limits(address, account)
            for key, limit in limits:
                stamps = self._recent(key, now)
                if len(stamps) >= limit:
                    wait = max(wait, stamps[-limit] + self.WINDOW_SECONDS - now)
            if wait > 0:
                return int(wait) + 1
            for key, _ in limits:
                self._failures[key] = [*self._failures.get(key, []), now]
            if len(self._failures) > self.MAX_KEYS:
                self._shrink(now)
        return 0

    def _limit_for(self, key: str) -> int:
        return self.MAX_PER_ADDRESS if key.startswith("addr:") else self.MAX_PER_ACCOUNT

    def _shrink(self, now: float) -> None:
        """Drop expired entries; if still over MAX_KEYS, drop the oldest
        entries that are not locked out (locked ones always stay)."""
        for key in list(self._failures):
            self._recent(key, now)
        excess = len(self._failures) - self.MAX_KEYS
        if excess > 0:
            unlocked = [k for k, stamps in self._failures.items() if len(stamps) < self._limit_for(k)]
            for key in sorted(unlocked, key=lambda k: self._failures[k][-1])[:excess]:
                del self._failures[key]

    def succeeded(self, address: str, account: str) -> None:
        """A correct password takes its attempt back, and clears that
        account's count from this address."""
        limits = self._limits(address, account)
        with self._lock:
            for key, _ in limits:
                self._failures[key] = self._failures.get(key, [])[:-1]
                if not self._failures[key]:
                    del self._failures[key]
            self._failures.pop(self._cleared_by_success(limits), None)

    @staticmethod
    def _cleared_by_success(limits: list[tuple[str, int]]) -> str:
        return limits[1][0]


class SysadminThrottle(LoginThrottle):
    """The sys admin link's own attempt limit, apart from the staff login.

    Its sign-in is a password alone, so besides a per-address limit it has a
    site-wide one: after MAX_GLOBAL wrong passwords from anywhere within the
    window, sys admin sign-in pauses for everyone. Guessing spread over many
    addresses is stopped too; staff sign-in is not affected.
    """

    MAX_PER_ADDRESS = 5
    MAX_GLOBAL = 25

    def _limits(self, address: str, account: str) -> list[tuple[str, int]]:
        return [
            (f"addr:{address}", self.MAX_PER_ADDRESS),
            ("all", self.MAX_GLOBAL),
        ]

    def _limit_for(self, key: str) -> int:
        return self.MAX_GLOBAL if key == "all" else self.MAX_PER_ADDRESS

    @staticmethod
    def _cleared_by_success(limits: list[tuple[str, int]]) -> str:
        """The address's count; the site-wide one runs out on its own."""
        return limits[0][0]


class PasswordChangeThrottle(LoginThrottle):
    """Wrong current passwords when a signed-in user changes theirs: the usual
    limits, plus one per account over all addresses, so moving between
    addresses does not give endless guesses. It is higher, so one stolen
    sign-in at one address cannot use it up and block the owner."""

    MAX_PER_ACCOUNT_ANYWHERE = 25

    def _limits(self, address: str, account: str) -> list[tuple[str, int]]:
        return [*super()._limits(address, account), (f"all:{account}", self.MAX_PER_ACCOUNT_ANYWHERE)]

    def _limit_for(self, key: str) -> int:
        return self.MAX_PER_ACCOUNT_ANYWHERE if key.startswith("all:") else super()._limit_for(key)


login_throttle = LoginThrottle()
sysadmin_throttle = SysadminThrottle()
password_change_throttle = PasswordChangeThrottle()
