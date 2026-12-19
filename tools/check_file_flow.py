"""Run "Intake - File" on real files in the Intake library and check what SharePoint then shows.

Each file is placed the way the intake flow leaves it: created by a test user, locked to that user, waiting for an answer.
"Intake - New document" is paused meanwhile, because it would start for every test file.
All test files and their log rows are removed afterwards, unless --stay is given. No AI is used, so this costs nothing.

  python tools/check_file_flow.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import deploy_flow, signin  # noqa: E402
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow  # noqa: E402

READ = 1073741826  # SharePoint's "Read" permission level
BUTTON = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
COLUMNS = {"supplier": "DISupplierId", "stockNumber": "DIStockNo", "documentDate": "DIDocDate", "effectiveDate": "DIEffective",
           "endDate": "DIEnd", "currency": "DICurrency", "revision": "DIRevision"}
FOLDERS = {"Technical sheets": "TechnicalSheets"}
PRICES = {"supplier": "Brightwell Fixings", "documentDate": "2026-11-02", "effectiveDate": "2027-01-01", "endDate": "2027-06-30", "currency": "USD"}
CONTRACT = {"supplier": "Corran Timber Mills", "documentDate": "2027-01-18", "effectiveDate": "2027-02-01", "endDate": "2029-01-31", "currency": "USD"}
SHEET = {"supplier": "Norvane Castors", "stockNumber": "NC-7540", "documentDate": "2026-09-14", "revision": "C"}


def publishable(report: dict, settings: dict[str, str]) -> str:
    """The report as JSON, with {NAME} in place of every value from the private .env."""
    text = json.dumps(report, indent=1, ensure_ascii=False)
    for name, value in sorted(settings.items(), key=lambda pair: -len(pair[1])):
        if len(value) > 5:
            text = re.sub(re.escape(value.rstrip("/")), f"{{{name}}}", text, flags=re.I)
    return text + "\n"


class SharePoint:
    def __init__(self, settings: dict[str, str]):
        self.site = settings["SITE_URL"].rstrip("/")
        self.folder = urlparse(self.site).path
        self.http = requests.Session()
        self.http.headers.update({"Authorization": "Bearer " + signin.token("sharepoint"), "Accept": "application/json;odata=nometadata",
                                  "Connection": "close"})  # a connection kept open during a long run is cut off by the server

    def call(self, method: str, path: str, **more) -> dict:
        reply = self.http.request(method, f"{self.site}/_api/web/{path}", timeout=120, **more)
        if not reply.ok:
            raise RuntimeError(f"{method} {path[:90]} -> {reply.status_code}: {reply.text[:400]}")
        return reply.json() if reply.content else {}

    def person(self, upn: str) -> dict:
        return self.call("POST", f"ensureuser('{upn}')")

    def place(self, name: str, content: bytes, owner: dict, status: str, confidential: str, library: str = "Intake") -> str:
        """Put a file in Intake as the intake flow leaves it, and return its ID."""
        path = quote(f"{self.folder}/{library}".replace("'", "''"))
        file = self.call("POST", f"GetFolderByServerRelativePath(decodedurl='{path}')/Files/AddUsingPath(decodedurl='{quote(name.replace(chr(39), chr(39) * 2))}',overwrite=false)", data=content)
        item = f"GetFileById('{file['UniqueId']}')/ListItemAllFields"
        key = json.dumps([{"Key": owner["LoginName"]}])  # SharePoint ignores a new Author without a new Editor, and doesn't say so
        values = {"Author": key, "Editor": key, "DIStatus": status, "DIConfidential": confidential}
        answer = self.call("POST", f"{item}/ValidateUpdateListItem()", json={"formValues": [{"FieldName": k, "FieldValue": v} for k, v in values.items()], "bNewDocumentUpdate": True})
        if bad := [v for v in answer["value"] if v["HasException"]]:
            raise RuntimeError(str(bad))
        if self.call("GET", f"{item}?$select=AuthorId")["AuthorId"] != owner["Id"]:
            raise RuntimeError(f"{name}: the creator was not changed")
        self.call("POST", f"{item}/breakroleinheritance(copyRoleAssignments=false,clearSubscopes=true)")
        self.call("POST", f"{item}/roleassignments/addroleassignment(principalid={owner['Id']},roledefid={READ})")
        return file["UniqueId"]

    def look(self, file_id: str) -> dict:
        back = self.call("GET", f"GetFileById('{file_id}')?$expand=ListItemAllFields,ListItemAllFields/ContentType&$select=*,ListItemAllFields/*,ListItemAllFields/ContentType/Name,ListItemAllFields/HasUniqueRoleAssignments")
        return {**back["ListItemAllFields"], "name": back["Name"], "folder": back["ServerRelativeUrl"].split("/")[3]}

    def can_open(self, file_id: str, person: dict) -> bool:
        rights = self.call("GET", f"GetFileById('{file_id}')/ListItemAllFields/getusereffectivepermissions(@u)", params={"@u": f"'{person['LoginName']}'"})
        return bool(int(rights["Low"]) & 1)

    def sees_library(self, title: str, person: dict) -> bool:
        """Any right at all: "Limited Access" is enough to open the empty library page and read the number of files."""
        rights = self.call("GET", f"lists/getbytitle('{title}')/getusereffectivepermissions(@u)", params={"@u": f"'{person['LoginName']}'"})
        return (int(rights["High"]), int(rights["Low"])) != (0, 0)

    def log(self, file_id: str) -> list[dict]:
        return self.call("GET", f"lists/getbytitle('Approval log')/items?$select=Id,Title,LogEvent,LogType,LogFinalLibrary,LogFinal,LogComment,LogRules,LogWhen,LogRun,LogActor/EMail,LogActor/Name&$expand=LogActor&$filter=LogDocId eq '{file_id}'")["value"]


class Check:
    def __init__(self):
        self.lines: list[tuple[bool, str]] = []

    def __call__(self, what: str, got, want) -> None:
        good = got == want
        self.lines.append((good, what if good else f"{what}: {got!r}, expected {want!r}"))
        print(f"{'ok   ' if good else 'WRONG'} {self.lines[-1][1]}", flush=True)


def call(child: str, file_id: str, kind: str, prices: str, details: dict, person: str, role: str, accepted: str = "", comment: str = "", open_rules: str = "") -> dict:
    fields = {k: v if isinstance(v, dict) else {"value": v} for k, v in details.items()}
    values = (file_id, kind, prices, json.dumps(fields), person, role, accepted, comment, open_rules)
    return {"type": "Workflow", "runAfter": {}, "inputs": {"host": {"workflowReferenceName": child}, "body": {f"text_{n}" if n else "text": v for n, v in enumerate(values)}}}


def run(dv: Dataverse, calls: dict[str, dict]) -> dict[str, dict]:
    with TemporaryFlow(dv, "TEMP - Check Intake File", BUTTON, calls) as temporary:
        steps = temporary.run()
    answers = {n: s["outputs"].get("body") or {"outcome": s["status"], "message": json.dumps(s["outputs"])[:300]} for n, s in steps.items()}
    for name, answer in answers.items():
        print(f"      {name}: {answer.get('outcome')} ({steps[name]['seconds']:.0f} s)  {answer.get('message')}")
    return answers


def main() -> int:
    with deploy_flow.paused(Dataverse(), "Intake - New document"):
        return checks()


def checks() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--save", type=Path, help="write the results to this JSON file")
    parser.add_argument("--stay", action="store_true", help="leave the files and log rows")
    args = parser.parse_args()
    dv = Dataverse()
    sp, check = SharePoint(dv.settings), Check()
    uploader, reviewer, owner = (dv.settings[k] for k in ("UPLOADER_UPN", "REVIEWER_UPN", "OWNER_UPN"))
    people = {upn: sp.person(upn) for upn in (uploader, reviewer)}
    child = deploy_flow.flow_id(dv, "Intake - File")
    suppliers = {s["Title"]: s["Id"] for s in sp.call("GET", "lists/getbytitle('Suppliers')/items?$select=Id,Title")["value"]}
    sample = {n: (ROOT / "test-set" / n).read_bytes() for n in ("PL-014.pdf", "PL-015.pdf", "CT-101.pdf", "TS-201.pdf")}
    ids: dict[str, str] = {}

    def place(key: str, name: str, source: str, who: str = uploader, status: str = "Waiting for uploader", confidential: str = "Internal", library: str = "Intake") -> None:
        ids[key] = sp.place(name, sample[source], people[who], status, confidential, library)

    def expect(key: str, kind: str, library: str, details: dict, name: str, confidential: str = "Internal") -> None:
        now = sp.look(ids[key])
        check(f"{key}: filed in {library} as {name}", (now["DIStatus"], now["folder"], now["name"]), ("Filed", FOLDERS.get(library, library), name))
        check(f"{key}: the library's own permissions", now["HasUniqueRoleAssignments"], False)
        check(f"{key}: type and confidentiality", (now["ContentType"]["Name"], now["DIConfidential"]), (kind, confidential))
        want = {c: suppliers[details[f]] if f == "supplier" else details.get(f) for f, c in COLUMNS.items()}
        got = {c: (now[c] or "")[:10] or None if c in ("DIDocDate", "DIEffective", "DIEnd") else now[c] for c in want}
        check(f"{key}: all details", got, want)
        check(f"{key}: the uploader {'cannot' if library == 'Pricing' else 'can'} open it", sp.can_open(ids[key], people[uploader]), library != "Pricing")
        check(f"{key}: a pricing group member can open it", sp.can_open(ids[key], people[reviewer]), True)
        rows = [r for r in sp.log(ids[key]) if r["LogEvent"] == "Filed"]
        check(f"{key}: one Filed row in the log", [(r["LogFinalLibrary"], bool(r["LogRun"]), bool(r["LogWhen"])) for r in rows], [(library, True, True)])

    def untouched(key: str, status: str = "Waiting for uploader") -> None:
        now = sp.look(ids[key])
        check(f"{key}: still locked in Intake, nothing written", (now["DIStatus"], now["folder"], now["HasUniqueRoleAssignments"], now["DISupplierId"], len(sp.log(ids[key]))), (status, "Intake", True, None, 0))

    odd = "Ol'é & Söns #1.pdf"
    try:
        print("placing the files")
        place("price list", "PL-014.pdf", "PL-014.pdf")
        place("no currency", "PL-015.pdf", "PL-015.pdf")
        place("of somebody else", "CT-101.pdf", "CT-101.pdf", who=reviewer)
        place("twice at once", "TS-201.pdf", "TS-201.pdf")
        place("odd name", odd, "TS-201.pdf")
        place("pretends to be owner", "Pretend.pdf", "CT-101.pdf")
        place("prices taken off", "Taken off.pdf", "CT-101.pdf", confidential="Confidential")
        place("no prices seen in it", "No prices seen.pdf", "PL-014.pdf")
        place("ends before it starts", "Dates.pdf", "CT-101.pdf")
        place("date that doesn't exist", "No date.pdf", "CT-101.pdf")
        place("by the owner", "Owner.pdf", "CT-101.pdf", status="Manual filing", confidential="Confidential")
        place("accepted by the reviewer", "Accepted.pdf", "PL-015.pdf", status="In review")
        place("accepted by the uploader", "Not accepted.pdf", "PL-015.pdf")
        place("unsigned, uploader", "Unsigned 1.pdf", "CT-101.pdf")
        place("unsigned, owner", "Unsigned 2.pdf", "CT-101.pdf", status="Waiting")
        place("unsigned, accepted", "Unsigned 3.pdf", "CT-101.pdf", status="In review")
        place("unsigned, something else accepted", "Unsigned 4.pdf", "CT-101.pdf", status="In review")
        place("in review, uploader", "Unsigned 5.pdf", "CT-101.pdf", status="In review")
        place("in review, owner as reviewer", "Unsigned 6.pdf", "CT-101.pdf", status="In review")
        place("reviewer's own", "Unsigned 7.pdf", "CT-101.pdf", who=reviewer, status="In review")
        place("reviewer's own, owner decides", "Unsigned 8.pdf", "CT-101.pdf", who=reviewer, status="In review")
        place("breaks halfway", "Breaks.pdf", "TS-201.pdf")
        accept = json.dumps(["Price list: currency"])
        unsigned = json.dumps(["Contract: signed by both parties"])
        number = {"supplier": {"value": "", "lookupId": suppliers[CONTRACT["supplier"]]}}  # a list ID can arrive as a number or as text
        text = {"supplier": {"value": "", "lookupId": str(suppliers[SHEET["supplier"]])}}
        without = {k: v for k, v in PRICES.items() if k != "currency"}
        one = run(dv, {
            "price_list": call(child, ids["price list"], "price_list", "true", PRICES, uploader, "uploader", comment="Looks right"),
            "no_currency": call(child, ids["no currency"], "price_list", "true", without, uploader, "uploader"),
            "somebody_else": call(child, ids["of somebody else"], "contract", "false", CONTRACT, uploader, "uploader"),
            "twice_a": call(child, ids["twice at once"], "technical_sheet", "false", SHEET, uploader, "uploader"),
            "twice_b": call(child, ids["twice at once"], "technical_sheet", "false", SHEET, uploader, "uploader"),
            "odd_name": call(child, ids["odd name"], "technical_sheet", "false", {**SHEET, **text}, uploader, "uploader"),
            "pretends": call(child, ids["pretends to be owner"], "contract", "false", CONTRACT, uploader, "owner"),
            "taken_off": call(child, ids["prices taken off"], "contract", "false", CONTRACT, uploader, "uploader"),
            "no_prices_seen": call(child, ids["no prices seen in it"], "price_list", "false", PRICES, uploader, "uploader"),
            "wrong_order": call(child, ids["ends before it starts"], "contract", "false", {**CONTRACT, "endDate": "2027-01-31"}, uploader, "uploader"),
            "no_such_date": call(child, ids["date that doesn't exist"], "contract", "false", {**CONTRACT, "endDate": "2029-02-30"}, uploader, "uploader"),
            "by_owner": call(child, ids["by the owner"], "contract", "false", {**CONTRACT, **number}, owner, "owner"),
            "reviewer_accepts": call(child, ids["accepted by the reviewer"], "price_list", "true", without, reviewer, "reviewer", accept, "Supplier confirms USD later"),
            "uploader_accepts": call(child, ids["accepted by the uploader"], "price_list", "true", without, uploader, "uploader", accept),
            "unsigned_uploader": call(child, ids["unsigned, uploader"], "contract", "false", CONTRACT, uploader, "uploader", unsigned, "I accept it myself", unsigned),
            "unsigned_owner": call(child, ids["unsigned, owner"], "contract", "false", CONTRACT, owner, "owner", unsigned, "", unsigned),
            "unsigned_accepted": call(child, ids["unsigned, accepted"], "contract", "false", CONTRACT, reviewer, "reviewer", unsigned, "Signed copy follows", unsigned),
            "something_else": call(child, ids["unsigned, something else accepted"], "contract", "false", CONTRACT, reviewer, "reviewer", json.dumps(["Contract: end date"]), "Fine", unsigned),
            "in_review": call(child, ids["in review, uploader"], "contract", "false", CONTRACT, uploader, "uploader"),
            "owner_as_reviewer": call(child, ids["in review, owner as reviewer"], "contract", "false", CONTRACT, owner, "reviewer", unsigned, "Fine", unsigned),
            "own_document": call(child, ids["reviewer's own"], "contract", "false", CONTRACT, reviewer, "reviewer", unsigned, "Fine", unsigned),
            "owner_stands_in": call(child, ids["reviewer's own, owner decides"], "contract", "false", CONTRACT, owner, "reviewer", unsigned, "Fine", unsigned),
            "breaks": call(child, ids["breaks halfway"], "technical_sheet", "false", {**SHEET, "revision": "C" * 300}, uploader, "uploader"),
            "no_such_file": call(child, "00000000-0000-0000-0000-000000000000", "contract", "false", CONTRACT, uploader, "uploader"),
        })
        check("answers", {n: a["outcome"] for n, a in one.items() if not n.startswith("twice")}, {
            "price_list": "filed", "no_currency": "blocked", "somebody_else": "blocked", "odd_name": "filed", "pretends": "blocked", "taken_off": "filed", "no_prices_seen": "filed", "wrong_order": "blocked",
            "no_such_date": "blocked", "by_owner": "filed", "reviewer_accepts": "filed", "uploader_accepts": "blocked", "unsigned_uploader": "blocked",
            "unsigned_owner": "blocked", "unsigned_accepted": "filed", "something_else": "blocked", "in_review": "blocked", "owner_as_reviewer": "blocked", "own_document": "blocked", "owner_stands_in": "filed", "breaks": "failed", "no_such_file": "failed"})
        check("two approvals at once: one files, the other is told", sorted(one[n]["outcome"] for n in ("twice_a", "twice_b")), ["already_filed", "filed"])
        expect("price list", "Price list", "Pricing", PRICES, "PL-014.pdf", "Confidential")
        row = sp.log(ids["price list"])
        check("price list: the log names the person and the comment", [(r["LogActor"]["Name"].split("|")[-1].lower() == uploader.lower(), r["LogComment"]) for r in row], [(True, "Looks right")])
        expect("twice at once", "Technical sheet", "Technical sheets", SHEET, "TS-201.pdf")
        expect("odd name", "Technical sheet", "Technical sheets", SHEET, odd)
        expect("prices taken off", "Contract", "Pricing", CONTRACT, "Taken off.pdf", "Confidential")
        expect("no prices seen in it", "Price list", "Pricing", PRICES, "No prices seen.pdf", "Confidential")
        expect("by the owner", "Contract", "Contracts", CONTRACT, "Owner.pdf")
        expect("accepted by the reviewer", "Price list", "Pricing", without, "Accepted.pdf", "Confidential")
        expect("unsigned, accepted", "Contract", "Contracts", CONTRACT, "Unsigned 3.pdf")
        check("unsigned, accepted: the log names the rule, the reviewer and the comment", [(r["LogRules"], r["LogActor"]["Name"].split("|")[-1].lower() == reviewer.lower(), r["LogComment"]) for r in sp.log(ids["unsigned, accepted"])],
              [("Accepted by the reviewer: Contract: signed by both parties", True, "Signed copy follows")])
        check("reviewer's own, owner decides: filed", sp.look(ids["reviewer's own, owner decides"])["DIStatus"], "Filed")
        check("the uploader has no right left on the Pricing library, a pricing group member has", (sp.sees_library("Pricing", people[uploader]), sp.sees_library("Pricing", people[reviewer])), (False, True))
        for key in ("no currency", "of somebody else", "pretends to be owner", "ends before it starts", "date that doesn't exist", "accepted by the uploader", "unsigned, uploader"):
            untouched(key)
        untouched("unsigned, owner", "Waiting")
        for key in ("unsigned, something else accepted", "in review, uploader", "in review, owner as reviewer", "reviewer's own"):
            untouched(key, "In review")
        now = sp.look(ids["breaks halfway"])
        check("breaks halfway: Failed, still locked, logged", (now["DIStatus"], now["folder"], now["HasUniqueRoleAssignments"], [r["LogEvent"] for r in sp.log(ids["breaks halfway"])]), ("Failed", "Intake", True, ["Failed"]))
        check("odd name: the link leads to the file", unquote(urlparse(one["odd_name"]["fileUrl"]).path), f"{sp.folder}/TechnicalSheets/{odd}")

        place("same name", "TS-201.pdf", "TS-201.pdf")
        place("same odd name", odd, "TS-201.pdf")
        place("failed after the move", "Moved.pdf", "TS-201.pdf", status="Failed", library="TechnicalSheets")
        two = run(dv, {
            "same_name": call(child, ids["same name"], "technical_sheet", "false", SHEET, uploader, "uploader"),
            "same_odd_name": call(child, ids["same odd name"], "technical_sheet", "false", SHEET, uploader, "uploader"),
            "filed_before": call(child, ids["price list"], "price_list", "true", PRICES, uploader, "uploader"),
            "owner_finishes": call(child, ids["failed after the move"], "technical_sheet", "false", SHEET, owner, "owner"),
            "owner_repairs": call(child, ids["breaks halfway"], "technical_sheet", "false", SHEET, owner, "owner"),
        })
        check("answers, second round", {n: a["outcome"] for n, a in two.items()}, {"same_name": "filed", "same_odd_name": "filed", "filed_before": "already_filed", "owner_finishes": "filed", "owner_repairs": "filed"})
        for key, first, name in (("same name", "twice at once", "TS-201.pdf"), ("same odd name", "odd name", odd)):
            new = sp.look(ids[key])["name"]
            check(f"{key}: the new file has the date in its name, the first one keeps its name",
                  (bool(re.fullmatch(re.escape(name[:-4]) + r" \(\d{4}-\d\d-\d\d \d\d\.\d\d\)\.pdf", new)), sp.look(ids[first])["name"]), (True, name))
            expect(key, "Technical sheet", "Technical sheets", SHEET, new)
        expect("failed after the move", "Technical sheet", "Technical sheets", SHEET, "Moved.pdf")
        expect("breaks halfway", "Technical sheet", "Technical sheets", SHEET, "Breaks.pdf")
    finally:
        if not args.stay:
            for file_id in ids.values():
                for row in sp.log(file_id):
                    sp.call("POST", f"lists/getbytitle('Approval log')/items({row['Id']})/recycle()")
                sp.call("POST", f"GetFileById('{file_id}')/recycle()")
            print(f"removed {len(ids)} files and their log rows")
    wrong = [t for good, t in check.lines if not good]
    print(f"{len(check.lines) - len(wrong)} of {len(check.lines)} right")
    if args.save:
        args.save.write_text(publishable({"when": datetime.now().isoformat(timespec="minutes"), "answers": {**one, **two}, "checks": [{"ok": g, "check": t} for g, t in check.lines]}, dv.settings), encoding="utf-8", newline="\n")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
