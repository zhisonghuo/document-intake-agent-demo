"""Tests for the comparison in tools/check_prompt.py."""
import copy

from tools.check_prompt import FIELDS, compare

ROW = {"docType": "price_list", "containsPrices": "true", "missing": "currency", "unclear": "", "supplier": "Brightwell Fixings", "stockNumber": "",
       "documentDate": "2026-11-16", "effectiveDate": "", "endDate": "", "currency": "", "revision": ""}
ANSWER = {"docType": "price_list", "containsPrices": True, "fields": {f: {"value": ROW[f], "state": "found" if ROW[f] else "missing"} for f in FIELDS}}


def changed(**edits):
    answer = copy.deepcopy(ANSWER)
    for path, value in edits.items():
        field, _, part = path.partition("__")
        if part:
            answer["fields"][field][part] = value
        else:
            answer[field] = value
    return answer


def test_right_answer_has_no_differences():
    assert compare(ROW, ANSWER) == []


def test_wrong_type_and_prices_are_reported():
    assert len(compare(ROW, changed(docType="contract", containsPrices=False))) == 2


def test_a_guess_is_reported():
    assert compare(ROW, changed(currency__value="USD", currency__state="found"))


def test_unclear_instead_of_missing_is_reported_for_a_field_the_demo_depends_on():
    assert compare(ROW, changed(currency__state="unclear"))


def test_unclear_instead_of_missing_is_fine_for_other_empty_fields():
    assert compare(ROW, changed(revision__state="unclear")) == []


def test_value_without_found_is_reported():
    assert compare(ROW, changed(revision__value="2"))


def test_missing_field_is_reported():
    answer = copy.deepcopy(ANSWER)
    del answer["fields"]["supplier"]
    assert compare(ROW, answer)


def test_true_as_text_is_reported():
    assert compare(ROW, changed(containsPrices="true"))
