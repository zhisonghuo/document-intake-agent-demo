"""Feed the rule steps of "Intake - Read" with bad AI answers and check that none of them ever counts as met.

The flow's own steps run in a temporary flow, with a fixed answer in place of the AI. Uses no Copilot credits.

  python tools/check_rule_steps.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import deploy_flow  # noqa: E402
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow  # noqa: E402
from tools.render_cards import find  # noqa: E402

BUTTON = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
STEPS = ("AI_rules", "Are_there_AI_rules", "Rules", "Rules_for_a_reviewer")
SIGNED = {"ID": 5, "Title": "Contract: signed by both parties", "ReqCheck": {"Value": "AI"}, "ReqRule": "The contract is signed by both parties.", "ReqMandatory": True, "ReqCanSupply": False}
REVISION = {"ID": 12, "Title": "Technical sheet: revision", "ReqCheck": {"Value": "Field present"}, "ReqField": {"Value": "revision"}, "ReqMandatory": True, "ReqCanSupply": False}
SUPPLIER = {"ID": 1, "Title": "Contract: supplier", "ReqCheck": {"Value": "Field present"}, "ReqField": {"Value": "supplier"}, "ReqMandatory": True, "ReqCanSupply": True}
DATES = {"ID": 4, "Title": "Contract: end date", "ReqCheck": {"Value": "Date"}, "ReqField": {"Value": "endDate"}, "ReqMandatory": True, "ReqCanSupply": False}


def said(**result) -> str:
    return json.dumps({"results": [{"id": 5, **result}]})


# name: (rules, the AI's answer, missing, unclear, date errors, expected results, expected needsReview)
CASES = {
    "met with a quote": ([SIGNED], said(result="met", quote="Date signed: 1 May"), [], [], [], ["met"], False),
    "not met": ([SIGNED], said(result="not_met", quote="Date signed:"), [], [], [], ["not_met"], True),
    "met without a quote": ([SIGNED], said(result="met", quote=" "), [], [], [], ["unclear"], True),
    "met, no quote at all": ([SIGNED], said(result="met"), [], [], [], ["unclear"], True),
    "a word that does not exist": ([SIGNED], said(result="probably", quote="x"), [], [], [], ["unclear"], True),
    "answer about another rule": ([SIGNED], '{"results": [{"id": 99, "result": "met", "quote": "x"}]}', [], [], [], ["unclear"], True),
    "an ID that is not a number": ([SIGNED], '{"results": [{"id": "a\\"b", "result": "met", "quote": "x"}]}', [], [], [], ["unclear"], True),
    "no results": ([SIGNED], '{"results": []}', [], [], [], ["unclear"], True),
    "not JSON": ([SIGNED], "Sorry, I can't help with that.", [], [], [], ["unclear"], True),
    "a field only the document can show": ([REVISION], "", ["revision"], [], [], ["not_met"], True),
    "a field the uploader can supply": ([SUPPLIER], "", [], ["supplier"], [], ["unclear"], False),
    "wrong dates": ([DATES], "", [], [], ["endDate"], ["not_met"], True),
    "everything in order": ([SUPPLIER, DATES, SIGNED], said(result="met", quote="Signed"), [], [], [], ["met", "met", "met"], False),
}


def steps_for(case: tuple) -> dict:
    rules, answer, missing, unclear, errors, *_ = case
    given = {"Rules_for_this_type": {"body": rules}, "Missing": {"body": missing}, "Unclear": {"body": unclear}, "Date_errors": {"body": errors},
             "Fields": {"effectiveDate": {"value": "2027-01-01"}, "endDate": {"value": "2028-01-01"}}}
    actions = {name: {"type": "Compose", "runAfter": {}, "inputs": value} for name, value in given.items()}
    flow = deploy_flow.load("intake-read")["flow"]["properties"]["definition"]["actions"]
    for name in STEPS:
        actions[name] = json.loads(json.dumps(find(flow, name)))
        actions[name]["runAfter"].update({n: ["Succeeded"] for n in given})
    inner = actions["Are_there_AI_rules"]["actions"]
    inner["Check_requirements"] = {"type": "Compose", "runAfter": {"Rules_to_check": ["Succeeded"]}, "inputs": {"body/responsev2/predictionOutput/text": answer}}
    for step in (*actions.values(), *inner.values()):
        step.pop("runtimeConfiguration", None)
    return actions


def main() -> int:
    dv, wrong = Dataverse(), 0
    for name, case in CASES.items():
        with TemporaryFlow(dv, "TEMP - Check rule steps", BUTTON, steps_for(case)) as temporary:
            steps = temporary.run()
        rules, review = steps["Rules"]["outputs"].get("body"), steps["Rules_for_a_reviewer"]["outputs"].get("body")
        got = ([r["result"] for r in rules] if rules is not None else steps["Rules"], bool(review))
        good = got == (case[5], case[6])
        wrong += not good
        print(f"{'ok   ' if good else 'WRONG'} {name}: {got}" + ("" if good else f", expected {(case[5], case[6])}"))
    print(f"{len(CASES) - wrong} of {len(CASES)} right")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
