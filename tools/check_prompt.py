"""Run the saved prompt "DI Read document" on the test documents and compare with test-set/expected.csv.

A prompt can only be called from a flow or an agent, so this makes a temporary flow and deletes it afterwards.
Every run uses Copilot credits.

  python tools/check_prompt.py                    all documents once
  python tools/check_prompt.py T1 T4 --times 3    some documents, several times
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

PROMPT = "DI Read document"
FIELDS = ("supplier", "stockNumber", "documentDate", "effectiveDate", "endDate", "currency", "revision")


def compare(row: dict[str, str], answer: dict) -> list[str]:
    """Differences between the expected row and the prompt's answer; empty when everything is right."""
    wrong = []
    if answer.get("docType") != row["docType"]:
        wrong.append(f"docType: {answer.get('docType')!r}, expected {row['docType']!r}")
    if answer.get("containsPrices") is not (row["containsPrices"] == "true"):
        wrong.append(f"containsPrices: {answer.get('containsPrices')!r}, expected {row['containsPrices']}")
    for name in FIELDS:
        got = (answer.get("fields") or {}).get(name)
        if got is None:
            wrong.append(f"{name}: not in the answer")
            continue
        value, state, expected = got.get("value"), got.get("state"), row[name]
        allowed = ("found",) if expected else ("missing",) if name in row["missing"].split(";") else ("unclear",) if name in row["unclear"].split(";") else ("missing", "unclear")
        if value != expected or state not in allowed:
            wrong.append(f"{name}: {value!r} ({state}), expected {expected!r} ({' or '.join(allowed)})")
    return wrong


def flow(dv: Dataverse, model: str, rows: list[dict], times: int) -> TemporaryFlow:
    """Reads each file from Test samples and gives it to the prompt, all documents side by side."""
    actions = {}
    for row in rows:
        get = f"Get_{row['case']}"
        actions[get] = connector("shared_sharepointonline", "GetFileContentByPath", {
            "dataset": dv.settings["SITE_URL"], "path": f"/TestSamples/{Path(row['file']).name}", "inferContentType": True})
        for n in range(1, times + 1):
            actions[f"Read_{row['case']}_{n}"] = connector("shared_commondataserviceforapps", "aibuilderpredict_customprompt", {
                "recordId": model, "item/requestv2/document/base64Encoded": f"@body('{get}')"}, {get: ["Succeeded"]})
    trigger = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
    return TemporaryFlow(dv, "TEMP - Check read prompt", trigger, actions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", nargs="*", help="case numbers, e.g. T1 E2; all when left out")
    parser.add_argument("--times", type=int, default=1)
    parser.add_argument("--save", type=Path, help="write the answers to this JSON file")
    args = parser.parse_args()
    with open(ROOT / "test-set" / "expected.csv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if not args.cases or r["case"] in args.cases]
    dv = Dataverse()
    model = dv.find("msdyn_aimodels", "msdyn_aimodelid", f"msdyn_name eq '{PROMPT}'")[0]["msdyn_aimodelid"]
    results, failed = [], 0
    with flow(dv, model, rows, args.times) as temporary:
        steps = temporary.run()
    for row in rows:
        for n in range(1, args.times + 1):
            step = steps[f"Read_{row['case']}_{n}"]
            if step["status"] == "Succeeded":
                answer = json.loads(step["outputs"]["body"]["responsev2"]["predictionOutput"]["text"])
                wrong = compare(row, answer)
            else:
                answer, wrong = None, [f"the prompt {step['status'].lower()}: {json.dumps(step['outputs'].get('body'))[:700]}"]
            failed += bool(wrong)
            results.append({"case": row["case"], "file": row["file"], "run": n, "seconds": step["seconds"], "wrong": wrong, "answer": answer})
            print(f"{'WRONG' if wrong else 'ok   '} {row['case']:4} {row['file']:16} run {n}  {step['seconds']:4.0f} s  " + "; ".join(wrong))
    print(f"{len(results) - failed} of {len(results)} right")
    if args.save:
        args.save.write_text(json.dumps({"when": datetime.now().isoformat(timespec="minutes"), "results": results}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
