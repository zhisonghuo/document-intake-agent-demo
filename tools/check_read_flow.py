"""Run "Intake - Read" on the test documents and compare its result with test-set/expected.csv.

A temporary flow passes each document to it, the way the real flows do. Every document uses Copilot credits.

  python tools/check_read_flow.py               T1 to T10, and the special cases
  python tools/check_read_flow.py T2 docx       only these
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import deploy_flow  # noqa: E402
from tools.check_rules import flat, text_of  # noqa: E402
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

NAMES = [f"T{n}" for n in range(1, 11)]
NEEDS_REVIEW = ("T9", "T10")  # no second signature; no revision, and only the document can show one
HIDE = {"runtimeConfiguration": {"secureData": {"properties": ["inputs", "outputs"]}}}


def expected(row: dict[str, str]) -> dict:
    names = lambda text: [n for n in text.split(";") if n]  # noqa: E731
    return {"ok": True, "docType": row["docType"], "containsPrices": row["containsPrices"] == "true", "targetLibrary": row["targetLibrary"],
            "missing": names(row["missing"]), "unclear": names(row["unclear"]), "dateErrors": [],
            "needsReview": row["case"] in NEEDS_REVIEW, "aiRule": None if row["docType"] == "none" else ("not_met",) if row["case"] == "T9" else ("met",)}


def compare(wanted: dict, result: dict, text: str = "") -> list[str]:
    """What is wrong in the flow's result. `text` is the document's text, empty when it has none."""
    wrong = [f"{k}: {result.get(k)!r}, expected {v!r}" for k, v in wanted.items() if k != "aiRule" and result.get(k) != v]
    judged = [r for r in result.get("rules") or [] if r["check"] == "AI"]
    if "aiRule" in wanted and (len(judged) != (wanted["aiRule"] is not None) or any(r["result"] not in wanted["aiRule"] for r in judged)):
        wrong.append(f"AI rule: {[(r['result'], r['quote']) for r in judged]}, expected {wanted['aiRule']}")
    for rule in judged:
        if rule["result"] == "met" and not rule["quote"]:
            wrong.append("met without a quote")
        if text and flat(rule["quote"]) not in flat(text):
            wrong.append(f"the quote is not in the document: {rule['quote']!r}")
    supplier = (result.get("fields") or {}).get("supplier")
    if supplier and (supplier["state"] == "found") != isinstance(supplier["lookupId"], int):
        wrong.append(f"supplier {supplier['state']} with lookupId {supplier['lookupId']!r}")
    return wrong


def wrong_dates() -> bytes:
    """A contract that ends before it starts."""
    from reportlab.pdfgen import canvas
    page = io.BytesIO()
    pdf = canvas.Canvas(page)
    for n, line in enumerate(("SUPPLY AGREEMENT", "between the supplier Corran Timber Mills and the customer Example Furniture Makers",
                              "Date of this agreement: 18 January 2027", "Effective date: 1 February 2027", "End date: 31 January 2026",
                              "The supplier delivers timber panels on request. Both parties accept these terms.",
                              "Signed for the supplier: A. Example      Signed for the customer: B. Example")):
        pdf.drawString(60, 780 - 30 * n, line)
    pdf.save()
    return page.getvalue()


def png(file: Path) -> bytes:
    import pypdfium2
    page = io.BytesIO()
    pypdfium2.PdfDocument(file)[0].render(scale=1.5).to_pil().save(page, "PNG", optimize=True)
    return page.getvalue()


def cases(rows: dict[str, dict]) -> dict[str, dict]:
    """Per case: the file name, its content (None: the copy in Test samples), what a person chose, and the expected result."""
    made = {c: {"file": Path(rows[c]["file"]).name, "want": expected(rows[c])} for c in NAMES}
    sheet, samples = made["T5"], ROOT / "test-set"
    made["T5-contract"] = {**sheet, "type": "contract", "want": {**sheet["want"], "docType": "contract", "targetLibrary": "Contracts", "missing": ["effectiveDate", "endDate"], "needsReview": True, "aiRule": ("not_met", "unclear")}}
    made["T5-prices"] = {**sheet, "prices": "true", "want": {**sheet["want"], "containsPrices": True, "targetLibrary": "Pricing"}}
    made["png"] = {"file": "TS-201.PNG", "content": png(samples / "TS-201.pdf"), "want": sheet["want"]}
    made["docx"] = {"file": "Notes.docx", "content": b"not a real document", "want": {"ok": False, "error": "unsupported"}}
    made["broken"] = {"file": "Broken.pdf", "content": b"this is not a PDF", "want": {"ok": False, "error": "read_failed"}}
    made["dates"] = {"file": "Wrong dates.pdf", "content": wrong_dates(), "want": {
        "ok": True, "docType": "contract", "containsPrices": False, "targetLibrary": "Contracts", "missing": [], "unclear": [], "dateErrors": ["endDate"], "needsReview": True}}
    return made


def flow(dv: Dataverse, chosen: dict[str, dict]) -> TemporaryFlow:
    actions, child = {}, deploy_flow.flow_id(dv, "Intake - Read")
    for number, case in enumerate(chosen.values()):
        content, after = case.get("content"), {}
        if content is None:
            actions[f"Get_{number}"] = {**connector("shared_sharepointonline", "GetFileContentByPath", {
                "dataset": dv.settings["SITE_URL"], "path": f"/TestSamples/{case['file']}", "inferContentType": True}), **HIDE}
            after = {f"Get_{number}": ["Succeeded"]}
        actions[f"Read_{number}"] = {"type": "Workflow", "runAfter": after, "inputs": {"host": {"workflowReferenceName": child}, "body": {
            "text": case["file"], "text_1": f"@{{base64(body('Get_{number}'))}}" if content is None else base64.b64encode(content).decode(),
            "text_2": case.get("type", ""), "text_3": case.get("prices", "")}}}
    trigger = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
    return TemporaryFlow(dv, "TEMP - Check Intake Read", trigger, actions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--save", type=Path, help="write the results to this JSON file")
    args = parser.parse_args()
    with open(ROOT / "test-set" / "expected.csv", encoding="utf-8", newline="") as f:
        rows = {r["case"]: r for r in csv.DictReader(f)}
    chosen = {n: c for n, c in cases(rows).items() if not args.cases or n in args.cases}
    results, failed = [], 0
    with flow(Dataverse(), chosen) as temporary:
        steps = temporary.run()
    for number, (name, case) in enumerate(chosen.items()):
        step = steps[f"Read_{number}"]
        text = (step["outputs"].get("body") or {}).get("result") if step["status"] == "Succeeded" else None
        result = json.loads(text) if text else None
        document = ROOT / "test-set" / case["file"].replace("PNG", "pdf")
        wrong = compare(case["want"], result, text_of(document) if document.exists() else "") if result else [f"the flow {step['status'].lower()}: {json.dumps(step['outputs'])[:600]}"]
        failed += bool(wrong)
        results.append({"case": name, "file": case["file"], "seconds": step["seconds"], "wrong": wrong, "result": result})
        print(f"{'WRONG' if wrong else 'ok   '} {name:12} {case['file']:16} {step['seconds']:4.0f} s  {' | '.join(r['result'] + ': ' + flat(r['quote'])[:60] for r in (result or {}).get('rules') or [] if r['check'] == 'AI')}  " + "; ".join(wrong))
    print(f"{len(results) - failed} of {len(results)} right")
    if args.save:
        args.save.write_text(json.dumps({"when": datetime.now().isoformat(timespec="minutes"), "results": results}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
