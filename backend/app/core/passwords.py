"""Password hashing and the password rules (Phase 10B2b).

Hashes use Python's built-in scrypt, so no extra dependency is needed. The stored form is
``scrypt$N$r$p$salt$hash`` (salt and hash in unpadded URL-safe base64). The cost parameters
travel with the hash, so they can be raised later and an old hash is upgraded at the next login.
"""

import base64
import binascii
import hashlib
import hmac
import secrets
import unicodedata
from functools import lru_cache

# OWASP's minimum scrypt setting that uses 32 MiB: N = 2**15, r = 8, p = 3.
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 3
_SALT_BYTES = 16
_KEY_BYTES = 32

# A hash read from the database is not trusted blindly: absurd parameters could be used to make
# the server burn memory and time, so anything above these limits is simply "not a match".
_MAX_N = 2**20
_MAX_R = 32
_MAX_P = 16

MIN_LENGTH = 12
MAX_LENGTH = 128

# Passwords of 12 or more characters that appear in every guessing list. Compared in lower case.
COMMON_PASSWORDS = frozenset(
    {
        "password1234",
        "password12345",
        "password123456",
        "passw0rd1234",
        "p@ssw0rd1234",
        "123456789012",
        "1234567890123",
        "12345678901234",
        "111111111111",
        "000000000000",
        "qwertyuiop12",
        "qwertyuiopas",
        "qwertyuiop123",
        "qwerty123456",
        "abcdefghijkl",
        "abcd12345678",
        "iloveyou1234",
        "iloveyou12345",
        "letmein12345",
        "letmein123456",
        "welcome12345",
        "welcome123456",
        "administrator",
        "admin12345678",
        "adminadmin12",
        "changemenow1",
        "changeme1234",
        "feedform1234",
        "feedform12345",
        "feedformmalawi",
        "feedform@123",
        "malawi123456",
        "malawimalawi",
        "poultry12345",
        "broilerfeed1",
        "monkey123456",
        "dragon123456",
        "football1234",
        "sunshine1234",
        "trustno1trustno1",
    }
)


class PasswordPolicyError(ValueError):
    """The password is refused; the message says why in words a person can act on."""


def _normalise(password: str) -> bytes:
    # NFKC so that the same typed password gives the same hash on every keyboard and device.
    return unicodedata.normalize("NFKC", password).encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _derive(password: bytes, salt: bytes, n: int, r: int, p: int) -> bytes:
    # maxmem: scrypt needs 128 * N * r bytes (plus p * r * 128); leave generous headroom.
    maxmem = 128 * n * r + 128 * p * r + 2 * 1024 * 1024
    return hashlib.scrypt(password, salt=salt, n=n, r=r, p=p, maxmem=maxmem, dklen=_KEY_BYTES)


def hash_password(password: str) -> str:
    """Hash a password with a fresh random salt and the current cost parameters."""
    salt = secrets.token_bytes(_SALT_BYTES)
    key = _derive(_normalise(password), salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(key)}"


def _parse(stored: str) -> tuple[int, int, int, bytes, bytes] | None:
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return None
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt, key = _unb64(parts[4]), _unb64(parts[5])
    except (ValueError, binascii.Error):
        return None
    valid_cost = 2 <= n <= _MAX_N and n & (n - 1) == 0 and 1 <= r <= _MAX_R and 1 <= p <= _MAX_P
    if not valid_cost or not salt or not key:
        return None
    return n, r, p, salt, key


def verify_password(password: str, stored: str) -> bool:
    """True when the password matches the stored hash. A malformed hash never matches."""
    parsed = _parse(stored)
    if parsed is None:
        return False
    n, r, p, salt, key = parsed
    candidate = _derive(_normalise(password), salt, n, r, p)
    # The comparison is made on the key length of the stored hash so an old format still works.
    if len(key) != len(candidate):
        return False
    return hmac.compare_digest(candidate, key)


def needs_rehash(stored: str) -> bool:
    """True when the hash was made with weaker parameters than today's (upgrade at login)."""
    parsed = _parse(stored)
    if parsed is None:
        return True
    n, r, p, _salt, key = parsed
    return (n, r, p) != (SCRYPT_N, SCRYPT_R, SCRYPT_P) or len(key) != _KEY_BYTES


@lru_cache
def _dummy_hash() -> str:
    return hash_password(secrets.token_urlsafe(16))


def waste_time_like_a_login() -> None:
    """Do the same work as a real check, for a name that does not exist.

    Without this, an unknown name would be answered much faster than a wrong password, which
    tells a stranger which names exist.
    """
    verify_password("x", _dummy_hash())


def check_new_password(password: str, *, username: str) -> None:
    """Raise PasswordPolicyError unless the password is acceptable for this account.

    Rules (docs/AUTHENTICATION.md): 12 to 128 characters, not the username, not on the short
    list of very common passwords. There are deliberately no "one capital, one symbol" rules.
    """
    length = len(password)
    if length < MIN_LENGTH:
        raise PasswordPolicyError(f"Password must be at least {MIN_LENGTH} characters long")
    if length > MAX_LENGTH:
        raise PasswordPolicyError(f"Password must be at most {MAX_LENGTH} characters long")
    folded = unicodedata.normalize("NFKC", password).casefold()
    if folded == username.casefold():
        raise PasswordPolicyError("Password must not be the same as the username")
    if folded in COMMON_PASSWORDS:
        raise PasswordPolicyError("Password is too common; choose a longer, less usual one")
