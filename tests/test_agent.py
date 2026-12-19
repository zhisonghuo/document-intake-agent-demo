"""The agent's instructions and tools have to fit the flows they start."""
import json
import re

import pytest

from setup import agent_setup
from tools import deploy_flow

FILES = sorted(agent_setup.TOOLS.glob("*.yaml"))
FLOWS = {flow["name"]: flow for flow in (deploy_flow.load(f.stem) for f in deploy_flow.FOLDER.glob("*.json"))}


@pytest.fixture(params=FILES, ids=lambda f: f.stem)
def tool(request):
    return request.param.read_text(encoding="utf-8")


def flow_inputs(tool):
    flow = FLOWS[re.search(r"\{\{flow:([^{}]+)\}\}", tool)[1]]
    schema = flow["flow"]["properties"]["definition"]["triggers"]["manual"]["inputs"]["schema"]
    return {key: p["title"] for key, p in schema["properties"].items()}, schema["required"]


def test_there_are_two_tools():
    assert [agent_setup.tool_schema(f).split(".")[-1] for f in FILES] == ["CheckDocument", "FileDocument"]


def test_a_tool_has_exactly_the_inputs_of_its_flow(tool):
    inputs = dict(re.findall(r"propertyName: (\w+)\n    name: (.+)", tool))
    assert inputs == flow_inputs(tool)[0]


def test_inputs_have_real_names():
    """With text_3, text_4, ... the AI put every value one input too early when one was left out (seen 2026-12-17)."""
    tool = next(f for f in FILES if f.stem == "file-document").read_text(encoding="utf-8")
    assert re.findall(r"propertyName: (\w+)\n    name", tool) == ["fileName", "documentType", "prices", "supplier", "stockNumber", "documentDate", "effectiveDate", "endDate", "currency", "revision", "checkCode"]


def test_the_agent_asks_only_for_required_inputs(tool):
    """Otherwise it would ask for all nine details, also when they are in the document."""
    _, required = flow_inputs(tool)
    blocks = re.split(r"\n  - kind: AutomaticTaskInput\n", tool.split("\noutputs:")[0])[1:]
    asked = [re.search(r"propertyName: (\w+)", b)[1] for b in blocks if "shouldPromptUser: false" not in b]
    assert asked == required


def test_tools_hold_no_ids(tool):
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}", tool)


def test_the_agent_does_not_ask_for_what_only_the_document_can_show():
    rules = json.loads((agent_setup.ROOT / "setup" / "requirements.json").read_text(encoding="utf-8"))
    line = next(x for x in (agent_setup.ROOT / "agent" / "instructions.md").read_text(encoding="utf-8").splitlines() if "Only the document itself" in x)
    words = {"revision": "revision", "effectiveDate": "effective date", "endDate": "end date"}
    assert {words[r["field"]] for r in rules if r["active"] and r["check"] == "Field present" and not r["canSupply"]} == {w for w in words.values() if w in line}


def test_the_instructions_use_the_tools_real_names():
    text = (agent_setup.ROOT / "agent" / "instructions.md").read_text(encoding="utf-8")
    for file in FILES:
        assert re.search(r"^modelDisplayName: (.+)$", file.read_text(encoding="utf-8"), re.M)[1] in text


def test_filing_needs_a_yes_that_shows_what_will_be_filed():
    """The platform asks, not the AI, and the question shows every input the tool is about to get (the check code says nothing to a person)."""
    text = next(f for f in FILES if f.stem == "file-document").read_text(encoding="utf-8")
    question = re.search(r"^confirmation:\n  activity: \|-\n    (.+)\n  mode: Strict$", text, re.M)[1]
    assert set(re.findall(r"propertyName: (\w+)\n    name", text)) - {"checkCode"} == set(re.findall(r"Topic\.Input\.(\w+)", question))


def test_the_question_covers_what_was_read_and_says_what_no_does():
    """Before 2026-12-17 it showed only what the person had typed, so a complete document was approved blind, and a plain no got silence."""
    text = next(f for f in FILES if f.stem == "file-document").read_text(encoding="utf-8")
    described = dict(re.findall(r"propertyName: (\w+)\n    name: .+\n    description: \"(.+)\"", text))
    assert all("as Check a document listed it" in words for name, words in described.items() if name not in ("fileName", "documentType", "prices", "checkCode"))
    assert "listed" not in described["prices"]  # about prices, only the person's own words count
    question = re.search(r"^    Shall I file .+$", text, re.M)[0]
    assert question.endswith(" Reply yes to file it. If you reply no, nothing is filed and you can tell me what should be different.")


def test_a_question_it_does_not_know_gets_help_not_the_default_text():
    """The default is "Sorry, I am not able to find a related topic", also for "How long is a card open?" (seen 2026-12-17)."""
    topic = (agent_setup.TOPICS / "fallback.yaml").read_text(encoding="utf-8")
    assert "kind: OnUnknownIntent" in topic and topic.count("kind: SendActivity") == 1
    assert "Check PL-014" in topic and "File PL-014" in topic and "Pricing" in topic
    assert agent_setup.topic_schema(agent_setup.TOPICS / "fallback.yaml") == "zhisong_DocumentIntakeAgent.topic.Fallback"


def test_a_topic_is_created_once_and_then_updated():
    class Fake:
        def __init__(self, rows): self.rows, self.calls = rows, []
        def find(self, *_): return self.rows
        def call(self, method, path, body=None, solution=False): self.calls.append((method, path, solution))
    for rows, want in (([], ("POST", "botcomponents", True)), ([{"botcomponentid": "x"}], ("PATCH", "botcomponents(x)", True))):
        dv = Fake(rows)
        agent_setup.save_topic(dv, agent_setup.TOPICS / "fallback.yaml", "bot")
        assert dv.calls == [want]


def bot(end, status, *messages):
    return {"synchronizationstatus": json.dumps({"lastFinishedPublishOperation": {
        "operationEnd": end, "status": status, "diagnosticDetails": [{"diagnosticList": [{"errorMessage": m} for m in messages]}]}})}


def test_a_failed_publish_is_reported_with_its_reasons():
    old = bot("1", "Failed", "old")
    assert agent_setup.publish_errors(old, old) == []  # still busy: this is the result of the time before
    assert agent_setup.publish_errors(old, bot("2", "Failed", "a", "a", "b")) == ["a", "b"]
    assert agent_setup.publish_errors(old, bot("2", "Succeeded")) == []
