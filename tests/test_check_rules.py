import pytest

from tools.check_rules import RULES, compare, wanted

TEXT = "Prices held until 30 June 2027.\r\nChanges are only valid in writing and signed by both parties. Date signed:"


def answer(**results):
    """One result per rule: name=(result, quote)."""
    ids = {r["name"]: r["id"] for r in RULES}
    return {"results": [{"id": ids[n], "result": r, "quote": q} for n, (r, q) in results.items()]}


GOOD = {"signed": ("not_met", "Date signed:"), "held": ("met", "Prices held until 30 June 2027."), "standard": ("not_met", "")}
WANT = {"signed": ("not_met",), "held": ("met",), "standard": ("not_met", "unclear")}


def test_a_right_answer():
    assert compare(WANT, answer(**GOOD), TEXT) == []


def test_line_breaks_in_the_pdf_do_not_matter():
    assert compare(WANT, answer(**{**GOOD, "held": ("met", "Prices held  until 30 June 2027. Changes are")}), TEXT) == []


@pytest.mark.parametrize("change, part", [
    ({"signed": ("met", "signed by both parties")}, "signed: met"),
    ({"held": ("met", "")}, "held: met without a quote"),
    ({"held": ("met", "Prices are held until June 2027")}, "held: the quote is not in the document"),
    ({"standard": ("no", "")}, "standard: no"),
])
def test_a_wrong_answer(change, part):
    wrong = compare(WANT, answer(**{**GOOD, **change}), TEXT)
    assert len(wrong) == 1 and part in wrong[0]


def test_a_missing_and_a_double_result():
    missing = {"results": answer(**GOOD)["results"][:2]}
    double = {"results": answer(**GOOD)["results"] + answer(**GOOD)["results"][:1]}
    assert "standard: 0 results" in compare(WANT, missing, TEXT)[0]
    assert "signed: 2 results" in compare(WANT, double, TEXT)[0]


def test_a_scan_has_no_text_so_its_quotes_are_checked_by_eye():
    assert compare(WANT, answer(**{**GOOD, "signed": ("not_met", "anything")}), "") == []


def test_a_quote_never_holds_a_price():
    text = TEXT + " Confirmat screw 11.40"
    assert "price" in compare(WANT, answer(**{**GOOD, "held": ("met", "Confirmat screw 11.40")}), text)[0]


def test_only_t9_lacks_a_signature():
    assert wanted("T3", "contract")["signed"] == ("met",) and wanted("T9", "contract")["signed"] == ("not_met",)
    assert wanted("T1", "price_list")["held"] == ("met",) and wanted("T5", "technical_sheet")["standard"] == ("met",)


def test_a_rule_of_another_type_is_never_met():
    assert "met" not in wanted("T1", "price_list")["signed"] and "met" not in wanted("T8", "none")["held"]


def test_the_rules_are_the_ones_in_the_list():
    assert [r["name"] for r in RULES] == ["signed", "held", "standard"] and all(r["text"] for r in RULES)
