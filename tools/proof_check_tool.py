"""Proof: the agent's check tool reads a file with the asker's own SharePoint access, inside the time limit.

  python tools/proof_check_tool.py make      two flows, the agent's tool and two test files; then publish
  python tools/proof_check_tool.py runs      the last runs of the check flow, with times
  python tools/proof_check_tool.py remove    take all of it away again, and publish

Ask in Teams, as a pricing group member and as somebody else: "Check the document PROOF-102.pdf".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup import agent_setup  # noqa: E402
from tools import signin  # noqa: E402
from tools.dataverse import Dataverse, azure_token  # noqa: E402
from tools.flowrun import connector, definition  # noqa: E402

READ, CHECK = "PROOF - Read", "PROOF - Check document"
TOOL = f"{agent_setup.SCHEMA}.action.ProofCheckDocument"
FILES = {"Pricing/PROOF-102.pdf": "CT-102.pdf", "Contracts/PROOF-103.pdf": "CT-103.pdf"}
TOOL_COMPONENT = 9
NO = "I can't find a document with that name that you can open."
TOOL_YAML = """kind: TaskDialog
modelDisplayName: Check a document
modelDescription: Opens a supplier document by its file name and tells what it is. Use it whenever the person asks about a document and gives a file name.
inputs:
  - kind: AutomaticTaskInput
    propertyName: text
    name: File name
    description: The file name with its extension, for example CT-101.pdf

outputs:
  - propertyName: result

action:
  kind: InvokeFlowTaskAction
  flowId: {flow}

outputMode: All
"""


def text_input(title: str) -> dict:
    return {"type": "object", "required": ["text"], "properties": {"text": {
        "type": "string", "title": title, "x-ms-dynamically-added": True, "x-ms-content-hint": "TEXT", "description": title}}}


def answer(kind: str, value: str, after: dict) -> dict:
    return {"type": "Response", "kind": kind, "runAfter": after, "inputs": {"statusCode": 200, "body": {"result": value}, "schema": {
        "type": "object", "properties": {"result": {"type": "string", "title": "result", "x-ms-dynamically-added": True}}}}}


def read_flow(model: str) -> str:
    """The shared part: gets the content, never opens a file itself, runs on the builder's connection."""
    return definition({"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": text_input("File content, base64")}}}, {
        "Run_prompt": connector("shared_commondataserviceforapps", "aibuilderpredict_customprompt", {
            "recordId": model, "item/requestv2/document/base64Encoded": "@dataUriToBinary(concat('data:application/pdf;base64,', triggerBody()?['text']))"}),
        "Answer": answer("PowerApp", "@{outputs('Run_prompt')?['body/responsev2/predictionOutput/text']}", {"Run_prompt": ["Succeeded"]})})


def check_flow(site: str, read_id: str) -> str:
    """What the agent calls: opens the file as the person who asks, then passes the content on."""
    def get(library: str, after: dict) -> dict:
        step = connector("shared_sharepointonline", "GetFileContentByPath", {
            "dataset": site, "path": f"@concat('/{library}/', trim(triggerBody()?['text']))", "inferContentType": True}, after)
        step["inputs"]["retryPolicy"] = {"type": "none"}
        return step
    body = json.loads(definition({"manual": {"type": "Request", "kind": "Skills", "inputs": {"schema": text_input("File name")}}}, {
        "Open_in_Contracts": get("Contracts", {}),
        "Open_in_Pricing": get("Pricing", {"Open_in_Contracts": ["Failed"]}),
        "Opened": {"type": "If", "runAfter": {"Open_in_Pricing": ["Succeeded", "Failed", "Skipped"]},
                   "expression": {"or": [{"equals": ["@actions('Open_in_Contracts')?['status']", "Succeeded"]}, {"equals": ["@actions('Open_in_Pricing')?['status']", "Succeeded"]}]},
                   "actions": {
                       "Read": {"type": "Workflow", "runAfter": {}, "inputs": {"host": {"workflowReferenceName": read_id}, "body": {
                           "text": "@{if(equals(actions('Open_in_Contracts')?['status'], 'Succeeded'), base64(body('Open_in_Contracts')), base64(body('Open_in_Pricing')))}"}}},
                       "Found": answer("Skills", "@{concat('Opened and read ', trim(triggerBody()?['text']), '. Document type: ', json(body('Read')?['result'])?['docType'], '. Supplier: ', json(body('Read')?['result'])?['fields']?['supplier']?['value'])}", {"Read": ["Succeeded"]})},
                   "else": {"actions": {"Not_found": answer("Skills", NO, {})}}}}))
    body["properties"]["connectionReferences"]["shared_sharepointonline"]["runtimeSource"] = "invoker"  # "Provided by run-only user"
    return json.dumps(body)


def web(dv: Dataverse, method: str, path: str, **more) -> requests.Response:
    return requests.request(method, f"{dv.settings['SITE_URL'].rstrip('/')}/_api/web/{path}", timeout=120, headers={
        "Authorization": "Bearer " + signin.token("sharepoint"), "Accept": "application/json;odata=nometadata"}, **more)


def flows(dv: Dataverse) -> dict[str, str]:
    return {row["name"]: row["workflowid"] for row in dv.find("workflows", "workflowid,name", f"category eq 5 and type eq 1 and startswith(name,'PROOF - ')")}


def tools_found(dv: Dataverse) -> list[dict]:
    return dv.find("botcomponents", "botcomponentid", f"schemaname eq '{TOOL}'")


def save_flow(dv: Dataverse, name: str, body: str) -> str:
    if flow := flows(dv).get(name):
        dv.call("PATCH", f"workflows({flow})", {"statecode": 0, "statuscode": 1})
        dv.call("PATCH", f"workflows({flow})", {"clientdata": body})
    else:
        flow = dv.call("POST", "workflows", {"name": name, "category": 5, "type": 1, "primaryentity": "none", "clientdata": body})["_entity"].split("(")[-1].rstrip(")")
    dv.call("PATCH", f"workflows({flow})", {"statecode": 1, "statuscode": 2})
    print(f"on       {name}")
    return flow


def make(dv: Dataverse) -> None:
    folder = urlparse(dv.settings["SITE_URL"]).path.rstrip("/")
    for target, source in FILES.items():
        library, name = target.split("/")
        web(dv, "POST", f"GetFolderByServerRelativeUrl('{folder}/{library}')/Files/add(url='{name}',overwrite=true)", data=(ROOT / "test-set" / source).read_bytes()).raise_for_status()
        print(f"uploaded {target}")
    model = dv.find("msdyn_aimodels", "msdyn_aimodelid", "msdyn_name eq 'DI Read document'")[0]["msdyn_aimodelid"]
    check = save_flow(dv, CHECK, check_flow(dv.settings["SITE_URL"], save_flow(dv, READ, read_flow(model))))
    bot = agent_setup.find(dv)["botid"]
    component = {"name": "Check a document (proof)", "data": TOOL_YAML.format(flow=check)}
    if rows := tools_found(dv):
        dv.call("PATCH", f"botcomponents({rows[0]['botcomponentid']})", component)
    else:
        dv.call("POST", "botcomponents", {**component, "schemaname": TOOL, "componenttype": TOOL_COMPONENT, "language": 1033, "parentbotid@odata.bind": f"/bots({bot})"})
    tool = tools_found(dv)[0]["botcomponentid"]
    if not dv.call("GET", f"botcomponents({tool})/botcomponent_workflow?$select=name")["value"]:  # without this link the agent says FlowNotFound
        dv.call("POST", f"botcomponents({tool})/botcomponent_workflow/$ref", {"@odata.id": f"{dv.base}workflows({check})"})
    print("saved    the agent's tool")
    agent_setup.publish(dv)


def remove(dv: Dataverse) -> None:
    for row in tools_found(dv):
        dv.call("DELETE", f"botcomponents({row['botcomponentid']})")
    for name in (CHECK, READ):
        if flow := flows(dv).get(name):
            dv.call("PATCH", f"workflows({flow})", {"statecode": 0, "statuscode": 1})
            dv.call("DELETE", f"workflows({flow})")
    folder = urlparse(dv.settings["SITE_URL"]).path.rstrip("/")
    for target in FILES:
        web(dv, "POST", f"GetFileByServerRelativeUrl('{folder}/{target}')/recycle()")
    agent_setup.publish(dv)
    print(f"left: flows {list(flows(dv))}, tools {len(tools_found(dv))}")


def runs(dv: Dataverse) -> None:
    http = requests.Session()
    http.headers["Authorization"] = "Bearer " + azure_token("https://service.flow.microsoft.com/", dv.settings)
    base = f"https://api.flow.microsoft.com/providers/Microsoft.ProcessSimple/environments/{dv.settings['ENVIRONMENT_ID']}/flows/{flows(dv)[CHECK]}/runs"
    for run in http.get(base, params={"api-version": "2016-11-01", "$top": 10}, timeout=60).json()["value"]:
        about = run["properties"]
        steps = http.get(f"{base}/{run['name']}/actions", params={"api-version": "2016-11-01"}, timeout=60).json()["value"]
        print(about["startTime"][:19], (about.get("endTime") or "running")[11:19], about["status"], {s["name"]: s["properties"]["status"] for s in steps})


if __name__ == "__main__":
    {"make": make, "remove": remove, "runs": runs}[sys.argv[1]](Dataverse())
