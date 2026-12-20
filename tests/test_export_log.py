import re
from pathlib import Path

import pytest

from tools import export_log

ROLES = {"up@example.com": "Uploader", "own@example.com": "Owner"}
ROW = {"Title": "PL-015.pdf", "LogDocId": "00000000-0000-4000-8000-000000000001", "LogEvent": "Approved", "LogType": "price_list", "LogProposedLibrary": "Pricing",
       "LogFinalLibrary": None, "LogProposed": None, "LogFinal": '{"supplier":"Brightwell Fixings","stockNumber":"","currency":"USD"}', "LogChanged": "currency",
       "LogRules": None, "LogComment": None, "LogWhen": "2026-12-19T11:23:11Z", "LogActor": {"EMail": None, "Name": "i:0#.f|membership|UP@example.com"},
       "LogRun": {"Url": "https://example.com/runs/1"}}


def test_a_row_shows_the_role_and_readable_details():
    row = export_log.clean([ROW], ROLES)[0]
    assert row == {"When (UTC)": "2026-12-19 11:23:11", "Document": "PL-015.pdf", "Document number": "1", "Event": "Approved", "Type": "price list", "Proposed library": "Pricing",
                   "Filed in": "", "Proposed details": "", "Final details": "supplier: Brightwell Fixings; currency: USD", "Changed by a person": "currency", "Requirements": "",
                   "Who": "Uploader", "Comment": "", "Link to the run": "yes"}


def test_the_flow_itself_is_the_actor_when_nobody_is_named():
    assert export_log.clean([ROW | {"LogActor": None}], ROLES)[0]["Who"] == "The flow"


def test_an_unknown_person_stops_the_export():
    with pytest.raises(ValueError):
        export_log.clean([ROW | {"LogActor": {"EMail": None, "Name": "x|someone@example.com"}}], ROLES)


def test_two_files_with_one_name_stay_apart():
    rows = export_log.clean([ROW, ROW | {"LogDocId": "other"}, ROW], ROLES)
    assert [r["Document number"] for r in rows] == ["1", "2", "1"]


def test_the_saved_export_has_no_ids_addresses_or_prices():
    text = (Path(__file__).parents[1] / "proof" / "approval-log.csv").read_text(encoding="utf-8")
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-|@|https?:|\d+\.\d\d\b", text, re.I)
