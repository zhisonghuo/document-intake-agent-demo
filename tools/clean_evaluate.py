"""Copies a results file exported from Copilot Studio > Evaluation into proof/, without IDs.

The export names each test conversation by its ID, and an answer can hold a link with the tenant,
environment and conversation IDs. Each conversation becomes its question number and every ID becomes {id}.

    python tools/clean_evaluate.py EXPORT.csv proof/evaluate-phase1-run2.csv
"""
import csv
import re
import sys

GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def clean(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [{key: str(number) if key == "conversationId" else GUID.sub("{id}", value) for key, value in row.items()} for number, row in enumerate(rows, 1)]


def main(source: str, target: str) -> None:
    with open(source, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        fields, rows = reader.fieldnames, list(reader)
    with open(target, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(clean(rows))
    print(f"{len(rows)} rows written to {target}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
