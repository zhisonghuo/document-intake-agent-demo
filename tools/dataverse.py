"""A small Dataverse Web API client for the setup and deployment scripts.

Uses the Azure CLI sign-in in AZURE_CONFIG_DIR (from the private .env), never the default one, and
refuses every environment except the demo's.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from urllib.parse import quote

import requests

from tools import envfile

SOLUTION = "DocumentIntakeAgent"


class WrongEnvironment(Exception):
    """Connected to something other than the demo environment."""


def confirm_environment(details: dict, settings: dict[str, str]) -> None:
    same = all(str(details.get(a, "")).lower() == settings[b].lower() for a, b in (("TenantId", "TENANT_ID"), ("EnvironmentId", "ENVIRONMENT_ID")))
    if not same:
        raise WrongEnvironment("this is not the demo environment; nothing was changed")


def azure_token(resource: str, settings: dict[str, str]) -> str:
    env = dict(os.environ, AZURE_CONFIG_DIR=os.path.expanduser(settings["AZURE_CONFIG_DIR"]))
    az = shutil.which("az") or "az"
    done = subprocess.run([az, "account", "get-access-token", "--resource", resource, "--query", "accessToken", "-o", "tsv"], capture_output=True, text=True, env=env, check=True)
    return done.stdout.strip()


class Dataverse:
    def __init__(self, settings: dict[str, str] | None = None):
        self.settings = settings or envfile.read()
        url = self.settings["DATAVERSE_URL"].rstrip("/")
        self.base = url + "/api/data/v9.2/"
        self.http = requests.Session()
        self.http.headers.update({"Authorization": f"Bearer {azure_token(url, self.settings)}", "Accept": "application/json", "OData-MaxVersion": "4.0", "OData-Version": "4.0"})
        org = self.call("GET", "RetrieveCurrentOrganization(AccessType=@a)?@a=Microsoft.Dynamics.CRM.EndpointAccessType'Default'")
        confirm_environment(org["Detail"], self.settings)

    def call(self, method: str, path: str, body: dict | None = None, solution: bool = False) -> dict:
        headers = {"MSCRM.SolutionUniqueName": SOLUTION} if solution else {}
        tries = 1 if method == "POST" else 3  # a POST could create something twice; the others are safe to repeat
        for left in reversed(range(tries)):
            try:
                reply = self.http.request(method, self.base + path, json=body, headers=headers, timeout=180 if method == "POST" else 75)
            except (requests.Timeout, requests.ConnectionError):
                if not left:
                    raise
                continue
            if reply.status_code < 500 or not left:
                break
            time.sleep(5)
        gone = method == "DELETE" and reply.status_code == 404 and left < tries - 1  # an earlier try did delete it
        if not reply.ok and not gone:
            raise RuntimeError(f"{method} {path.split('?')[0]} -> {reply.status_code}: {reply.text[:600]}")
        return reply.json() if reply.content else {"_entity": reply.headers.get("OData-EntityId", "")}

    def find(self, table: str, select: str, where: str) -> list[dict]:
        rows, path = [], f"{table}?$select={select}&$filter={quote(where)}"
        while path:
            page = self.call("GET", path)
            rows += page["value"]
            path = page.get("@odata.nextLink", "").replace(self.base, "")
        return rows
