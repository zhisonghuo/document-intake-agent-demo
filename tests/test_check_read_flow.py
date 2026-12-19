"""Tests for tools/check_read_flow.py: the check itself must be able to fail."""
from tools.check_read_flow import compare, expected

RULES = [{"check": "Field present", "result": "not_met", "quote": ""}, {"check": "AI", "result": "met", "quote": "Prices held until 30 June 2027."}]
ROW = {"case": "T2", "docType": "price_list", "containsPrices": "true", "targetLibrary": "Pricing", "missing": "currency", "unclear": "", "aiRule": "met", "review": ""}
GOOD = {"ok": True, "docType": "price_list", "containsPrices": True, "targetLibrary": "Pricing", "missing": ["currency"], "unclear": [],
        "dateErrors": [], "needsReview": False, "rules": RULES, "fields": {"supplier": {"value": "A", "state": "found", "lookupId": 3}}}


def test_a_right_result_has_no_differences():
    assert compare(expected(ROW), GOOD) == []


def test_every_difference_is_reported():
    assert len(compare(expected(ROW), {**GOOD, "targetLibrary": "Contracts", "missing": []})) == 2
    assert compare(expected(ROW), {"ok": False, "error": "read_failed"})


def test_a_found_supplier_must_point_to_the_list():
    assert compare(expected(ROW), {**GOOD, "fields": {"supplier": {"value": "A", "state": "found", "lookupId": None}}})
    assert compare(expected(ROW), {**GOOD, "fields": {"supplier": {"value": "A", "state": "unclear", "lookupId": 3}}})


def test_the_ai_rule_and_the_reviewer():
    t9 = expected({**ROW, "docType": "contract", "aiRule": "not met", "review": "rejected"})
    assert t9["needsReview"] is True and t9["aiRule"] == ("not_met",)
    t10 = expected({**ROW, "review": "accepted"})
    assert t10["needsReview"] is True and t10["aiRule"] == ("met",)
    assert expected({**ROW, "docType": "none", "aiRule": ""})["aiRule"] is None
    assert compare(expected(ROW), {**GOOD, "needsReview": True})
    assert compare(expected(ROW), {**GOOD, "rules": [{**RULES[1], "result": "unclear"}]})
    assert compare(expected(ROW), {**GOOD, "rules": []})


def test_a_quote_must_be_in_the_document():
    assert compare(expected(ROW), GOOD, "Prices  held until\n30 June 2027. Payment") == []
    assert compare(expected(ROW), GOOD, "Prices held until 31 July 2027.")
    assert compare(expected(ROW), {**GOOD, "rules": [{**RULES[1], "quote": ""}]})
