"""Proof: a flow can lock a file in Intake, fill in its details and move it to Pricing without losing anything.

Uses a temporary flow and a copy of one test document; both are removed afterwards.
Usage: python tools/proof_move.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import signin  # noqa: E402
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

NAME = "PROOF-move.pdf"
READ = 1073741826  # SharePoint's "Read" permission level
JSON_HEADERS = {"Accept": "application/json;odata=nometadata", "Content-Type": "application/json;odata=nometadata"}
DETAILS = {"DISupplierId": 1, "DIDocDate": "2026-11-02T00:00:00Z", "DIEffective": "2027-01-01T00:00:00Z", "DIEnd": "2027-06-30T00:00:00Z",
           "DICurrency": "USD", "DIConfidential": "Confidential", "DIStatus": "Filed"}


def sharepoint(site: str, method: str, uri: str, after: str = "", body: dict | None = None, **headers: str) -> dict:
    parameters = {"dataset": site, "parameters/method": method, "parameters/uri": uri, "parameters/headers": {**JSON_HEADERS, **headers}}
    if body is not None:
        parameters["parameters/body"] = json.dumps(body)
    return connector("shared_sharepointonline", "HttpRequest", parameters, {after: ["Succeeded"]} if after else {})


def as_stored(value: object) -> object:
    """SharePoint returns date-only columns without the closing Z."""
    return value.removesuffix("Z") if isinstance(value, str) else value


def main() -> int:
    dv = Dataverse()
    site = dv.settings["SITE_URL"].rstrip("/")
    folder, host = urlparse(site).path, "https://" + urlparse(site).netloc
    http = requests.Session()
    http.headers.update({"Authorization": "Bearer " + signin.token("sharepoint"), "Accept": "application/json;odata=nometadata"})

    def web(method: str, path: str, **more) -> dict:
        reply = http.request(method, f"{site}/_api/web/{path}", timeout=120, **more)
        reply.raise_for_status()
        return reply.json() if reply.content else {}

    people = {who: web("POST", f"ensureuser('{dv.settings[key]}')") for who, key in (("uploader", "UPLOADER_UPN"), ("pricing group member", "REVIEWER_UPN"))}

    def can_open(item: str) -> dict[str, bool]:
        answer = {}
        for who, person in people.items():
            rights = web("GET", f"{item}/getusereffectivepermissions(@u)", params={"@u": f"'{person['LoginName']}'"})
            answer[who] = bool(int(rights["Low"]) & 1)
        return answer

    price_list = next(c["StringId"] for c in web("GET", "lists/getbytitle('Intake')/contenttypes?$select=Name,StringId")["value"] if c["Name"] == "Price list")
    content = (ROOT / "test-set" / "PL-014.pdf").read_bytes()
    added = web("POST", f"GetFolderByServerRelativeUrl('{folder}/Intake')/Files/add(url='{NAME}',overwrite=true)", data=content)
    file = f"GetFileById('{added['UniqueId']}')"
    uri = f"_api/web/{file}/ListItemAllFields"
    try:
        actions = {
            "Lock": sharepoint(site, "POST", f"{uri}/breakroleinheritance(copyRoleAssignments=false,clearSubscopes=true)"),
            "Let_uploader_read": sharepoint(site, "POST", f"{uri}/roleassignments/addroleassignment(principalid={people['uploader']['Id']},roledefid={READ})", "Lock"),
            "Fill_in": sharepoint(site, "POST", uri, "Let_uploader_read", {"ContentTypeId": price_list, **DETAILS}, **{"X-HTTP-Method": "MERGE", "IF-MATCH": "*"}),
        }
        with TemporaryFlow(dv, "TEMP - Proof move, part 1", BUTTON, actions) as temporary:
            report(temporary.run())
        locked = can_open(f"{file}/ListItemAllFields")
        before = web("GET", f"{file}/ListItemAllFields")
        actions = {
            "Move": sharepoint(site, "POST", "_api/SP.MoveCopyUtil.MoveFileByPath()", "", {
                "srcPath": {"DecodedUrl": f"{host}{folder}/Intake/{NAME}"}, "destPath": {"DecodedUrl": f"{host}{folder}/Pricing/{NAME}"},
                "overwrite": False, "options": {"KeepBoth": False, "ShouldBypassSharedLocks": True, "RetainEditorAndModifiedOnMove": True}}),
            "Reset_permissions": sharepoint(site, "POST", f"{uri}/resetroleinheritance()", "Move"),
            "Read_back": sharepoint(site, "GET", f"_api/web/{file}?$expand=ListItemAllFields,ListItemAllFields/ContentType&$select=*,ListItemAllFields/*,ListItemAllFields/ContentType/Name,ListItemAllFields/HasUniqueRoleAssignments", "Reset_permissions"),
        }
        with TemporaryFlow(dv, "TEMP - Proof move, part 2", BUTTON, actions) as temporary:
            report(steps := temporary.run())
        back = steps["Read_back"]["outputs"]["body"]
        item = back["ListItemAllFields"]
        checks = {
            "the lock left only the uploader": locked == {"uploader": True, "pricing group member": False},
            "same file ID after the move": back["UniqueId"] == added["UniqueId"],
            "now in Pricing": back["ServerRelativeUrl"] == f"{folder}/Pricing/{NAME}",
            "still a Price list": item["ContentType"]["Name"] == "Price list",
            "file itself unchanged": http.get(f"{site}/_api/web/{file}/$value", timeout=120).content == content,
            "library permissions again": item["HasUniqueRoleAssignments"] is False,
            "uploader refused, pricing group member can open it": can_open(f"{file}/ListItemAllFields") == {"uploader": False, "pricing group member": True},
            **{f"{name} written": as_stored(before.get(name)) == as_stored(value) for name, value in DETAILS.items()},
            **{f"{name} same after the move": item.get(name) == before.get(name) for name in DETAILS},
        }
        for name, ok in checks.items():
            print(f"{'ok   ' if ok else 'WRONG'} {name}")
        for name, value in DETAILS.items():
            if as_stored(item.get(name)) != as_stored(value):
                print(f"      {name}: {item.get(name)!r}, expected {value!r}")
        return 0 if all(checks.values()) else 1
    finally:
        web("POST", f"{file}/recycle()")


BUTTON = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}


def report(steps: dict[str, dict]) -> None:
    for name, step in steps.items():
        print(f"      {name}: {step['status']} ({step['seconds']:.0f} s)")
        if step["status"] != "Succeeded":
            raise SystemExit(json.dumps(step["outputs"])[:900])


if __name__ == "__main__":
    raise SystemExit(main())
