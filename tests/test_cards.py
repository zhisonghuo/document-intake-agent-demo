"""The two cards as Power Automate really drew them (cards/rendered/, made by tools/render_cards.py)."""
import json

import pytest

from tools import render_cards

CARDS = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(render_cards.RENDERED.glob("*.json"))}
RULES = json.loads((render_cards.ROOT / "setup" / "requirements.json").read_text(encoding="utf-8"))
FIELDS = {"contract": ["supplier", "documentDate", "effectiveDate", "endDate"],
          "price_list": ["supplier", "documentDate", "effectiveDate", "endDate", "currency"],
          "technical_sheet": ["supplier", "stockNumber", "documentDate", "revision"]}


UPLOADER = [n for n in CARDS if not n.startswith("reviewer-")]
REVIEWER = [n for n in CARDS if n.startswith("reviewer-")]


def details(card):
    """Every detail on the card: an input, or text when only the document can show it."""
    return {i["id"].removesuffix("_shown"): i for e in card["body"] if e["type"] == "Container" for i in e["items"]}


def inputs(card):
    return {n: i for n, i in details(card).items() if i["type"].startswith("Input.")}


def rules(sample, **what):
    return {r["field"] for r in RULES if r["docType"] == sample["docType"] and r["check"] == "Field present" and r["mandatory"] and r["active"] and all(r[k] == v for k, v in what.items())}


def texts(card):
    return [e["text"] for e in card["body"] if e["type"] == "TextBlock" and e.get("isVisible", True)]


def buttons(card):
    return {b["id"]: b for b in card["actions"]}


def test_the_rendered_cards_are_up_to_date():
    assert (render_cards.RENDERED / "fingerprint.txt").read_text().strip() == render_cards.fingerprint(), "run: python tools/render_cards.py"
    assert set(CARDS) == {name for _, made in render_cards.cards(render_cards.deploy_flow.load("intake-new-document")) for name in made}


@pytest.fixture(params=UPLOADER, ids=str)
def case(request):
    return render_cards.samples()[request.param], CARDS[request.param]


def test_card_json_valid_for_each_type(case):
    sample, card = case
    assert card["type"] == "AdaptiveCard" and "@" not in json.dumps(card).replace("{{", "")
    assert list(details(card)) == FIELDS[sample["docType"]]
    assert len(json.dumps(card)) < 28_000  # Teams refuses bigger cards
    assert "Uploaded {{DATE(2026-12-16T06:33:00Z, SHORT)}} {{TIME(2026-12-16T06:33:00Z)}}" in texts(card)
    assert "Please answer by {{DATE(2026-12-19T06:33:00Z, SHORT)}} {{TIME(2026-12-19T06:33:00Z)}}." in texts(card)


def test_mandatory_inputs_required(case):
    sample, card = case
    assert {n for n, i in inputs(card).items() if i["isRequired"]} == rules(sample, canSupply=True)
    assert all(i["errorMessage"] for i in inputs(card).values())


def test_change_type_and_leave_skip_validation(case):
    sample, card = case
    other = set(FIELDS) - {sample["docType"]}
    send = "review" if sample["needsReview"] else "approve"
    assert set(buttons(card)) == {send, "leave"} | other
    assert "associatedInputs" not in buttons(card)[send]
    assert all(b["associatedInputs"] == "none" for n, b in buttons(card).items() if n != send)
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
    assert details(CARDS["contract-wrong-dates"])["endDate"]["text"] == "**End date (please check, it must be after the effective date)**: 2026-01-31"
    assert details(CARDS["technical-sheet-without-revision"])["revision"]["text"] == "**Revision (not found in the document)**"


def test_text_from_a_document_cannot_become_a_link():
    supplier = inputs(CARDS["price-list-unknown-supplier"])["supplier"]
    assert supplier["label"] == "Supplier (please check, the document says: Brightwell (Fix)(http://example.invalid) & Sons)" and supplier["value"] == ""
    assert CARDS["technical-sheet"]["body"][0]["text"] == "Sample (1) & more.pdf"
    assert supplier["choices"] == [{"title": "Brightwell Fixings", "value": "1"}, {"title": "Corran Timber Mills", "value": "2"}]


def test_send_to_reviewer_replaces_approve(case):
    sample, card = case
    titles = {b["title"] for b in card["actions"]}
    assert ("Send to reviewer" in titles, "Approve and file" in titles) == (sample["needsReview"], not sample["needsReview"])
    why = [t for t in texts(card) if t.startswith("A reviewer has to decide")]
    assert bool(why) == sample["needsReview"]


def test_document_only_fields_not_editable(case):
    sample, card = case
    assert set(details(card)) - set(inputs(card)) == rules(sample, canSupply=False)


def test_the_uploader_sees_why():
    assert "A reviewer has to decide, because the document itself does not show this: signed by both parties (not met)." in texts(CARDS["contract-one-signature"])


@pytest.fixture(params=REVIEWER, ids=str)
def review(request):
    return CARDS[request.param]


def test_the_reviewer_gets_rule_result_and_quote():
    card = CARDS["reviewer-contract-one-signature"]
    rule = next(e for e in card["body"] if e["type"] == "Container")["items"]
    assert [r["text"] for r in rule] == ['**signed by both parties**: not met. In the document: "Date signed: (see)(http://example.invalid)"']
    assert "Uploaded by Sample Person. A contract for **Contracts**." in texts(card)
    facts = next(e for e in card["body"] if e["type"] == "FactSet")["facts"]
    assert {"title": "Supplier", "value": "Pellworth Coatings"} in facts and {"title": "Document date", "value": "not in the document"} in facts


def test_accept_requires_comment(review):
    comment = next(e for e in review["body"] if e.get("id") == "comment")
    assert comment["isRequired"] and comment["errorMessage"]
    assert "associatedInputs" not in buttons(review)["accept"] and buttons(review)["accept"]["data"] == {"action": "accept"}


def test_reject_requires_reason(review):
    assert "associatedInputs" not in buttons(review)["reject"] and buttons(review)["reject"]["data"] == {"action": "reject"}
    assert set(buttons(review)) == {"accept", "reject"}


def test_the_reminder_is_the_same_card_with_a_new_deadline():
    card, reminder = CARDS["reviewer-contract-one-signature"], CARDS["reviewer-contract-one-signature-reminder"]
    assert texts(reminder)[0] == "Reminder: please decide about this document"
    assert texts(reminder)[-1] != texts(card)[-1] and "2026-12-22" in texts(reminder)[-1]
    assert texts(reminder)[1:-1] == texts(card)[1:-1] and reminder["actions"] == card["actions"]
