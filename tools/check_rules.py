"""Run the saved prompt "DI Check requirements" on the test documents and check its results and quotes.

Every document gets the AI rules of all three types, so most results must be "not met". A quote has to be in the
document's text; the one scanned document has no text, so read its quotes yourself. Every run uses Copilot credits.

  python tools/check_rules.py                    all documents once
  python tools/check_rules.py T3 T9 --times 3    some documents, several times
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

PROMPT = "DI Check requirements"
NAMES = {"contract": "signed", "price_list": "held", "technical_sheet": "standard"}
RULES = [{"id": n, "name": NAMES[r["docType"]], "text": r["rule"]} for n, r in enumerate(
    (r for r in json.loads((ROOT / "setup" / "requirements.json").read_text(encoding="utf-8")) if r["check"] == "AI"), 11)]


def wanted(case: str, doc_type: str) -> dict[str, tuple]:
    """The results that are right, per rule."""
    want = {name: ("met",) if kind == doc_type else ("not_met", "unclear") for kind, name in NAMES.items()}
    if case == "T9":
        want["signed"] = ("not_met",)
    if case == "T4":  # this contract fixes its prices for twelve months, so "how long are they held" has no one right answer
        want["held"] = ("met", "not_met", "unclear")
    return want


def flat(text: str) -> str:
    return " ".join(text.split())


def compare(want: dict[str, tuple], answer: dict, text: str) -> list[str]:
    """What is wrong in the prompt's answer. `text` is the document's text, empty for a scan."""
    wrong, names = [], {r["id"]: r["name"] for r in RULES}
    for number, name in names.items():
        found = [r for r in answer.get("results") or [] if str(r.get("id")) == str(number)]
        if len(found) != 1:
            wrong.append(f"{name}: {len(found)} results")
            continue
        result, quote = found[0].get("result"), flat(found[0].get("quote") or "")
        if result not in want[name]:
            wrong.append(f"{name}: {result} ({quote!r}), expected {' or '.join(want[name])}")
        elif result == "met" and not quote:
            wrong.append(f"{name}: met without a quote")
        elif quote and text and quote not in flat(text):
            wrong.append(f"{name}: the quote is not in the document: {quote!r}")
        elif re.search(r"\d+\.\d\d\b", quote):
            wrong.append(f"{name}: a price in the quote: {quote!r}")
    return wrong


def text_of(file: Path) -> str:
    import pypdfium2
    document = pypdfium2.PdfDocument(file)
    return " ".join(document[n].get_textpage().get_text_range() for n in range(len(document)))


def flow(dv: Dataverse, model: str, rows: list[dict], times: int) -> TemporaryFlow:
    rules, actions = json.dumps([{"id": r["id"], "text": r["text"]} for r in RULES]), {}
    for row in rows:
        get = f"Get_{row['case']}"
        actions[get] = connector("shared_sharepointonline", "GetFileContentByPath", {
            "dataset": dv.settings["SITE_URL"], "path": f"/TestSamples/{Path(row['file']).name}", "inferContentType": True})
        for n in range(1, times + 1):
            actions[f"Check_{row['case']}_{n}"] = connector("shared_commondataserviceforapps", "aibuilderpredict_customprompt", {
                "recordId": model, "item/requestv2/rules": rules, "item/requestv2/document/base64Encoded": f"@body('{get}')"}, {get: ["Succeeded"]})
    trigger = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
    return TemporaryFlow(dv, "TEMP - Check requirements prompt", trigger, actions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", nargs="*", help="case numbers, e.g. T3 T9; all when left out")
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
        text = text_of(ROOT / "test-set" / row["file"])
        for n in range(1, args.times + 1):
            step = steps[f"Check_{row['case']}_{n}"]
            if step["status"] == "Succeeded":
                answer = json.loads(step["outputs"]["body"]["responsev2"]["predictionOutput"]["text"])
                wrong = compare(wanted(row["case"], row["docType"]), answer, text)
            else:
                answer, wrong = None, [f"the prompt {step['status'].lower()}: {json.dumps(step['outputs'].get('body'))[:700]}"]
            failed += bool(wrong)
            results.append({"case": row["case"], "file": row["file"], "run": n, "seconds": step["seconds"], "wrong": wrong, "answer": answer})
            said = "" if answer is None else " | ".join(f"{r.get('result')}: {flat(r.get('quote') or '')[:60]}" for r in answer.get("results") or [])
            print(f"{'WRONG' if wrong else 'ok   '} {row['case']:4} {row['file']:16} run {n}  {step['seconds']:4.0f} s  {said}" + "".join(f"\n        {w}" for w in wrong))
    print(f"{len(results) - failed} of {len(results)} right")
    if args.save:
        args.save.write_text(json.dumps({"when": datetime.now().isoformat(timespec="minutes"), "rules": RULES, "results": results}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
