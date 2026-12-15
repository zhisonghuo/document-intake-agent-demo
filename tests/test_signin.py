"""Tests for tools/signin.py: only the expected account in the expected tenant may be used."""
import pytest

from tools.signin import WrongAccount, confirm_account, forget_access_tokens

CLAIMS = {"tid": "tenant-1", "preferred_username": "Admin" + "@" + "demo.example"}


def test_expected_account_is_accepted_whatever_the_case():
    assert confirm_account(CLAIMS, "tenant-1", "admin" + "@" + "demo.example") is None


def test_other_tenant_is_refused():
    with pytest.raises(WrongAccount):
        confirm_account(CLAIMS, "tenant-2", "admin" + "@" + "demo.example")


def test_other_account_is_refused():
    with pytest.raises(WrongAccount):
        confirm_account(CLAIMS, "tenant-1", "someone" + "@" + "demo.example")


def test_missing_details_are_refused():
    with pytest.raises(WrongAccount):
        confirm_account({}, "tenant-1", "admin" + "@" + "demo.example")


class FakeCache:
    """Stands in for the saved sign-in: one access token and the long-lived refresh token."""

    def __init__(self):
        self.entries = {"AccessToken": [{"id": "first"}], "RefreshToken": [{"id": "keep"}]}

    def search(self, kind):
        return iter(list(self.entries[kind]))

    def remove_at(self, entry):
        self.entries["AccessToken"].remove(entry)


def test_first_access_token_is_dropped_but_the_sign_in_is_kept():
    """The token issued while permissions are being approved can lack them: never reuse it."""
    cache = FakeCache()
    forget_access_tokens(cache)
    assert cache.entries == {"AccessToken": [], "RefreshToken": [{"id": "keep"}]}
