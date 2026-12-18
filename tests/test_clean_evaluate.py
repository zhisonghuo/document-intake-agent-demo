import re
from pathlib import Path

from tools.clean_evaluate import clean

ROOT = Path(__file__).resolve().parent.parent
GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
LINK = "https://copilotstudio.microsoft.com/c2/tenants/11111111-2222-3333-4444-555555555555/environments/66666666-7777-8888-9999-000000000000/bots/x_Agent/channels/pva-maker-evaluation/conversations/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/user-connections"


def row(conversation: str, answer: str) -> dict[str, str]:
    return {"conversationId": conversation, "question": "Check document PL-014", "expectedResponse": "Type: Price list", "actualResponse": answer, "testMethodType_1": "KeywordMatch", "result_1": "Fail", "passingScore_1": "", "explanation_1": "Keywords not found"}


def test_ids_are_removed_and_questions_numbered():
    rows = clean([row("12345678-1234-1234-1234-123456789abc", f"[Open connection manager]({LINK}) to verify"), row("abcdef12-3456-7890-abcd-ef1234567890", "- Type: Price list")])
    assert [r["conversationId"] for r in rows] == ["1", "2"]
    assert not any(GUID.search(value) for r in rows for value in r.values())
    assert rows[0]["actualResponse"] == "[Open connection manager](https://copilotstudio.microsoft.com/c2/tenants/{id}/environments/{id}/bots/x_Agent/channels/pva-maker-evaluation/conversations/{id}/user-connections) to verify"


def test_everything_else_is_kept():
    original = row("12345678-1234-1234-1234-123456789abc", "- Type: Price list\n- Missing: none")
    cleaned = clean([original])[0]
    assert {k: v for k, v in cleaned.items() if k != "conversationId"} == {k: v for k, v in original.items() if k != "conversationId"}


def test_no_proof_export_holds_an_id():
    for path in (ROOT / "proof").glob("evaluate-*.csv"):
        assert not GUID.search(path.read_text(encoding="utf-8")), path.name
