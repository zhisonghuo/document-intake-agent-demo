import csv
from pathlib import Path

from tools.check_results import actual, chosen, compare, expected

ROOT = Path(__file__).resolve().parent.parent
ROWS = {row["case"]: row for row in csv.DictReader(open(ROOT / "test-set" / "expected.csv", encoding="utf-8", newline=""))}


def filed_pl014() -> dict:
    return {"library": "Pricing", "status": "Filed", "type": "Price list", "confidential": "Confidential", "uniquePermissions": False,
            "details": {"supplier": "Brightwell Fixings", "stockNumber": None, "documentDate": "2026-11-02", "effectiveDate": "2027-01-01",
                        "endDate": "2027-06-30", "currency": "USD", "revision": None},
            "events": ["Proposed", "Approved", "Filed"]}


def test_match_gives_no_differences():
    assert expected(ROWS["T1"]) == filed_pl014()
    assert compare(expected(ROWS["T1"]), filed_pl014()) == []


def test_wrong_library_reported():
    assert compare(expected(ROWS["T1"]), {**filed_pl014(), "library": "Contracts"}) == ["library: expected Pricing, got Contracts"]


def test_unique_permissions_reported():
    assert compare(expected(ROWS["T1"]), {**filed_pl014(), "uniquePermissions": True}) == ["own permissions: expected no, got yes"]


def test_missing_log_event_reported():
    assert compare(expected(ROWS["T1"]), {**filed_pl014(), "events": ["Proposed", "Filed"]}) == ["log: no Approved row"]


def test_extra_log_rows_are_allowed_but_details_are_compared():
    got = {**filed_pl014(), "events": ["Proposed", "Expired", "Approved", "Filed"], "details": {**filed_pl014()["details"], "currency": None}}
    assert compare(expected(ROWS["T1"]), got) == ["currency: expected USD, got nothing"]


def test_supplied_values_replace_the_document_and_need_a_corrected_row():
    t7 = expected(ROWS["T7"])
    assert t7["details"]["supplier"] == "Brightwell Fixings"
    assert t7["events"] == ["Proposed", "Corrected", "Approved", "Filed"]
    assert expected(ROWS["T2"])["details"]["currency"] == "USD"
    assert expected(ROWS["T6"])["details"]["stockNumber"] == "HU-402"


def test_a_reviewed_document_needs_its_own_log_rows():
    assert expected(ROWS["T9"])["events"] == ["Proposed", "Sent to review", "Rejected"]
    assert (expected(ROWS["T9"])["library"], expected(ROWS["T9"])["status"], expected(ROWS["T9"])["uniquePermissions"]) == ("Intake", "Rejected", True)
    assert expected(ROWS["T10"])["events"] == ["Proposed", "Sent to review", "Approved", "Filed"]
    assert expected(ROWS["T10"])["details"]["revision"] is None


def test_phase_2_takes_all_ten_documents():
    assert [row["case"] for row in chosen(ROWS.values(), "1")] == [f"T{n}" for n in range(1, 9)]
    assert [row["case"] for row in chosen(ROWS.values(), "2")] == [f"T{n}" for n in range(1, 11)]


def test_manual_filing_stays_locked_in_intake():
    t8 = expected(ROWS["T8"])
    assert t8 == {"library": "Intake", "status": "Manual filing", "uniquePermissions": True, "events": ["Proposed"]}


def test_only_the_fields_of_the_type_are_expected():
    """expected.csv holds what is printed in the document; a contract's currency is not stored."""
    t3 = expected(ROWS["T3"])["details"]
    assert ROWS["T3"]["currency"] == "USD" and t3["currency"] is None
    assert t3["endDate"] == "2029-01-31"


def test_actual_reads_what_sharepoint_returns():
    item = {"folder": "TechnicalSheets", "DIStatus": "Filed", "ContentType": {"Name": "Technical sheet"}, "DIConfidential": "Internal",
            "HasUniqueRoleAssignments": False, "DISupplierId": 4, "DIStockNo": "NC-7540", "DIDocDate": "2026-09-14T00:00:00Z",
            "DIEffective": None, "DIEnd": None, "DICurrency": None, "DIRevision": "C"}
    log = [{"LogEvent": "Proposed"}, {"LogEvent": "Approved"}, {"LogEvent": "Filed"}]
    got = actual(item, log, {4: "Norvane Castors"})
    assert compare(expected(ROWS["T5"]), got) == []
