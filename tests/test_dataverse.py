"""Tests for tools/dataverse.py: nothing may be written to any environment but the demo's."""
import pytest
import requests

from tools.dataverse import Dataverse, WrongEnvironment, confirm_environment

SETTINGS = {"TENANT_ID": "tenant-1", "ENVIRONMENT_ID": "env-1"}


def test_expected_environment_is_accepted():
    assert confirm_environment({"TenantId": "TENANT-1", "EnvironmentId": "env-1"}, SETTINGS) is None


@pytest.mark.parametrize("details", [{"TenantId": "tenant-2", "EnvironmentId": "env-1"}, {"TenantId": "tenant-1", "EnvironmentId": "env-2"}, {}])
def test_anything_else_is_refused(details):
    with pytest.raises(WrongEnvironment):
        confirm_environment(details, SETTINGS)


class FakeHttp:
    def __init__(self, failures):
        self.failures, self.calls = failures, 0

    def request(self, method, url, **_):
        self.calls += 1
        if self.calls <= self.failures:
            raise requests.ReadTimeout("no answer")
        reply = requests.Response()
        reply.status_code = 204
        return reply


def client(failures):
    dv = Dataverse.__new__(Dataverse)
    dv.base, dv.http = "https://example.invalid/", FakeHttp(failures)
    return dv


def test_a_repeatable_call_is_repeated_when_there_is_no_answer():
    dv = client(failures=2)
    dv.call("PATCH", "workflows(1)", {"statecode": 1})
    assert dv.http.calls == 3


def test_creating_is_never_repeated():
    dv = client(failures=1)
    with pytest.raises(requests.ReadTimeout):
        dv.call("POST", "workflows", {"name": "x"})
    assert dv.http.calls == 1
