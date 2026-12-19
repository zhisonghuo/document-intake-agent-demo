"""Writes test-set/evaluate.csv, the questions for Evaluate in Copilot Studio, from test-set/expected.csv.

The first two columns are Copilot Studio's import format. The keywords are typed in its page, since the import doesn't take them.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TYPES = {"contract": "Contract", "price_list": "Price list", "technical_sheet": "Technical sheet", "none": "None of the three types"}
LABELS = {"supplier": "Supplier", "stockNumber": "Stock number", "documentDate": "Document date", "effectiveDate": "Effective date", "endDate": "End date", "currency": "Currency", "revision": "Revision"}


AI_RULES = {r["docType"]: r["title"].split(": ")[-1] for r in json.loads((ROOT / "setup" / "requirements.json").read_text(encoding="utf-8")) if r["check"] == "AI" and r["active"]}


def names(cell: str) -> str:
    return ", ".join(LABELS[field] for field in cell.split(";") if field) or "none"


def keywords(row: dict[str, str]) -> list[str]:
    return [f"Type: {TYPES[row['docType']]}", f"Goes to: {row['targetLibrary'] or 'Manual filing'}", f"Missing: {names(row['missing'])}", f"Unclear: {names(row['unclear'])}",
            *([f"Rules: {AI_RULES[row['docType']]} = {row['aiRule']}"] if row["aiRule"] else [])]


def cases() -> list[dict[str, str]]:
    with open(ROOT / "test-set" / "expected.csv", encoding="utf-8", newline="") as file:
        rows = [row for row in csv.DictReader(file) if row["phase"].isdigit()]
    return [{"Question": f"Check document {row['file'].removesuffix('.pdf')}", "Expected response": "\n".join(keywords(row))} for row in rows]


def main() -> None:
    with open(ROOT / "test-set" / "evaluate.csv", "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, ["Question", "Expected response"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(cases())


if __name__ == "__main__":
    main()
