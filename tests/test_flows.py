"""Rules every flow in flows/ must follow, and the tool that deploys them."""
import json
import re

import pytest

from tools import deploy_flow
from tools.dataverse import WrongEnvironment

FILES = sorted(deploy_flow.FOLDER.glob("*.json"))
FLOWS = {f.stem: deploy_flow.load(f.stem) for f in FILES}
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
    inputs = definition["triggers"].get("manual", {}).get("inputs", {}).get("schema", {}).get("properties", {})
    private = [key for key, p in inputs.items() if re.search("content|details|comment", p["title"], re.I)]
    trigger = re.compile("|".join([*(rf"triggerBody\(\)\?\['{key}'\]" for key in private), r"triggerBody\(\)(?!\?\[)"])) if private else None
    found = {n for n, a in actions.items() if a["type"] == "Workflow" or operation(a).startswith(CONTENT)}
    while True:
        more = {n for n, a in actions.items() if n not in found and (
            any(re.search(rf"(outputs|body|items)\('{re.escape(f)}'\)", own_text(a)) for f in found)
            or trigger and trigger.search(own_text(a)) and a["type"] not in NO_VALUES)}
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
    assert not re.findall(r"https?://(?!schema\.management\.azure\.com/|adaptivecards\.io/schemas/|make\.powerautomate\.com/|'|$)[^\"' ]+", text)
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
    if definition["triggers"].get("manual", {}).get("kind") in ("Button", "Skills"):
        last = [a for a in definition["actions"].values() if a["type"] == "Response"]
        assert len(last) == 1 == len([a for _, a, _ in walk(definition["actions"]) if a["type"] == "Response"])
        assert all({"Succeeded", "Failed", "TimedOut"} <= set(s) for s in last[0]["runAfter"].values())


def test_names_fit_together(definition):
    names = [n for n, _, _ in walk(definition["actions"])]
    assert len(names) == len(set(names))
    for name, action, beside in walk(definition["actions"]):
        assert set(action.get("runAfter", {})) <= beside, name
    assert set(re.findall(r"(?:outputs|body|items|actions|result)\('([^']+)'\)", json.dumps(definition))) <= set(names)
    assert set(re.findall(r"parameters\('([^']+)'\)", json.dumps(definition))) <= set(definition["parameters"])


def writes(action):
    """Anything that changes SharePoint."""
    call = action.get("inputs", {}).get("parameters", {}) if isinstance(action.get("inputs"), dict) else {}
    return call.get("parameters/method", "GET") != "GET" or operation(action).startswith(("Post", "Patch", "Delete", "Move", "Create"))


def test_intake_file_changes_nothing_before_it_has_claimed_the_file():
    steps = FLOWS["intake-file"]["flow"]["properties"]["definition"]["actions"]
    assert not [n for n, a, _ in walk(steps["Check"]["actions"]) if writes(a)]
    inside = steps["May_file"]["actions"]
    assert [n for n, a in inside.items() if not a["runAfter"]] == ["Claim"]
    assert "odata.etag" in inside["Claim"]["inputs"]["parameters"]["parameters/headers"]["IF-MATCH"]
    assert inside["Claim"]["inputs"]["retryPolicy"] == {"type": "none"}  # a repeated claim would lose to itself


def test_intake_file_marks_filed_only_after_reading_back():
    steps = FLOWS["intake-file"]["flow"]["properties"]["definition"]["actions"]["May_file"]["actions"]["File_it"]["actions"]
    assert steps["As_expected"]["runAfter"] == {"Read_back": ["Succeeded"]}
    assert list(steps["As_expected"]["actions"]) == ["Set_filed"]


def test_the_uploader_keeps_no_right_on_the_pricing_library():
    """The move takes the uploader's read right along. SharePoint then leaves "Limited Access" on the library, enough to read its file count."""
    definition = FLOWS["intake-file"]["flow"]["properties"]["definition"]["actions"]
    filed = definition["May_file"]["actions"]["Is_it_filed"]["actions"]
    step = filed["Was_it_Pricing"]
    assert step["expression"] == {"equals": ["@outputs('Library')?['name']", "Pricing"]}
    assert step["runAfter"] == {"Log_filed": ["Succeeded", "Failed", "TimedOut"]}
    call = step["actions"]["Forget_the_uploader"]["inputs"]["parameters"]
    assert call["parameters/uri"] == "_api/web/lists/getbytitle('Pricing')/roleassignments/getbyprincipalid(@{outputs('Item')?['body']?['Author']?['Id']})/deleteobject()"
    assert "Author/Id" in definition["Check"]["actions"]["Item"]["inputs"]["parameters"]["parameters/uri"]
    assert "Forget_the_uploader" not in json.dumps(definition["Outcome"])  # the file is filed, also when this step fails


def test_a_new_document_is_locked_before_anything_else():
    steps = FLOWS["intake-new-document"]["flow"]["properties"]["definition"]["actions"]["Process"]["actions"]
    changes = [n for n, a in steps.items() if writes(a)]
    assert changes[0] == "Lock" and steps["Lock"]["runAfter"] == {}

    def before(name):
        return {name}.union(*(before(n) for n in steps[name]["runAfter"])) if steps[name]["runAfter"] else {name}
    assert {"Lock", "Let_owners_in", "Let_uploader_read"} <= before("Content")


def test_everything_in_pricing_is_marked_confidential():
    """Also a price list in which the AI found no prices."""
    columns = next(a for n, a, _ in walk(FLOWS["intake-file"]["flow"]["properties"]["definition"]["actions"]) if n == "Columns")
    assert "'Pricing'), 'Confidential', 'Internal')" in json.dumps(columns)


def test_only_a_clear_false_means_no_prices():
    """Teams sends a ticked box as "True" and an untouched one as "false". Any other answer must count as prices."""
    actions = {n: a for n, a, _ in walk(FLOWS["intake-new-document"]["flow"]["properties"]["definition"]["actions"])}
    rule = actions["Says_it_has_prices"]["inputs"]
    assert rule.startswith("@and(not(contains(createArray('', 'false'), toLower(string(coalesce(")
    others = {n: a for n, a in actions.items() if n != "Says_it_has_prices" and not n.startswith("All_") and n != "Card"}
    assert not [n for n, a in others.items() if not {"actions", "cases"} & set(a) and "pricesTick" in json.dumps(a)]
    assert "outputs('Says_it_has_prices')" in actions["File"]["inputs"]["body"]["text_2"]


def test_a_failed_step_does_not_start_another_round():
    """A Do until goes on after a failed step, so every round counts as the last one until a new card is asked for."""
    process = FLOWS["intake-new-document"]["flow"]["properties"]["definition"]["actions"]["Process"]["actions"]
    round_ = process["Until_answered"]["actions"]
    first = next(n for n, a in round_.items() if not a["runAfter"])
    assert [n for n, a in round_.items() if not a["runAfter"]] == [first]
    assert round_[first]["inputs"] == {"name": "Finished", "value": True}
    sets = {n: a["inputs"]["value"] for n, a, _ in walk(round_) if a["type"] == "SetVariable" and a["inputs"]["name"] == "Finished"}
    assert list(sets.values()) == [True, False]


def test_a_run_that_went_wrong_ends_as_failed():
    wrong = FLOWS["intake-new-document"]["flow"]["properties"]["definition"]["actions"]["Something_went_wrong"]["actions"]
    end = [a for a in wrong.values() if a["type"] == "Terminate"]
    assert len(end) == 1 and end[0]["inputs"]["runStatus"] == "Failed"
    assert set(end[0]["runAfter"]["Mail_both"]) == {"Succeeded", "Failed", "TimedOut"}


def test_variables_only_get_fixed_values(definition):
    """The run history always shows a variable's value."""
    for name, action, _ in walk(definition["actions"]):
        if action["type"] in CANNOT_HIDE:
            assert "@" not in json.dumps(action["inputs"]), name


def test_the_person_comes_from_the_answer_not_from_what_was_typed():
    actions = {n: a for n, a, _ in walk(FLOWS["intake-new-document"]["flow"]["properties"]["definition"]["actions"])}
    assert actions["File"]["inputs"]["body"]["text_4"] == "@toLower(coalesce(outputs('Ask')?['body']?['Responder']?['Email'], ''))"


def test_connections_are_the_solutions_own(flow):
    for key, reference in flow["flow"]["properties"]["connectionReferences"].items():
        assert reference["connection"] == {"connectionReferenceLogicalName": deploy_flow.REFERENCES[key]}
        assert (reference["runtimeSource"] == "invoker") == (key == ASKER)
        child = flow["flow"]["properties"]["definition"]["triggers"].get("manual", {}).get("kind") == "Button"
        assert not child or reference["runtimeSource"] == "embedded"


ASKER = "shared_sharepointonline_asker"  # the SharePoint access of the person in the chat
AGENT_TOOLS = ("agent-check-document", "agent-file-document")


def file_steps():
    definition = FLOWS["intake-file"]["flow"]["properties"]["definition"]
    return definition, {n: a for n, a, _ in walk(definition["actions"])}


def test_an_open_rule_blocks_everybody_but_the_reviewer_who_accepts_it():
    definition, steps = file_steps()
    assert definition["triggers"]["manual"]["inputs"]["schema"]["properties"]["text_8"]["title"] == "Open requirements"
    assert steps["Rules_left"]["inputs"]["where"] == "@not(contains(outputs('Accepted_by_reviewer'), item()))"
    assert steps["Accepted_by_reviewer"]["inputs"].startswith("@if(and(equals(triggerBody()?['text_5'], 'reviewer')")
    assert steps["Needed"]["inputs"] == "@union(body('Names_not_met'), body('Rules_left'))"
    assert "empty(outputs('Needed'))" in steps["Decision"]["inputs"]["outcome"]


def test_every_caller_tells_intake_file_which_rules_are_open():
    for name in ("intake-new-document", "agent-file-document"):
        calls = [a for n, a, _ in walk(FLOWS[name]["flow"]["properties"]["definition"]["actions"])
                 if a["type"] == "Workflow" and a["inputs"]["host"]["workflowReferenceName"] == "{{flow:Intake - File}}"]
        assert calls and all(c["inputs"]["body"]["text_8"] == "@string(body('Titles_for_reviewer'))" for c in calls), name


def test_nobody_reviews_their_own_document():
    who = file_steps()[1]["May_this_person"]["inputs"]
    reviewer = who[who.index("'reviewer'"):]
    assert "not(outputs('Is_the_uploader'))" in reviewer and "outputs('Reviewer')" in reviewer
    assert "'In review'" in reviewer


def test_the_filed_row_names_what_the_reviewer_accepted():
    for name in ("Log_filed", "Log_failed"):
        assert "Accepted by the reviewer: " in file_steps()[1][name]["inputs"]["parameters"]["item/LogRules"]


def new_steps():
    return {n: a for n, a, _ in walk(FLOWS["intake-new-document"]["flow"]["properties"]["definition"]["actions"])}


def test_the_reviewer_decides_only_once_and_a_rejected_file_stays():
    steps = new_steps()
    assert "'In review'" in steps["Decision"]["inputs"] and "'handled'" in steps["Decision"]["inputs"]
    assert "outputs('Review_status')" in steps["Save_rejected"]["inputs"]["parameters"]["parameters/headers"]["IF-MATCH"]
    assert steps["Rejected_item"]["inputs"]["DIStatus"] == "Rejected"
    reject = steps["Reviewed"]["cases"]["Reject"]["actions"]
    assert not [n for n, a, _ in walk(reject) if a["type"] == "Workflow"]


def test_no_decision_without_a_reason():
    decision = new_steps()["Decision"]["inputs"]
    assert "if(empty(trim(string(coalesce(outputs('Review_data')?['comment'], '')))), 'none'" in decision


def test_a_reviewer_gets_read_only_and_one_reminder():
    steps = new_steps()
    assert "roledefid=1073741826" in steps["Let_reviewer_read"]["inputs"]["parameters"]["parameters/uri"]
    assert steps["Is_a_reminder_needed"]["expression"] == {"equals": ["@actions('Ask_reviewer')?['status']", "TimedOut"]}
    assert steps["Outcome_no_decision"]["inputs"]["tellOwner"] is True


def test_the_log_never_gets_a_quote():
    for file, flow in FLOWS.items():
        for name, step, _ in walk(flow["flow"]["properties"]["definition"]["actions"]):
            if step.get("inputs", {}) and isinstance(step["inputs"], dict) and step["inputs"].get("parameters", {}).get("table") == "Approval log":
                assert "quote" not in json.dumps(step["inputs"]).lower(), f"{file}: {name}"
    for name in ("Review_reasons", "AI_results"):
        assert "quote" not in json.dumps(new_steps()[name]["inputs"]).lower()


def test_every_column_a_flow_writes_exists_on_the_site():
    setup = (deploy_flow.FOLDER.parent / "setup" / "site_setup.ps1").read_text(encoding="utf-8")
    for file, flow in FLOWS.items():
        for name in set(re.findall(r"\b(?:DI[A-Z][a-z]\w+|Review[A-Z]\w+|Log[A-Z]\w+)(?=\W{1,3}:)", json.dumps(flow["flow"]["properties"]["definition"]["actions"]))):
            assert f"'{name}'" in setup or f"'{name.removesuffix('Id')}'" in setup, f"{file}: {name}"


def read_steps():
    definition = FLOWS["intake-read"]["flow"]["properties"]["definition"]
    return {n: a for n, a, _ in walk(definition["actions"])}


def test_the_three_prompt_calls_fit_into_the_time_callers_wait():
    """A calling flow gives up after 120 seconds."""
    prompts = [a for a in read_steps().values() if operation(a) == "aibuilderpredict_customprompt"]
    assert len(prompts) == 3 and sum(int(re.fullmatch(r"PT(\d+)S", a["limit"]["timeout"])[1]) for a in prompts) <= 110


def test_rules_are_only_checked_by_the_ai_when_the_type_has_some():
    steps = read_steps()
    assert steps["Are_there_AI_rules"]["expression"] == {"not": {"equals": ["@empty(body('AI_rules'))", True]}}
    call = steps["Are_there_AI_rules"]["actions"]["Check_requirements"]["inputs"]["parameters"]
    assert call["recordId"] == "{{prompt:DI Check requirements}}" and call["item/requestv2/rules"] == "@string(body('Rules_to_check'))"


def test_a_check_that_failed_never_counts_as_met():
    """No answer, an unknown word or "met" without a quote: all become unclear, and a person decides."""
    steps = read_steps()
    assert steps["Rules"]["runAfter"]["Are_there_AI_rules"] == ["Succeeded", "Failed", "TimedOut"]
    result = steps["Rules"]["inputs"]["select"]["result"]
    assert "'met'), not(empty(trim(coalesce(" in result and result.count("'unclear'") == 3


def test_who_decides_about_a_gap():
    where = read_steps()["Rules_for_a_reviewer"]["inputs"]["where"]
    assert "equals(item()?['check'], 'AI'), not(equals(item()?['result'], 'met'))" in where
    assert "equals(item()?['check'], 'Field present'), not(equals(item()?['canSupply'], true)), not(equals(item()?['result'], 'met'))" in where
    assert "equals(item()?['check'], 'Date'), equals(item()?['result'], 'not_met')" in where
    result = read_steps()["Result"]["inputs"]
    assert result["rules"] == "@body('Rules')" and result["needsReview"] == "@not(empty(body('Rules_for_a_reviewer')))"


def test_the_check_tool_tells_the_result_of_the_ai_rules():
    _, actions = agent_tool("agent-check-document")
    assert "'Rules: '" in actions["Text"]["inputs"] and "Rules" in actions["Text"]["runAfter"]


def agent_tool(name):
    definition = FLOWS[name]["flow"]["properties"]["definition"]
    return definition, {n: a for n, a, _ in walk(definition["actions"])}


def connection(action):
    return action["inputs"]["host"]["connectionName"] if action["type"] == "OpenApiConnection" else ""


@pytest.mark.parametrize("name", AGENT_TOOLS)
def test_an_agent_tool_opens_documents_only_as_the_person_who_asks(name):
    """Otherwise the agent would read a price list to somebody who can't open it."""
    definition, actions = agent_tool(name)
    sharepoint = {n: a for n, a in actions.items() if connection(a).startswith("shared_sharepointonline")}
    others = {n: a for n, a in sharepoint.items() if connection(a) != ASKER}
    assert any(operation(a).startswith("GetFileContent") for a in sharepoint.values())
    assert all(operation(a) == "PostItem" and a["inputs"]["parameters"]["table"] == "Approval log" for a in others.values())


def test_the_check_tool_writes_nothing():
    definition, actions = agent_tool("agent-check-document")
    assert not [n for n, a in actions.items() if a["type"] == "OpenApiConnection" and writes(a)]
    assert [a["inputs"]["host"]["workflowReferenceName"] for a in actions.values() if a["type"] == "Workflow"] == ["{{flow:Intake - Read}}"]
    assert list(FLOWS["agent-check-document"]["flow"]["properties"]["connectionReferences"]) == [ASKER]


@pytest.mark.parametrize("name", AGENT_TOOLS)
def test_not_found_and_no_access_give_the_same_answer(name):
    assert json.dumps(agent_tool(name)[0]).count("I can't find a document with that name that you can open.".replace("'", "''")) == 1


def test_the_file_tool_takes_the_person_from_the_sign_in():
    definition, actions = agent_tool("agent-file-document")
    assert connection(actions["Me"]) == ASKER and "_api/web/currentuser" in actions["Me"]["inputs"]["parameters"]["parameters/uri"]
    assert "outputs('Me')" in actions["Person"]["inputs"]["email"]
    body = actions["File"]["inputs"]["body"]
    assert (body["text_4"], body["text_5"]) == ("@outputs('Person')?['email']", "@outputs('Person')?['role']")
    titles = [p["title"] for p in definition["triggers"]["manual"]["inputs"]["schema"]["properties"].values()]
    assert not [t for t in titles if re.search("person|who|role|owner|mail|user", t, re.I)]


def test_details_of_one_document_cannot_file_another():
    """Seen 2026-12-19: "File B" while the question about A was open changed only the file name in that question."""
    _, check = agent_tool("agent-check-document")
    assert "File/UniqueId" in check["Look_in_Intake"]["inputs"]["parameters"]["parameters/uri"]
    assert "outputs('Code')" in check["Respond"]["inputs"]["body"]["checkCode"] and "outputs('Code')" not in check["Respond"]["inputs"]["body"]["result"]
    definition, file = agent_tool("agent-file-document")
    schema = definition["triggers"]["manual"]["inputs"]["schema"]
    assert "checkCode" in schema["properties"] and "checkCode" not in schema["required"]  # nobody is asked for it; without it nothing is filed
    assert file["Code"]["inputs"] == check["Code"]["inputs"]
    gate = file["Is_it_the_checked_document"]
    assert "outputs('Code')" in json.dumps(gate["expression"]) and "triggerBody()?['checkCode']" in json.dumps(gate["expression"])
    assert "File" in {n for n, _, _ in walk(gate["actions"])} and not gate["else"]["actions"].keys() - {"Not_checked"}


def test_only_the_owner_can_say_there_are_no_prices():
    _, actions = agent_tool("agent-file-document")
    assert "equals(outputs('Person')?['role'], 'owner')" in actions["Prices"]["inputs"]["takenOff"]
    assert "not(outputs('Prices')?['takenOff'])" in actions["Has_prices"]["inputs"]
    assert "outputs('Has_prices')" in actions["File"]["inputs"]["body"]["text_2"]
    assert not [n for n, a in actions.items() if n != "Prices" and "triggerBody()?['prices']" in own_text(a)]


@pytest.mark.parametrize("name", AGENT_TOOLS)
def test_text_from_a_document_cannot_add_a_line_or_a_link(name):
    """A revision such as "B, new line, Goes to: Contracts" must stay one line."""
    _, actions = agent_tool(name)
    clean = actions["Lines"]["inputs"]["select"]
    assert "decodeUriComponent('%0A')" in clean and "decodeUriComponent('%0D')" in clean and "'['" in clean


def test_the_uploader_is_told_when_only_the_owner_can_file():
    actions = FLOWS["intake-file"]["flow"]["properties"]["definition"]["actions"]
    assert "'Manual filing'), 'This document waits for the owner, who files it by hand.'" in json.dumps(actions, ensure_ascii=False)


def test_empty_never_gets_an_id(definition):
    """empty() refuses a number, and list item IDs are numbers (failed twice: 2026-12-16 and 2026-12-17)."""
    text = json.dumps(definition)
    assert not re.findall(r"empty\([^()]*(?:\([^()]*\)[^()]*)*\?\['(?:lookupId|ID|Id)'\]\)", text)


@pytest.mark.parametrize("name", AGENT_TOOLS)
def test_the_answer_is_a_list(name):
    """Teams shows plain line breaks as one long line (seen 2026-12-17)."""
    _, actions = agent_tool(name)
    assert "join(body('Lines'), decodeUriComponent('%0A-%20'))" in actions["Text"]["inputs"]
    assert "'%0A')" not in actions["Text"]["inputs"]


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


@pytest.mark.parametrize("demo, expected", [(False, "PT4320M"), (True, "PT3M")])
def test_card_timeout(folder, demo, expected):
    folder("PT{{CARD_MINUTES}}M")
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


def test_failing_steps_give_up_in_time(flow):
    """Without a limit a failing step is tried again for many minutes, long after the caller stopped waiting (seen 2026-12-16)."""
    for name, action, _ in walk(flow["flow"]["properties"]["definition"]["actions"]):
        if action["type"] == "OpenApiConnection":
            policy = action["inputs"].get("retryPolicy")
            assert policy in ({"type": "none"}, {"type": "fixed", "count": 1, "interval": "PT5S"}), name
