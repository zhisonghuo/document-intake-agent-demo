"""Proof: a flow can send a card in Teams as the agent, and wait for the answer.

Usage: python tools/proof_card.py [--minutes 10] [--to UPLOADER_UPN] [--if-missing Fail|Succeed] [--stay 3]
The flow is temporary. The card stays in the person's chat with the agent.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

AGENT = "zhisong_DocumentIntakeAgent"
BUTTON = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
CARD = {
    "type": "AdaptiveCard", "version": "1.4", "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
    "body": [
        {"type": "TextBlock", "text": "Test card: a document needs your check", "weight": "Bolder", "size": "Medium", "wrap": True},
        {"type": "TextBlock", "text": "This is a test. Nothing will be filed.", "wrap": True},
        {"type": "Input.Text", "id": "stockNo", "label": "Stock number", "isRequired": True, "errorMessage": "Please enter a stock number"},
    ],
    "actions": [
        {"type": "Action.Submit", "id": "approve", "title": "Approve", "data": {"choice": "approve"}},
        {"type": "Action.Submit", "id": "otherType", "title": "It's a contract", "associatedInputs": "none", "data": {"choice": "contract"}},
    ],
}


def ask(to: str, card: dict, minutes: int, if_missing: str) -> dict:
    """The Teams action "Post adaptive card and wait for a response", sent as the agent."""
    return connector("shared_teams", "PostCardAndWaitForResponse", {
        "poster": "Power Virtual Agents", "location": "powerva",  # "Microsoft Copilot Studio agent", "Chat with agent"
        "body/body/recipient/to": to, "body/body/recipient/bot": AGENT, "body/body/recipient/installedError": if_missing,
        "body/body/recipient/activeChat": "Send", "body/body/messageBody": json.dumps(card),
        "body/body/updateMessage": "Thanks, your answer was received."}, type="OpenApiConnectionWebhook", limit={"timeout": f"PT{minutes}M"})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--minutes", type=int, default=10)
    parser.add_argument("--to", default="UPLOADER_UPN", choices=["UPLOADER_UPN", "REVIEWER_UPN"])
    parser.add_argument("--if-missing", default="Fail", choices=["Fail", "Succeed"])
    parser.add_argument("--stay", type=int, default=0, help="minutes the flow keeps running after the wait, to test a late answer")
    args = parser.parse_args()
    dv = Dataverse()
    actions = {"Ask": ask(dv.settings[args.to], CARD, args.minutes, args.if_missing),
               "Next": {"type": "Compose", "runAfter": {"Ask": ["Succeeded", "Failed", "TimedOut"]}, "inputs": "@outputs('Ask')"}}
    if args.stay:
        actions["Stay"] = {"type": "Wait", "runAfter": {"Next": ["Succeeded"]}, "inputs": {"interval": {"count": args.stay, "unit": "Minute"}}}
    with TemporaryFlow(dv, "TEMP - Proof card", BUTTON, actions) as temporary:
        print(f"card on its way, waiting up to {args.minutes} min", flush=True)
        step = temporary.run(timeout=(args.minutes + args.stay) * 60 + 180)["Ask"]
    outputs = step["outputs"]
    print(f"{step['status']} after {step['seconds']:.0f} s, code {outputs.get('statusCode')}")
    print(json.dumps(outputs.get("body", outputs), ensure_ascii=False, indent=1)[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
