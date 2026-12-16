"""Rules every flow in flows/ must follow, and the tool that deploys them."""
import json
import re

import pytest

from tools import deploy_flow
from tools.dataverse import WrongEnvironment

FILES = sorted(deploy_flow.FOLDER.glob("*.json"))
FLOWS = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in FILES}
CONTENT = ("GetFileContent", "aibuilderpredict", "PostCardAndWaitForResponse")
CANNOT_HIDE = ("InitializeVariable", "SetVariable", "AppendToArrayVariable", "AppendToStringVariable")
NO_VALUES = ("If", "Scope", "Switch", "Foreach", "Until")  # these show no values of their own in the run history


def walk(actions):
    """(name, action, names of the actions beside it), at every level."""
    for name, action in actions.items():
        yield name, action, set(actions)
        branches = [action, action.get("else", {}), action.get("default", {}), *action.get("cases", {}).values()]
        for branch in branches:
            yield from walk(branch.get("actions", {}))


def own_text(action):
    """The action without the actions inside it."""
    return json.dumps({k: v for k, v in action.items() if k not in ("actions", "else", "cases", "default", "runAfter")})


def operation(action):
    inputs = action.get("inputs")
    return inputs.get("host", {}).get("operationId", "") if isinstance(inputs, dict) else ""


def hidden(step):
    """Compose and Response only accept "inputs"; that hides their output as well (checked in a real run, 2026-12-16)."""
    wanted = {"inputs"} if step["type"] in ("Compose", "ParseJson", "Response") else {"inputs", "outputs"}
    return set(step.get("runtimeConfiguration", {}).get("secureData", {}).get("properties", [])) == wanted


def sensitive(definition):
    """Steps that hold document content, an AI answer or a card, or that use a step that does."""
    actions = {n: a for n, a, _ in walk(definition["actions"])}
    trigger = any("content" in p.get("title", "").lower() for p in definition["triggers"].get("manual", {}).get("inputs", {}).get("schema", {}).get("properties", {}).values())
    found = {n for n, a in actions.items() if a["type"] == "Workflow" or operation(a).startswith(CONTENT)}
    while True:
        more = {n for n, a in actions.items() if n not in found and (
            any(re.search(rf"(outputs|body|items)\('{re.escape(f)}'\)", own_text(a)) for f in found)
            or trigger and "triggerBody()" in own_text(a) and a["type"] not in NO_VALUES)}
        if not more:
            return found, trigger
        found |= more


@pytest.fixture(params=FLOWS, ids=str)
def flow(request):
    return FLOWS[request.param]


@pytest.fixture
def definition(flow):
    return flow["flow"]["properties"]["definition"]


def test_there_are_flows():
    assert FLOWS


def test_no_hardcoded_ids(flow):
    text = json.dumps(flow)
    assert not re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text, re.I)
    assert not re.findall(r"https?://(?!schema\.management\.azure\.com/)[^\"' ]+", text)
    assert not re.findall(r"[\w.+-]+@[\w-]+\.\w+", text)


def test_only_intake_file_moves_files(flow):
    moves = [n for n, a, _ in walk(flow["flow"]["properties"]["definition"]["actions"]) if re.search(r"movefile|moveto|copyfile|copyto", own_text(a), re.I)]
    assert not moves or flow["name"] == "Intake - File"


def test_sensitive_steps_are_secured(definition):
    found, trigger = sensitive(definition)
    assert not trigger or hidden(definition["triggers"]["manual"])
    for name, action, _ in walk(definition["actions"]):
        if name in found and action["type"] not in NO_VALUES:
            assert action["type"] not in CANNOT_HIDE, f"{name}: the run history always shows a variable's value"
            assert hidden(action), name


def test_every_flow_has_a_failure_path(definition):
    assert any({"Failed", "TimedOut"} <= set(states) for a in definition["actions"].values() for states in a.get("runAfter", {}).values())


def test_a_child_flow_always_answers(definition):
    """Without an answer the caller waits for two minutes and then learns nothing."""
    if definition["triggers"].get("manual", {}).get("kind") == "Button":
        last = [a for a in definition["actions"].values() if a["type"] == "Response"]
        assert len(last) == 1
        assert all({"Succeeded", "Failed", "TimedOut"} <= set(s) for s in last[0]["runAfter"].values())


def test_names_fit_together(definition):
    names = [n for n, _, _ in walk(definition["actions"])]
    assert len(names) == len(set(names))
    for name, action, beside in walk(definition["actions"]):
        assert set(action.get("runAfter", {})) <= beside, name
    assert set(re.findall(r"(?:outputs|body|items|actions|result)\('([^']+)'\)", json.dumps(definition))) <= set(names)
    assert set(re.findall(r"parameters\('([^']+)'\)", json.dumps(definition))) <= set(definition["parameters"])


def test_connections_are_the_solutions_own(flow):
    for api, reference in flow["flow"]["properties"]["connectionReferences"].items():
        assert reference["connection"] == {"connectionReferenceLogicalName": deploy_flow.REFERENCES[api]}
        child = flow["flow"]["properties"]["definition"]["triggers"].get("manual", {}).get("kind") == "Button"
        assert not child or reference["runtimeSource"] == "embedded"


class FakeDataverse:
    def __init__(self, existing=()):
        self.settings, self.existing, self.calls = {}, list(existing), []

    def find(self, table, select, where):
        return self.existing if table == "workflows" else []

    def call(self, method, path, body=None, solution=False):
        self.calls.append((method, path, body, solution))
        return {"_entity": "https://example.invalid/workflows(new-id)"}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy_flow, "FOLDER", tmp_path)
    return lambda text: (tmp_path / "demo.json").write_text(json.dumps({"name": "Demo", "description": "", "flow": {"a": text}}), encoding="utf-8")


def test_unfilled_placeholder_stops_deploy(folder):
    folder("{{NOT_KNOWN}}")
    dv = FakeDataverse()
    with pytest.raises(deploy_flow.Unfilled, match="NOT_KNOWN"):
        deploy_flow.deploy(dv, "demo")
    assert dv.calls == []


def test_a_child_flow_that_is_not_deployed_stops_deploy(folder):
    folder("{{flow:Intake - Read}}")
    dv = FakeDataverse()
    with pytest.raises(deploy_flow.Unfilled, match="Intake - Read"):
        deploy_flow.deploy(dv, "demo")
    assert dv.calls == []


@pytest.mark.parametrize("demo, expected", [(False, "P3D"), (True, "PT3M")])
def test_card_timeout(folder, demo, expected):
    folder("{{CARD_TIMEOUT}}")
    dv = FakeDataverse()
    assert deploy_flow.deploy(dv, "demo", demo) == "new-id"
    method, path, body, solution = dv.calls[0]
    assert (method, path, solution) == ("POST", "workflows", True)
    assert json.loads(body["clientdata"]) == {"a": expected}
    assert dv.calls[-1][2] == {"statecode": 1, "statuscode": 2}


def test_an_existing_flow_is_updated_not_copied(folder):
    folder("x")
    dv = FakeDataverse([{"workflowid": "old-id"}])
    assert deploy_flow.deploy(dv, "demo") == "old-id"
    assert {c[0] for c in dv.calls} == {"PATCH"}


def test_wrong_environment_stops_deploy(monkeypatch):
    def refuse():
        raise WrongEnvironment("no")
    monkeypatch.setattr(deploy_flow, "Dataverse", refuse)
    monkeypatch.setattr(deploy_flow, "deploy", lambda *_: pytest.fail("deployed anyway"))
    with pytest.raises(WrongEnvironment):
        deploy_flow.main(["intake-read"])
