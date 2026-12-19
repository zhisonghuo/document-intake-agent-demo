"""Let Power Automate itself draw the cards of the uploader and the reviewer for sample documents, and keep the results in cards/rendered/.

The steps that build a card are taken from flows/intake-new-document.json; the steps before them are replaced by
sample data. Nothing is sent and no AI is used. Run it after every change of the card: the tests check the results.

  python tools/render_cards.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import deploy_flow  # noqa: E402
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow  # noqa: E402

RENDERED = ROOT / "cards" / "rendered"
STEPS = ("Shown_fields", "Mandatory_rules", "Mandatory_fields", "Document_only_rules", "Document_only", "Shown_items", "Review_reasons", "Supplier_choices",
         "All_inputs", "Shown_inputs", "All_buttons", "Shown_buttons", "Card")
REVIEW_STEPS = ("Shown_fields", "Rule_blocks", "Facts", "Reviewer_card", "Reminder_card")
BUTTON = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
NAMES = ("supplier", "stockNumber", "documentDate", "effectiveDate", "endDate", "currency", "revision")


def found(**values: str) -> dict:
    fields = {n: {"value": values.get(n, ""), "state": "found" if values.get(n) else "missing"} for n in NAMES}
    fields["supplier"]["lookupId"] = 1 if values.get("supplier") else None
    return fields


def rules() -> list[dict]:
    return [r for r in json.loads((ROOT / "setup" / "requirements.json").read_text(encoding="utf-8")) if r["active"]]


def with_rules(sample: dict, **judged: tuple[str, str]) -> dict:
    """Adds what Intake - Read says about the rules. An AI rule is met unless `judged` says otherwise."""
    open_rules = []
    for rule in (r for r in rules() if r["docType"] == sample["docType"]):
        state, quote = sample["fields"].get(rule["field"] or "", {}).get("state"), ""
        result = {"found": "met", "missing": "not_met", "unclear": "unclear"}.get(state, "met")
        if rule["check"] == "Date":
            result = "not_met" if rule["field"] in sample["dateErrors"] else "met"
        if rule["check"] == "AI":
            result, quote = judged.get("ai", ("met", "text"))
        if result != "met" and not rule["canSupply"]:
            open_rules.append({"title": rule["title"], "check": rule["check"], "field": rule["field"] or "", "result": result, "quote": quote})
    return {**sample, "forReviewer": open_rules, "needsReview": bool(open_rules)}


def samples() -> dict[str, dict]:
    """Case -> what Intake - Read returned, and the type a person chose before."""
    prices = found(supplier="Brightwell Fixings", documentDate="2026-11-16", effectiveDate="2027-01-01", endDate="2027-12-31")
    unknown = found(supplier="x", documentDate="2027-02-22", effectiveDate="2027-04-01", currency="USD")
    unknown["supplier"] = {"value": "Brightwell [Fix](http://example.invalid) & Sons", "state": "unclear", "lookupId": None}
    contract = found(supplier="Corran Timber Mills", effectiveDate="2027-02-01", endDate="2026-01-31", currency="USD")
    contract["documentDate"] = {"value": "", "state": "unclear"}
    sheet = found(supplier="Norvane Castors", stockNumber="NC-7540", documentDate="2026-09-14", revision="C")
    no_revision = found(supplier="Norvane Castors", stockNumber="NC-7540", documentDate="2026-09-14")
    one_signature = found(supplier="Pellworth Coatings", effectiveDate="2027-02-01", endDate="2028-01-31")
    unsigned = with_rules({"docType": "contract", "containsPrices": False, "targetLibrary": "Contracts", "fields": one_signature, "dateErrors": [], "chosen": ""},
                          ai=("not_met", "Date signed:\n[see](http://example.invalid)"))
    gap = with_rules({"docType": "technical_sheet", "containsPrices": False, "targetLibrary": "Technical sheets", "fields": no_revision, "dateErrors": [], "chosen": ""}, ai=("unclear", ""))
    return {**{n: with_rules(s) for n, s in {
        "price-list-without-currency": {"docType": "price_list", "containsPrices": True, "targetLibrary": "Pricing", "fields": prices, "dateErrors": [], "chosen": ""},
        "price-list-unknown-supplier": {"docType": "price_list", "containsPrices": True, "targetLibrary": "Pricing", "fields": unknown, "dateErrors": [], "chosen": ""},
        "contract-wrong-dates": {"docType": "contract", "containsPrices": False, "targetLibrary": "Contracts", "fields": contract, "dateErrors": ["endDate"], "chosen": "contract"},
        "price-list-said-by-a-person": {"docType": "price_list", "containsPrices": False, "targetLibrary": "Pricing", "fields": found(supplier="Norvane Castors"), "dateErrors": [], "chosen": "price_list"},
        "technical-sheet": {"docType": "technical_sheet", "containsPrices": False, "targetLibrary": "Technical sheets", "fields": sheet, "dateErrors": [], "chosen": ""},
        "technical-sheet-without-revision": {"docType": "technical_sheet", "containsPrices": False, "targetLibrary": "Technical sheets", "fields": no_revision, "dateErrors": [], "chosen": ""},
    }.items()}, "contract-one-signature": unsigned, "reviewer-contract-one-signature": unsigned, "reviewer-technical-sheet": gap}


def find(actions: dict, name: str) -> dict | None:
    for key, action in actions.items():
        if key == name:
            return action
        inner = [action.get("actions", {}), action.get("else", {}).get("actions", {}), *(c["actions"] for c in action.get("cases", {}).values())]
        for branch in inner:
            if hit := find(branch, name):
                return hit
    return None


def steps_for(sample: dict, flow: dict, names: tuple = STEPS) -> dict:
    """The flow's own steps, with sample data in place of everything they build on."""
    given = {
        "Result": {k: v for k, v in sample.items() if k != "chosen"},
        "Times": {"name": "Sample [1] & more.pdf", "link": "https://example.invalid/Intake/Sample.pdf", "uploaded": "2026-12-16T06:33:00Z", "deadline": "2026-12-19T06:33:00Z"},
        "Requirements": {"body": {"value": [{"ReqDocType": {"Value": r["docType"]}, "ReqCheck": {"Value": r["check"]}, "ReqField": {"Value": r["field"]}, "ReqCanSupply": r["canSupply"]} for r in rules() if r["mandatory"]]}},
        "Suppliers": {"body": {"value": [{"ID": 1, "Title": "Brightwell Fixings"}, {"ID": 2, "Title": "Corran Timber Mills"}]}},
        **({"Document": {"body": {"Author": {"Title": "Sample Person"}}}, "Says_it_has_prices": sample["containsPrices"],
            "Final_details": {n: f["value"] for n, f in sample["fields"].items()},
            "Review_deadline": "2026-12-19T06:33:00Z", "Reminder_deadline": "2026-12-22T06:33:00Z"} if names is REVIEW_STEPS else {}),
    }
    actions = {name: {"type": "Compose", "runAfter": {}, "inputs": value} for name, value in given.items()}
    for name in names:
        step = json.loads(json.dumps(find(flow["flow"]["properties"]["definition"]["actions"], name)))
        step.pop("runtimeConfiguration", None)
        step["runAfter"] = {**{n: ["Succeeded"] for n in given}, **{n: s for n, s in step["runAfter"].items() if n in names}}
        if names is REVIEW_STEPS and name != names[0]:
            step["runAfter"][names[names.index(name) - 1]] = ["Succeeded"]  # in the flow these steps sit in different branches
        actions[name] = step
    text = json.dumps(actions).replace("variables('Type_chosen')", f"'{sample['chosen']}'")
    return json.loads(text.replace("outputs('Requirements')?['body/value']", "outputs('Requirements')?['body']?['value']").replace("outputs('Suppliers')?['body/value']", "outputs('Suppliers')?['body']?['value']"))


def cards(flow: dict) -> list[tuple[dict, dict[str, str]]]:
    """The steps to run, and for each card the step that makes it."""
    return [(steps_for(s, flow, REVIEW_STEPS), {n: "Reviewer_card", f"{n}-reminder": "Reminder_card"}) if n.startswith("reviewer-") else (steps_for(s, flow), {n: "Card"})
            for n, s in samples().items()]


def fingerprint() -> str:
    """Changes whenever the card, its steps or the rules change."""
    flow = deploy_flow.load("intake-new-document")
    return hashlib.sha256(json.dumps([steps for steps, _ in cards(flow)], sort_keys=True).encode()).hexdigest()


def main() -> int:
    dv, flow = Dataverse(), deploy_flow.load("intake-new-document")
    RENDERED.mkdir(exist_ok=True)
    for wanted, made in cards(flow):
        with TemporaryFlow(dv, "TEMP - Render card", BUTTON, wanted) as temporary:
            steps = temporary.run()
        for name, step in made.items():
            if steps[step]["status"] != "Succeeded":
                print(f"WRONG {name}:", *(f"{n}: {s['error']}" for n, s in steps.items() if s["status"] == "Failed"), sep="\n  ")
                return 1
            (RENDERED / f"{name}.json").write_text(json.dumps(steps[step]["outputs"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(f"ok    {name}")
    (RENDERED / "fingerprint.txt").write_text(fingerprint() + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
