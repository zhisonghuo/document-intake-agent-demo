"""The uploader's card as Power Automate really drew it (cards/rendered/, made by tools/render_cards.py)."""
import json

import pytest

from tools import render_cards

CARDS = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(render_cards.RENDERED.glob("*.json"))}
RULES = json.loads((render_cards.ROOT / "setup" / "requirements.json").read_text(encoding="utf-8"))
FIELDS = {"contract": ["supplier", "documentDate", "effectiveDate", "endDate"],
          "price_list": ["supplier", "documentDate", "effectiveDate", "endDate", "currency"],
          "technical_sheet": ["supplier", "stockNumber", "documentDate", "revision"]}


def inputs(card):
    return {i["id"]: i for e in card["body"] if e["type"] == "Container" for i in e["items"]}


def buttons(card):
    return {b["id"]: b for b in card["actions"]}


def test_the_rendered_cards_are_up_to_date():
    assert (render_cards.RENDERED / "fingerprint.txt").read_text().strip() == render_cards.fingerprint(), "run: python tools/render_cards.py"
    assert set(CARDS) == set(render_cards.samples())


@pytest.fixture(params=CARDS, ids=str)
def case(request):
    return render_cards.samples()[request.param], CARDS[request.param]


def test_card_json_valid_for_each_type(case):
    sample, card = case
    assert card["type"] == "AdaptiveCard" and "@" not in json.dumps(card).replace("{{", "")
    assert list(inputs(card)) == FIELDS[sample["docType"]]
    assert len(json.dumps(card)) < 28_000  # Teams refuses bigger cards
    texts = [e["text"] for e in card["body"] if e["type"] == "TextBlock"]
    assert "Uploaded {{DATE(2026-12-16T06:33:00Z, SHORT)}} {{TIME(2026-12-16T06:33:00Z)}}" in texts
    assert "Please answer by {{DATE(2026-12-19T06:33:00Z, SHORT)}} {{TIME(2026-12-19T06:33:00Z)}}." in texts


def test_mandatory_inputs_required(case):
    sample, card = case
    mandatory = {r["field"] for r in RULES if r["docType"] == sample["docType"] and r["check"] == "Field present" and r["mandatory"] and r["active"]}
    assert {n for n, i in inputs(card).items() if i["isRequired"]} == mandatory
    assert all(i["errorMessage"] for i in inputs(card).values())


def test_change_type_and_leave_skip_validation(case):
    sample, card = case
    other = set(FIELDS) - {sample["docType"]}
    assert set(buttons(card)) == {"approve", "leave"} | other
    assert "associatedInputs" not in buttons(card)["approve"]
    assert all(b["associatedInputs"] == "none" for n, b in buttons(card).items() if n != "approve")
    assert {b["data"]["docType"] for b in card["actions"] if b["data"]["action"] == "changeType"} == other


def test_prices_tick_hidden_when_it_goes_to_pricing_anyway(case):
    sample, card = case
    pricing = sample["targetLibrary"] == "Pricing"
    assert ("(confidential)" in " ".join(e.get("text", "") for e in card["body"][:4])) == pricing
    tick = next(e for e in card["body"] if e.get("id") == "pricesTick")
    line = next(e for e in card["body"] if e.get("text", "").startswith("Contains prices"))
    assert (tick["isVisible"], line["isVisible"]) == (not pricing, sample["containsPrices"])


def test_missing_and_unclear_details_are_marked():
    assert inputs(CARDS["price-list-without-currency"])["currency"]["label"] == "Currency (not found in the document)"
    assert inputs(CARDS["price-list-without-currency"])["supplier"]["label"] == "Supplier"
    assert inputs(CARDS["contract-wrong-dates"])["documentDate"]["label"] == "Document date (please check)"
    assert inputs(CARDS["contract-wrong-dates"])["endDate"]["label"] == "End date (please check, it must be after the effective date)"


def test_text_from_a_document_cannot_become_a_link():
    supplier = inputs(CARDS["price-list-unknown-supplier"])["supplier"]
    assert supplier["label"] == "Supplier (please check, the document says: Brightwell (Fix)(http://example.invalid) & Sons)" and supplier["value"] == ""
    assert CARDS["technical-sheet"]["body"][0]["text"] == "Sample (1) & more.pdf"
    assert supplier["choices"] == [{"title": "Brightwell Fixings", "value": "1"}, {"title": "Corran Timber Mills", "value": "2"}]
