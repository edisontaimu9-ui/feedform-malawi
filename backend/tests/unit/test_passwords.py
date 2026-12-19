"""Phase 10B2b: password hashing and the password rules."""

import time

import pytest

from app.core import passwords
from app.core.passwords import (
    MAX_LENGTH,
    MIN_LENGTH,
    SCRYPT_N,
    SCRYPT_P,
    SCRYPT_R,
    PasswordPolicyError,
    check_new_password,
    hash_password,
    needs_rehash,
    verify_password,
)

# Read at import time, before the autouse fixture makes hashing cheap for the other tests.
REAL_N = SCRYPT_N


def test_the_production_cost_meets_the_owasp_minimum() -> None:
    # N=2**15, r=8, p=3 is one of OWASP's equivalent minimum scrypt settings (32 MiB of memory).
    assert (REAL_N, SCRYPT_R, SCRYPT_P) == (2**15, 8, 3)


def test_a_real_hash_with_the_production_cost(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(passwords, "SCRYPT_N", REAL_N)
    started = time.perf_counter()
    stored = hash_password("a long enough password")
    assert stored.startswith(f"scrypt${REAL_N}$8$3$")
    assert verify_password("a long enough password", stored)
    assert not verify_password("another long password", stored)
    assert not needs_rehash(stored)
    assert time.perf_counter() - started < 5


def test_the_stored_form_holds_the_parameters_and_no_password() -> None:
    stored = hash_password("correct horse battery")
    kind, n, r, p, salt, key = stored.split("$")
    assert (kind, int(n), int(r), int(p)) == ("scrypt", passwords.SCRYPT_N, 8, 3)
    assert "correct" not in stored and "=" not in salt + key
    assert len(stored) < 255  # fits the column


def test_each_hash_has_its_own_salt() -> None:
    assert hash_password("same password here") != hash_password("same password here")


def test_verify_accepts_the_right_password_only() -> None:
    stored = hash_password("correct horse battery")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("correct horse batterY", stored)
    assert not verify_password("", stored)


def test_the_same_text_typed_two_ways_is_the_same_password() -> None:
    # Full-width letters and the plain ones are one password after NFKC normalisation.
    stored = hash_password("ｐassword-for-amina")
    assert verify_password("password-for-amina", stored)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not a hash",
        "scrypt$16$8$3$abc",  # too few parts
        "bcrypt$16$8$3$YWJj$YWJj",  # another scheme
        "scrypt$x$8$3$YWJj$YWJj",  # not a number
        "scrypt$16$8$3$!!!$YWJj",  # not base64
        "scrypt$15$8$3$YWJj$YWJj",  # N not a power of two
        "scrypt$1$8$3$YWJj$YWJj",  # N too small
        "scrypt$16$0$3$YWJj$YWJj",  # r too small
        "scrypt$16$8$0$YWJj$YWJj",  # p too small
        "scrypt$16$8$3$$YWJj",  # empty salt
        "scrypt$16$8$3$YWJj$",  # empty key
        f"scrypt${2**21}$8$3$YWJj$YWJj",  # N so large it could exhaust memory
        "scrypt$16$999$3$YWJj$YWJj",  # r so large it could exhaust memory
        "scrypt$16$8$999$YWJj$YWJj",  # p so large it could exhaust time
    ],
)
def test_a_malformed_or_dangerous_stored_hash_never_matches(bad: str) -> None:
    assert not verify_password("correct horse battery", bad)
    assert needs_rehash(bad)


@pytest.mark.parametrize(
    "dangerous",
    [
        f"scrypt${2**21}$8$3$YWJj$YWJj",
        "scrypt$16$999$3$YWJj$YWJj",
        "scrypt$16$8$999$YWJj$YWJj",
    ],
)
def test_a_dangerous_hash_is_refused_before_any_work_is_done(
    dangerous: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_run(*args: object) -> bytes:
        raise AssertionError("scrypt was run with parameters taken from the database")

    monkeypatch.setattr(passwords, "_derive", must_not_run)
    assert not verify_password("correct horse battery", dangerous)


def test_a_key_of_the_wrong_length_does_not_match() -> None:
    kind, n, r, p, salt, _key = hash_password("correct horse battery").split("$")
    short = "$".join([kind, n, r, p, salt, "YWJj"])
    assert not verify_password("correct horse battery", short)
    assert needs_rehash(short)


def test_a_hash_made_with_other_parameters_still_verifies_and_is_flagged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(passwords, "SCRYPT_N", 2**5)
    old = hash_password("correct horse battery")
    monkeypatch.setattr(passwords, "SCRYPT_N", 2**6)
    assert verify_password("correct horse battery", old)
    assert needs_rehash(old)
    assert not needs_rehash(hash_password("correct horse battery"))


def test_the_dummy_check_runs_and_is_reused() -> None:
    passwords.waste_time_like_a_login()
    assert passwords._dummy_hash() is passwords._dummy_hash()


# --- the rules ----------------------------------------------------------------------------------


def test_a_good_password_is_accepted() -> None:
    check_new_password("correct horse battery", username="amina")
    check_new_password("x" * MIN_LENGTH, username="amina")
    check_new_password("x" * MAX_LENGTH, username="amina")


@pytest.mark.parametrize("password", ["", "short", "x" * (MIN_LENGTH - 1)])
def test_a_short_password_is_refused(password: str) -> None:
    with pytest.raises(PasswordPolicyError, match="at least 12"):
        check_new_password(password, username="amina")


def test_a_very_long_password_is_refused() -> None:
    with pytest.raises(PasswordPolicyError, match="at most 128"):
        check_new_password("x" * (MAX_LENGTH + 1), username="amina")


@pytest.mark.parametrize("password", ["amina-the-nutritionist", "AMINA-THE-NUTRITIONIST"])
def test_the_username_is_refused_whatever_the_case(password: str) -> None:
    with pytest.raises(PasswordPolicyError, match="username"):
        check_new_password(password, username="Amina-The-Nutritionist")


@pytest.mark.parametrize("password", ["password1234", "PassWord1234", "ＰＡＳＳＷＯＲＤ１２３４"])
def test_a_very_common_password_is_refused(password: str) -> None:
    with pytest.raises(PasswordPolicyError, match="too common"):
        check_new_password(password, username="amina")


def test_every_listed_common_password_passes_the_length_rule() -> None:
    # The list only needs passwords the length rule would not already stop.
    assert all(len(p) >= MIN_LENGTH for p in passwords.COMMON_PASSWORDS)
    assert all(p == p.casefold() for p in passwords.COMMON_PASSWORDS)


def test_there_are_no_composition_rules() -> None:
    check_new_password("alllowercaseletters", username="amina")
    check_new_password("1234567890987654", username="amina")
