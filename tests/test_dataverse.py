"""Tests for tools/dataverse.py: nothing may be written to any environment but the demo's."""
import pytest

from tools.dataverse import WrongEnvironment, confirm_environment

SETTINGS = {"TENANT_ID": "tenant-1", "ENVIRONMENT_ID": "env-1"}


def test_expected_environment_is_accepted():
    assert confirm_environment({"TenantId": "TENANT-1", "EnvironmentId": "env-1"}, SETTINGS) is None


@pytest.mark.parametrize("details", [{"TenantId": "tenant-2", "EnvironmentId": "env-1"}, {"TenantId": "tenant-1", "EnvironmentId": "env-2"}, {}])
def test_anything_else_is_refused(details):
    with pytest.raises(WrongEnvironment):
        confirm_environment(details, SETTINGS)
