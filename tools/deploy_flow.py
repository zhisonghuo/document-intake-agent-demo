"""Create or update one flow of the demo in its solution, and turn it on.

  python tools/deploy_flow.py intake-read           the flow in flows/intake-read.json
  python tools/deploy_flow.py <name> --demo         cards expire after 3 minutes instead of 3 days

The files hold no IDs, only placeholders:
  {{flow:Intake - Read}}          the ID of another flow; deploy that one first, it must be on
  {{prompt:DI Read document}}     the ID of an AI prompt
  {{CARD_TIMEOUT}}                how long a card waits for an answer
  {{ANY_KEY}}                     that key from the private .env
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import REFERENCES  # noqa: E402, F401  (also used by the tests)

FOLDER = ROOT / "flows"
PLACEHOLDER = re.compile(r"\{\{([^{}]+)\}\}")


class Unfilled(Exception):
    """A placeholder has no value, so nothing was deployed."""


def flow_id(dv: Dataverse, name: str) -> str | None:
    rows = dv.find("workflows", "workflowid", f"category eq 5 and type eq 1 and name eq '{name}'")
    return rows[0]["workflowid"] if rows else None


def prompt_id(dv: Dataverse, name: str) -> str | None:
    rows = dv.find("msdyn_aimodels", "msdyn_aimodelid", f"msdyn_name eq '{name}'")
    return rows[0]["msdyn_aimodelid"] if rows else None


def fill(text: str, dv: Dataverse, demo: bool) -> str:
    values = {**dv.settings, "CARD_TIMEOUT": "PT3M" if demo else "P3D"}
    for key in set(PLACEHOLDER.findall(text)):
        kind, _, name = key.partition(":")
        value = flow_id(dv, name) if kind == "flow" else prompt_id(dv, name) if kind == "prompt" else values.get(key)
        if not value:
            raise Unfilled(f"no value for {{{{{key}}}}}; nothing was deployed")
        text = text.replace(f"{{{{{key}}}}}", value)
    return text


def deploy(dv: Dataverse, file: str, demo: bool = False) -> str:
    flow = json.loads((FOLDER / f"{file}.json").read_text(encoding="utf-8"))
    body = {"description": flow["description"], "clientdata": fill(json.dumps(flow["flow"]), dv, demo)}
    found = flow_id(dv, flow["name"])
    if found:
        dv.call("PATCH", f"workflows({found})", body, solution=True)
    else:
        made = dv.call("POST", "workflows", {**body, "name": flow["name"], "category": 5, "type": 1, "primaryentity": "none"}, solution=True)
        found = made["_entity"].split("(")[-1].rstrip(")")
    dv.call("PATCH", f"workflows({found})", {"statecode": 1, "statuscode": 2})
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", choices=sorted(f.stem for f in FOLDER.glob("*.json")))
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args(argv)
    print(f"on  {args.name}  {deploy(Dataverse(), args.name, args.demo)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
