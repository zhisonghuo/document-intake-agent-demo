import csv
from pathlib import Path

from tools.make_evaluate import cases

ROOT = Path(__file__).resolve().parent.parent


def test_one_question_per_document():
    assert [case["Question"] for case in cases()] == [f"Check document {name}" for name in ("PL-014", "PL-015", "CT-101", "CT-102", "TS-201", "TS-202", "PL-016", "LT-301", "CT-103", "TS-203")]


def test_keywords_of_the_special_cases():
    expected = {case["Question"].split()[-1]: case["Expected response"].split("\n") for case in cases()}
    assert expected["CT-102"] == ["Type: Contract", "Goes to: Pricing", "Missing: none", "Unclear: none", "Rules: signed by both parties = met"]
    assert expected["TS-202"] == ["Type: Technical sheet", "Goes to: Technical sheets", "Missing: Stock number", "Unclear: none", "Rules: test standard = met"]
    assert expected["PL-016"] == ["Type: Price list", "Goes to: Pricing", "Missing: none", "Unclear: Supplier", "Rules: how long prices are held = met"]
    assert expected["LT-301"] == ["Type: None of the three types", "Goes to: Manual filing", "Missing: none", "Unclear: none"]
    assert expected["CT-103"][-1] == "Rules: signed by both parties = not met"
    assert expected["TS-203"][2:] == ["Missing: Revision", "Unclear: none", "Rules: test standard = met"]


def test_the_file_is_up_to_date():
    with open(ROOT / "test-set" / "evaluate.csv", encoding="utf-8", newline="") as file:
        assert list(csv.DictReader(file)) == cases()
