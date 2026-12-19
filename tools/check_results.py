"""Compares what SharePoint shows after the end-to-end script with test-set/expected.csv.

For each document: library, status, type, confidentiality, whether it still has its own permissions, the details, and the log.
Writes proof/end-to-end-<date>.md (a second run that day gets -2, and so on, so the first run is kept). Reads only.

  python tools/check_results.py --phase 1
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TYPES = {"contract": "Contract", "price_list": "Price list", "technical_sheet": "Technical sheet"}
COLUMNS = {"supplier": "DISupplierId", "stockNumber": "DIStockNo", "documentDate": "DIDocDate", "effectiveDate": "DIEffective",
           "endDate": "DIEnd", "currency": "DICurrency", "revision": "DIRevision"}
COMMON = {"supplier", "documentDate"}
FIELDS = {"contract": COMMON | {"effectiveDate", "endDate"}, "price_list": COMMON | {"effectiveDate", "endDate", "currency"},
          "technical_sheet": COMMON | {"stockNumber", "revision"}}  # expected.csv also lists what a document prints but its type doesn't store
DATES = ("documentDate", "effectiveDate", "endDate")
LIBRARIES = {"Intake": "Intake", "Contracts": "Contracts", "TechnicalSheets": "Technical sheets", "Pricing": "Pricing"}
LABELS = {"uniquePermissions": "own permissions", "confidential": "confidentiality"}


def expected(row: dict[str, str]) -> dict:
    """The end state a document of expected.csv should reach."""
    supplied = dict(pair.split("=", 1) for pair in row["supplied"].split(";") if pair)
    filed = row["finalStatus"] == "Filed"
    want = {"library": row["finalLibrary"], "status": row["finalStatus"], "uniquePermissions": not filed}
    if row["docType"] in TYPES:  # a document of no known type waits for the owner without any details
        want |= {"type": TYPES[row["docType"]], "confidential": "Confidential" if row["finalLibrary"] == "Pricing" else "Internal",
                 "details": {field: (supplied.get(field, row[field]) or None) if field in FIELDS[row["docType"]] else None for field in COLUMNS}}
    want["events"] = ["Proposed"] + (["Corrected"] if supplied else []) + (["Sent to review"] if row["review"] else []) + (["Rejected"] if row["review"] == "rejected" else []) + (["Approved", "Filed"] if filed else [])
    return want


def chosen(rows, phase: str) -> list[dict[str, str]]:
    """Phase 2 runs the documents of phase 1 again."""
    return [row for row in rows if row["phase"].isdigit() and row["phase"] <= phase]


def actual(item: dict, log: list[dict], suppliers: dict[int, str]) -> dict:
    """The same shape as expected(), from SharePoint's file item and its log rows."""
    details = {field: item.get(column) for field, column in COLUMNS.items()}
    details["supplier"] = suppliers.get(details["supplier"]) if details["supplier"] else None
    for field in DATES:
        details[field] = (details[field] or "")[:10] or None
    return {"library": LIBRARIES.get(item["folder"], item["folder"]), "status": item["DIStatus"], "type": item["ContentType"]["Name"],
            "confidential": item["DIConfidential"], "uniquePermissions": item["HasUniqueRoleAssignments"],
            "details": details, "events": [row["LogEvent"] for row in log]}


def say(value) -> str:
    return {True: "yes", False: "no", None: "nothing"}.get(value, value) if isinstance(value, (bool, type(None))) else str(value)


def compare(want: dict, got: dict) -> list[str]:
    """Every difference, in words. Extra log rows are allowed (an expired card, for example)."""
    differences = []
    for key, value in want.items():
        if key == "details":
            differences += [f"{field}: expected {say(v)}, got {say(got['details'].get(field))}" for field, v in value.items() if got["details"].get(field) != v]
        elif key == "events":
            differences += [f"log: no {event} row" for event in value if event not in got["events"]]
        elif got.get(key) != value:
            differences.append(f"{LABELS.get(key, key)}: expected {say(value)}, got {say(got.get(key))}")
    return differences


def report(phase: str, results: list[tuple[dict, list[str]]]) -> str:
    passed = sum(not differences for _, differences in results)
    lines = [f"# End-to-end results, phase {phase}, {date.today():%d %B %Y}", "",
             f"Read back from SharePoint by `tools/check_results.py` after the script in `proof/manual-script.md`. **{passed} of {len(results)} as expected.**", "",
             "| Case | File | Expected | Result | Differences |", "|---|---|---|---|---|"]
    for row, differences in results:
        lines.append(f"| {row['case']} | {row['file']} | {row['finalStatus']} in {row['finalLibrary']} | {'Pass' if not differences else 'Fail'} | {'; '.join(differences)} |")
    return "\n".join(lines) + "\n"


def target() -> Path:
    path = ROOT / "proof" / f"end-to-end-{date.today():%Y-%m-%d}.md"
    number = 2
    while path.exists():
        path = path.with_name(f"end-to-end-{date.today():%Y-%m-%d}-{number}.md")
        number += 1
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--phase", default="1")
    phase = parser.parse_args().phase
    from tools import envfile
    from tools.check_file_flow import SharePoint
    sp = SharePoint(envfile.read())
    suppliers = {row["Id"]: row["Title"] for row in sp.call("GET", "lists/getbytitle('Suppliers')/items?$select=Id,Title&$top=500")["value"]}
    found: dict[str, list[str]] = {}
    for folder in LIBRARIES:
        for file in sp.call("GET", f"GetFolderByServerRelativeUrl('{sp.folder}/{folder}')/Files?$select=Name,UniqueId")["value"]:
            found.setdefault(file["Name"], []).append(file["UniqueId"])
    results = []
    with open(ROOT / "test-set" / "expected.csv", encoding="utf-8", newline="") as file:
        for row in chosen(csv.DictReader(file), phase):
            ids = found.get(Path(row["file"]).name, [])
            if len(ids) != 1:
                results.append((row, [f"found {len(ids)} times"]))
                continue
            results.append((row, compare(expected(row), actual(sp.look(ids[0]), sp.log(ids[0]), suppliers))))
    path = target()
    path.write_text(report(phase, results), encoding="utf-8")
    passed = sum(not d for _, d in results)
    print(f"{passed} of {len(results)} as expected; written to {path.relative_to(ROOT)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
