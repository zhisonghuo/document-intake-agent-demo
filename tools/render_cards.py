"""Let Power Automate itself draw the uploader's card for sample documents, and keep the results in cards/rendered/.

The steps that build the card are taken from flows/intake-new-document.json; the steps before them are replaced by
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
STEPS = ("Shown_fields", "Mandatory_rules", "Mandatory_fields", "Supplier_choices", "All_inputs", "Shown_inputs", "All_buttons", "Shown_buttons", "Card")
BUTTON = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
NAMES = ("supplier", "stockNumber", "documentDate", "effectiveDate", "endDate", "currency", "revision")


def found(**values: str) -> dict:
    fields = {n: {"value": values.get(n, ""), "state": "found" if values.get(n) else "missing"} for n in NAMES}
    fields["supplier"]["lookupId"] = 1 if values.get("supplier") else None
    return fields


def samples() -> dict[str, dict]:
    """Case -> what Intake - Read returned, and the type a person chose before."""
    prices = found(supplier="Brightwell Fixings", documentDate="2026-11-16", effectiveDate="2027-01-01", endDate="2027-12-31")
    unknown = found(supplier="x", documentDate="2027-02-22", effectiveDate="2027-04-01", currency="USD")
    unknown["supplier"] = {"value": "Brightwell [Fix](http://example.invalid) & Sons", "state": "unclear", "lookupId": None}
    contract = found(supplier="Corran Timber Mills", effectiveDate="2027-02-01", endDate="2026-01-31", currency="USD")
    contract["documentDate"] = {"value": "", "state": "unclear"}
    sheet = found(supplier="Norvane Castors", stockNumber="NC-7540", documentDate="2026-09-14", revision="C")
    return {
        "price-list-without-currency": {"docType": "price_list", "containsPrices": True, "targetLibrary": "Pricing", "fields": prices, "dateErrors": [], "chosen": ""},
        "price-list-unknown-supplier": {"docType": "price_list", "containsPrices": True, "targetLibrary": "Pricing", "fields": unknown, "dateErrors": [], "chosen": ""},
        "contract-wrong-dates": {"docType": "contract", "containsPrices": False, "targetLibrary": "Contracts", "fields": contract, "dateErrors": ["endDate"], "chosen": "contract"},
        "price-list-said-by-a-person": {"docType": "price_list", "containsPrices": False, "targetLibrary": "Pricing", "fields": found(supplier="Norvane Castors"), "dateErrors": [], "chosen": "price_list"},
        "technical-sheet": {"docType": "technical_sheet", "containsPrices": False, "targetLibrary": "Technical sheets", "fields": sheet, "dateErrors": [], "chosen": ""},
    }


def find(actions: dict, name: str) -> dict | None:
    for key, action in actions.items():
        if key == name:
            return action
        inner = [action.get("actions", {}), action.get("else", {}).get("actions", {}), *(c["actions"] for c in action.get("cases", {}).values())]
        for branch in inner:
            if hit := find(branch, name):
                return hit
    return None


def steps_for(sample: dict, flow: dict) -> dict:
    """The flow's own steps, with sample data in place of everything they build on."""
    rules = json.loads((ROOT / "setup" / "requirements.json").read_text(encoding="utf-8"))
    given = {
        "Result": {k: v for k, v in sample.items() if k != "chosen"},
        "Times": {"name": "Sample [1] & more.pdf", "link": "https://example.invalid/Intake/Sample.pdf", "uploaded": "2026-12-16T06:33:00Z", "deadline": "2026-12-19T06:33:00Z"},
        "Requirements": {"body": {"value": [{"ReqDocType": {"Value": r["docType"]}, "ReqCheck": {"Value": r["check"]}, "ReqField": {"Value": r["field"]}} for r in rules if r["active"] and r["mandatory"]]}},
        "Suppliers": {"body": {"value": [{"ID": 1, "Title": "Brightwell Fixings"}, {"ID": 2, "Title": "Corran Timber Mills"}]}},
    }
    actions = {name: {"type": "Compose", "runAfter": {}, "inputs": value} for name, value in given.items()}
    for name in STEPS:
        step = json.loads(json.dumps(find(flow["flow"]["properties"]["definition"]["actions"], name)))
        step.pop("runtimeConfiguration", None)
        step["runAfter"] = {**{n: ["Succeeded"] for n in given}, **{n: s for n, s in step["runAfter"].items() if n in STEPS}}
        actions[name] = step
    text = json.dumps(actions).replace("variables('Type_chosen')", f"'{sample['chosen']}'")
    return json.loads(text.replace("outputs('Requirements')?['body/value']", "outputs('Requirements')?['body']?['value']").replace("outputs('Suppliers')?['body/value']", "outputs('Suppliers')?['body']?['value']"))


def fingerprint() -> str:
    """Changes whenever the card, its steps or the rules change."""
    flow = deploy_flow.load("intake-new-document")
    return hashlib.sha256(json.dumps([steps_for(s, flow) for s in samples().values()], sort_keys=True).encode()).hexdigest()


def main() -> int:
    dv, flow = Dataverse(), deploy_flow.load("intake-new-document")
    RENDERED.mkdir(exist_ok=True)
    for name, sample in samples().items():
        with TemporaryFlow(dv, "TEMP - Render card", BUTTON, steps_for(sample, flow)) as temporary:
            steps = temporary.run()
        card = steps["Card"]
        if card["status"] != "Succeeded":
            print(f"WRONG {name}:", *(f"{n}: {step['error']}" for n, step in steps.items() if step["status"] == "Failed"), sep="\n  ")
            return 1
        (RENDERED / f"{name}.json").write_text(json.dumps(card["outputs"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"ok    {name}")
    (RENDERED / "fingerprint.txt").write_text(fingerprint() + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
