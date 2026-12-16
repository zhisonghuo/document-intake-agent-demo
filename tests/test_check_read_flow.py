"""Tests for tools/check_read_flow.py: the check itself must be able to fail."""
from tools.check_read_flow import compare, expected

ROW = {"docType": "price_list", "containsPrices": "true", "targetLibrary": "Pricing", "missing": "currency", "unclear": ""}
GOOD = {"ok": True, "docType": "price_list", "containsPrices": True, "targetLibrary": "Pricing", "missing": ["currency"], "unclear": [],
        "dateErrors": [], "fields": {"supplier": {"value": "A", "state": "found", "lookupId": 3}}}


def test_a_right_result_has_no_differences():
    assert compare(expected(ROW), GOOD) == []


def test_every_difference_is_reported():
    assert len(compare(expected(ROW), {**GOOD, "targetLibrary": "Contracts", "missing": []})) == 2
    assert compare(expected(ROW), {"ok": False, "error": "read_failed"})


def test_a_found_supplier_must_point_to_the_list():
    assert compare(expected(ROW), {**GOOD, "fields": {"supplier": {"value": "A", "state": "found", "lookupId": None}}})
    assert compare(expected(ROW), {**GOOD, "fields": {"supplier": {"value": "A", "state": "unclear", "lookupId": 3}}})
