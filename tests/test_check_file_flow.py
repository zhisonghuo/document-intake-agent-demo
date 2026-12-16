"""Tests for tools/check_file_flow.py: its report goes into a public repo."""
import json

from tools.check_file_flow import publishable

SETTINGS = {"SITE_URL": "https://example.invalid/sites/Hub/", "REVIEWER_UPN": "reviewer@example.invalid", "SHORT": "a"}


def test_a_report_holds_no_private_values():
    text = publishable({"fileUrl": "https://example.invalid/sites/Hub/Contracts/a.pdf", "message": "Sent to Reviewer@Example.invalid"}, SETTINGS)
    assert json.loads(text) == {"fileUrl": "{SITE_URL}/Contracts/a.pdf", "message": "Sent to {REVIEWER_UPN}"}
