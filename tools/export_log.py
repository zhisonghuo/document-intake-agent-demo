"""Saves the Approval log as proof/approval-log.csv, with people shown by role and without IDs or links. Reads only.

  python tools/export_log.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIELDS = "Title,LogDocId,LogEvent,LogType,LogProposedLibrary,LogFinalLibrary,LogProposed,LogFinal,LogChanged,LogRules,LogComment,LogWhen,LogRun"


def who(actor: dict | None, roles: dict[str, str]) -> str:
    if not actor or not actor.get("Name"):
        return "The flow"
    role = roles.get(actor["Name"].split("|")[-1].lower())
    if not role:
        raise ValueError("The log names somebody without a role. Nothing was exported.")
    return role


def details(text: str | None) -> str:
    return "; ".join(f"{name}: {value}" for name, value in json.loads(text).items() if value) if text else ""


def clean(rows: list[dict], roles: dict[str, str]) -> list[dict[str, str]]:
    numbers: dict[str, str] = {}
    return [{"When (UTC)": row["LogWhen"].replace("T", " ").rstrip("Z"), "Document": row["Title"],
             "Document number": numbers.setdefault(row["LogDocId"], str(len(numbers) + 1)), "Event": row["LogEvent"],
             "Type": (row["LogType"] or "").replace("_", " "), "Proposed library": row["LogProposedLibrary"] or "", "Filed in": row["LogFinalLibrary"] or "",
             "Proposed details": details(row["LogProposed"]), "Final details": details(row["LogFinal"]), "Changed by a person": row["LogChanged"] or "",
             "Requirements": row["LogRules"] or "", "Who": who(row.get("LogActor"), roles), "Comment": row["LogComment"] or "",
             "Link to the run": "yes" if row["LogRun"] else "no"} for row in rows]


def main() -> None:
    from tools import envfile
    from tools.check_file_flow import SharePoint
    env = envfile.read()
    roles = {env["UPLOADER_UPN"].lower(): "Uploader", env["REVIEWER_UPN"].lower(): "Reviewer (pricing group)", env["OWNER_UPN"].lower(): "Owner"}
    rows = SharePoint(env).call("GET", f"lists/getbytitle('Approval log')/items?$select={FIELDS},LogActor/EMail,LogActor/Name&$expand=LogActor&$orderby=ID&$top=5000")["value"]
    lines = clean(rows, roles)
    with open(ROOT / "proof" / "approval-log.csv", "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, list(lines[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(lines)
    print(f"{len(lines)} rows written to proof/approval-log.csv")


if __name__ == "__main__":
    main()
