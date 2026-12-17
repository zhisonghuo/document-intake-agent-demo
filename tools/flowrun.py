"""Create, start, read and delete cloud flows, for checks that only work from inside a flow."""
from __future__ import annotations

import json
import time
from datetime import datetime

import requests

from tools.dataverse import Dataverse, azure_token

API = "/providers/Microsoft.PowerApps/apis/"
REFERENCES = {"shared_sharepointonline": "zhisong_disharepoint", "shared_sharepointonline_asker": "zhisong_disharepointasker", "shared_teams": "zhisong_diteams",
              "shared_office365": "zhisong_dioutlook", "shared_commondataserviceforapps": "zhisong_didataverse"}
END_STATES = ("Succeeded", "Failed", "Cancelled", "TimedOut")


def connector(api: str, operation: str, parameters: dict, after: dict | None = None, **extra) -> dict:
    return {"type": "OpenApiConnection", "runAfter": after or {}, "inputs": {
        "host": {"apiId": API + api, "connectionName": api, "operationId": operation},
        "parameters": parameters, "authentication": "@parameters('$authentication')"}, **extra}


def definition(trigger: dict, actions: dict) -> str:
    used = {a["inputs"]["host"]["connectionName"] for a in actions.values() if a["type"].startswith("OpenApiConnection")}
    return json.dumps({"schemaVersion": "1.0.0.0", "properties": {
        "connectionReferences": {api: {"runtimeSource": "embedded", "connection": {"connectionReferenceLogicalName": REFERENCES[api]}, "api": {"name": api}} for api in sorted(used)},
        "definition": {"$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#", "contentVersion": "1.0.0.0",
                       "parameters": {"$authentication": {"defaultValue": {}, "type": "SecureObject"}, "$connections": {"defaultValue": {}, "type": "Object"}},
                       "triggers": trigger, "actions": actions}}})


class TemporaryFlow:
    """A flow that exists only inside a `with` block. It is created outside the demo's solution."""

    def __init__(self, dv: Dataverse, name: str, trigger: dict, actions: dict):
        self.dv, self.name, self.body = dv, name, definition(trigger, actions)
        self.http = requests.Session()
        self.http.headers["Authorization"] = "Bearer " + azure_token("https://service.flow.microsoft.com/", dv.settings)

    def __enter__(self) -> "TemporaryFlow":
        made = self.dv.call("POST", "workflows", {"name": self.name, "category": 5, "type": 1, "primaryentity": "none", "clientdata": self.body})
        self.id = made["_entity"].split("(")[-1].rstrip(")")
        self.base = f"https://api.flow.microsoft.com/providers/Microsoft.ProcessSimple/environments/{self.dv.settings['ENVIRONMENT_ID']}/flows/{self.id}"
        try:
            self.dv.call("PATCH", f"workflows({self.id})", {"statecode": 1, "statuscode": 2})
        except Exception:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_) -> None:
        try:
            self.dv.call("PATCH", f"workflows({self.id})", {"statecode": 0, "statuscode": 1})
        except Exception:  # a flow that couldn't be switched on can't always be switched off either
            pass
        self.dv.call("DELETE", f"workflows({self.id})")

    def _get(self, path: str) -> dict:
        reply = self.http.get(f"{self.base}/{path}", params={"api-version": "2016-11-01"}, timeout=60)
        reply.raise_for_status()
        return reply.json()

    def run(self, timeout: int = 600) -> dict[str, dict]:
        """Start the flow (it takes no input), wait for the end, and return every action's status, seconds, outputs and error."""
        for wait in (5, 10, 20, 0):  # a new flow needs a moment before it can be started
            reply = self.http.post(f"{self.base}/triggers/manual/run", params={"api-version": "2016-11-01"}, json={}, timeout=60)
            if reply.ok:
                break
            if not wait or reply.status_code not in (404, 429, 502, 503):
                raise RuntimeError(f"start -> {reply.status_code}: {reply.text[:500]}")
            time.sleep(wait)
        end = time.time() + timeout
        while not (runs := self._get("runs")["value"]) or runs[0]["properties"]["status"] not in END_STATES:
            if time.time() > end:
                raise TimeoutError("the run did not end in time")
            time.sleep(5)
        run = runs[0]["name"]  # the flow is new, so this is its only run
        steps, page = {}, self._get(f"runs/{run}/actions")
        while True:
            for action in page["value"]:
                step = action["properties"]
                link = (step.get("outputsLink") or {}).get("uri")
                outputs = read_outputs(requests.get(link, timeout=60)) if link else {}
                steps[action["name"]] = {"status": step["status"], "seconds": _seconds(step), "outputs": outputs, "error": (step.get("error") or {}).get("message", "")}
            if not page.get("nextLink"):
                return steps
            page = self.http.get(page["nextLink"], timeout=60).json()


def read_outputs(reply: requests.Response) -> dict:
    """A failed action can leave plain text instead of JSON."""
    try:
        return reply.json()
    except requests.JSONDecodeError:
        return {"text": reply.text}


def _seconds(step: dict) -> float:
    start, end = (datetime.fromisoformat(step[k][:19]) for k in ("startTime", "endTime"))
    return (end - start).total_seconds()
