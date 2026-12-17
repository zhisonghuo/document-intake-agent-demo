"""Create or update the Copilot Studio agent from agent/ (instructions, tools and topics), then publish it.

  python setup/agent_setup.py            create or update, and publish
  python setup/agent_setup.py --verify   only show the agent

It is an agent of the standard type (template default-*): the newer Microsoft Copilot type can't send the
first message in Teams. Deploy the flows of the tools first (tools/deploy_flow.py). Adding the Teams channel, sharing and installing are done in the portal.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import deploy_flow  # noqa: E402
from tools.dataverse import Dataverse  # noqa: E402

NAME = "Document Intake Agent"
SCHEMA = "zhisong_DocumentIntakeAgent"
TOOLS, TOPICS = ROOT / "agent" / "tools", ROOT / "agent" / "topics"
INSTRUCTIONS_COMPONENT, TOOL_COMPONENT, TOPIC_COMPONENT = 15, 9, 9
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


def tool_schema(file: Path) -> str:
    return f"{SCHEMA}.action.{file.stem.title().replace('-', '')}"


def save_tool(dv: Dataverse, file: Path, bot: str) -> None:
    text = file.read_text(encoding="utf-8")
    name = re.search(r"^modelDisplayName: (.+)$", text, re.M)[1]
    flow = deploy_flow.flow_id(dv, re.search(r"\{\{flow:([^{}]+)\}\}", text)[1])
    component, schema = {"name": name, "data": deploy_flow.fill(text, dv, False)}, tool_schema(file)
    if not dv.find("botcomponents", "botcomponentid", f"schemaname eq '{schema}'"):
        dv.call("POST", "botcomponents", {**component, "schemaname": schema, "componenttype": TOOL_COMPONENT, "language": 1033,
                                          "parentbotid@odata.bind": f"/bots({bot})"}, solution=True)
    tool = dv.find("botcomponents", "botcomponentid", f"schemaname eq '{schema}'")[0]["botcomponentid"]
    dv.call("PATCH", f"botcomponents({tool})", component, solution=True)
    if not dv.call("GET", f"botcomponents({tool})/botcomponent_workflow?$select=name")["value"]:  # without this link the agent says FlowNotFound
        dv.call("POST", f"botcomponents({tool})/botcomponent_workflow/$ref", {"@odata.id": f"{dv.base}workflows({flow})"})
    print(f"saved    tool {name}")


def topic_schema(file: Path) -> str:
    return f"{SCHEMA}.topic.{file.stem.title().replace('-', '')}"


def save_topic(dv: Dataverse, file: Path, bot: str) -> None:
    name, schema = file.stem.replace("-", " ").capitalize(), topic_schema(file)
    component = {"name": name, "data": file.read_text(encoding="utf-8")}
    if rows := dv.find("botcomponents", "botcomponentid", f"schemaname eq '{schema}'"):
        dv.call("PATCH", f"botcomponents({rows[0]['botcomponentid']})", component, solution=True)
    else:
        dv.call("POST", "botcomponents", {**component, "schemaname": schema, "componenttype": TOPIC_COMPONENT, "language": 1033,
                                          "parentbotid@odata.bind": f"/bots({bot})"}, solution=True)
    print(f"saved    topic {name}")


def publish_errors(before: dict, after: dict) -> list[str]:
    """What Copilot Studio says is wrong, when a publish ended since `before` and failed."""
    last = [json.loads(b.get("synchronizationstatus") or "{}").get("lastFinishedPublishOperation") or {} for b in (before, after)]
    if last[0].get("operationEnd") == last[1].get("operationEnd") or last[1].get("status") != "Failed":
        return []
    found = [e.get("errorMessage", "") for part in last[1].get("diagnosticDetails", []) for e in part.get("diagnosticList", [])]
    return list(dict.fromkeys(found)) or ["no reason given"]


def publish(dv: Dataverse) -> dict:
    """Changes reach people in Teams only after this. After a failed publish they keep the version before."""
    bot = find(dv)

    def ready(now: dict) -> bool:
        if errors := publish_errors(bot, now):
            raise SystemExit("not published, the version before stays live:\n  " + "\n  ".join(errors))
        return bool(now.get("publishedon")) and now["publishedon"] != bot.get("publishedon")
    dv.call("POST", f"bots({bot['botid']})/Microsoft.Dynamics.CRM.PvaPublish", {})
    return wait_until(dv, "publish", ready)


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
        for file in sorted(TOOLS.glob("*.yaml")):
            save_tool(dv, file, bot["botid"])
        for file in sorted(TOPICS.glob("*.yaml")):
            save_topic(dv, file, bot["botid"])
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
