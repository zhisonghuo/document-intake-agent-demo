"""Create or update the Copilot Studio agent from agent/instructions.md, then publish it.

  python setup/agent_setup.py            create or update, and publish
  python setup/agent_setup.py --verify   only show the agent

It is an agent of the standard type (template default-*): the newer Microsoft Copilot type can't send the
first message in Teams. Adding the Teams channel, sharing and installing are done in the portal.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402

NAME = "Document Intake Agent"
SCHEMA = "zhisong_DocumentIntakeAgent"
INSTRUCTIONS_COMPONENT = 15
MICROSOFT_LOGIN, ALWAYS = 2, 1


def component_data(instructions: str) -> str:
    """The instructions in the YAML form that Copilot Studio stores."""
    indented = "\n".join(f"  {line}".rstrip() for line in instructions.strip().splitlines())
    return f"kind: GptComponentMetadata\ndisplayName: {NAME}\ninstructions: |-\n{indented}\n"


def configuration() -> str:
    """No web search and no general knowledge: the agent may only use its instructions and tools."""
    return json.dumps({
        "$kind": "BotConfiguration", "settings": {"GenerativeActionsEnabled": True}, "isAgentConnectable": False,
        "gPTSettings": {"$kind": "GPTSettings", "defaultSchemaName": f"{SCHEMA}.gpt.default"},
        "aISettings": {"$kind": "AISettings", "useModelKnowledge": False, "isFileAnalysisEnabled": False,
                       "isSemanticSearchEnabled": False, "optInUseLatestModels": False},
        "recognizer": {"$kind": "GenerativeAIRecognizer"}})


def find(dv: Dataverse) -> dict | None:
    rows = dv.find("bots", "botid,name,schemaname,publishedon,synchronizationstatus", f"schemaname eq '{SCHEMA}'")
    return rows[0] if rows else None


def provisioned(bot: dict) -> bool:
    state = json.loads(bot.get("synchronizationstatus") or "{}").get("currentSynchronizationState") or {}
    return state.get("provisioningStatus") == "Provisioned"


def wait_until(dv: Dataverse, what: str, ready, seconds: int = 300) -> dict:
    for _ in range(seconds // 10):
        if ready(bot := find(dv)):
            print(f"{what}: done")
            return bot
        time.sleep(10)
    raise SystemExit(f"{what}: not finished after {seconds} s: {(bot.get('synchronizationstatus') or '')[:600]}")


def publish(dv: Dataverse) -> dict:
    """Changes reach people in Teams only after this."""
    bot = find(dv)
    dv.call("POST", f"bots({bot['botid']})/Microsoft.Dynamics.CRM.PvaPublish", {})
    return wait_until(dv, "publish", lambda b: b.get("publishedon") and b["publishedon"] != bot.get("publishedon"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    dv = Dataverse()
    bot = find(dv)
    if not args.verify:
        if not bot:
            dv.call("POST", "bots", {"name": NAME, "schemaname": SCHEMA, "language": 1033, "template": "default-2.1.0", "runtimeprovider": 0,
                                     "authenticationmode": MICROSOFT_LOGIN, "authenticationtrigger": ALWAYS, "configuration": configuration()}, solution=True)
            bot = find(dv)
            print(f"created  agent {NAME}")
        component = {"name": NAME, "data": component_data((ROOT / "agent" / "instructions.md").read_text(encoding="utf-8"))}
        rows = dv.find("botcomponents", "botcomponentid", f"schemaname eq '{SCHEMA}.gpt.default'")
        if rows:
            dv.call("PATCH", f"botcomponents({rows[0]['botcomponentid']})", component, solution=True)
        else:
            dv.call("POST", "botcomponents", {**component, "schemaname": f"{SCHEMA}.gpt.default", "componenttype": INSTRUCTIONS_COMPONENT,
                                              "language": 1033, "parentbotid@odata.bind": f"/bots({bot['botid']})"}, solution=True)
        print("saved    instructions")
        if not provisioned(bot):
            dv.call("POST", f"bots({bot['botid']})/Microsoft.Dynamics.CRM.PvaProvision", {})
            wait_until(dv, "provision", provisioned)
        bot = publish(dv)
    if not bot:
        print("agent not found")
        return 1
    print(f"agent: {bot['name']}, published {bot['publishedon']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
