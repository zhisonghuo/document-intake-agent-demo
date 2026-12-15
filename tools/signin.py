"""Sign in to the demo tenant with a device code, and hand out access tokens afterwards.

The user types the code in any browser and approves the permissions there. The sign-in is then kept
encrypted for this Windows user, outside the repo, so later scripts need no new code.

Usage: python tools/signin.py login     first sign-in: prints the address and the code
       python tools/signin.py status    tries SharePoint and Graph with the saved sign-in (read only)
From code: token("sharepoint" | "sharepoint-admin" | "graph")
"""
from __future__ import annotations

import sys
from pathlib import Path

import msal
import requests
from msal_extensions import FilePersistenceWithDataProtection, PersistedTokenCache

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import envfile  # noqa: E402

GRAPH = "https://graph.microsoft.com"


class WrongAccount(Exception):
    """Someone signed in, but not with the demo tenant's account."""


class SignInNeeded(Exception):
    """There is no usable saved sign-in: run 'python tools/signin.py login'."""


def confirm_account(claims: dict, tenant_id: str, upn: str) -> None:
    if claims.get("tid") != tenant_id or claims.get("preferred_username", "").lower() != upn.lower():
        raise WrongAccount("signed in with a different account or tenant; nothing was kept")


def forget_access_tokens(cache) -> None:
    """Drop the short-lived tokens, keep the sign-in. The token issued while the user is approving
    permissions can lack them, and would otherwise be reused for an hour."""
    for entry in list(cache.search("AccessToken")):
        cache.remove_at(entry)


def _resource(name: str, env: dict[str, str]) -> str:
    host = env["SITE_URL"].split("/sites/")[0]
    return {"graph": GRAPH, "sharepoint": host, "sharepoint-admin": host.replace(".sharepoint.", "-admin.sharepoint.")}[name]


def _app(env: dict[str, str]) -> msal.PublicClientApplication:
    cache = PersistedTokenCache(FilePersistenceWithDataProtection(str(envfile.DEFAULT.parent / "signin.cache")))
    return msal.PublicClientApplication(env["PNP_CLIENT_ID"], authority=f"https://login.microsoftonline.com/{env['TENANT_ID']}", token_cache=cache)


def token(name: str) -> str:
    env = envfile.read()
    app = _app(env)
    for account in app.get_accounts(env["OWNER_UPN"]):
        result = app.acquire_token_silent([f"{_resource(name, env)}/.default"], account=account)
        if result and "access_token" in result:
            return result["access_token"]
    raise SignInNeeded(SignInNeeded.__doc__)


def login() -> None:
    env = envfile.read()
    app = _app(env)
    flow = app.initiate_device_flow([f"{GRAPH}/.default"])
    if "user_code" not in flow:
        raise SignInNeeded(flow.get("error_description", "no code was given"))
    print(f"ADDRESS {flow['verification_uri']}\nCODE {flow['user_code']}\nMINUTES {flow['expires_in'] // 60}", flush=True)
    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        raise SignInNeeded(result.get("error_description", "sign-in failed").splitlines()[0])
    try:
        confirm_account(result.get("id_token_claims", {}), env["TENANT_ID"], env["OWNER_UPN"])
    except WrongAccount:
        for account in app.get_accounts():
            app.remove_account(account)
        raise
    forget_access_tokens(app.token_cache)
    print("RESULT signed in with the expected account", flush=True)


def status() -> None:
    """Read-only calls that prove each permission was really granted."""
    env = envfile.read()
    failed = []
    for label, name, path in (
        ("Graph users", "graph", "/v1.0/users?$top=1&$select=id"),
        ("Graph groups", "graph", "/v1.0/groups?$top=1&$select=id"),
        ("SharePoint", "sharepoint", "/_api/web?$select=Title"),
        ("SharePoint admin", "sharepoint-admin", "/_api/web?$select=Title"),
    ):
        reply = requests.get(_resource(name, env) + path, timeout=60,
                             headers={"Authorization": f"Bearer {token(name)}", "Accept": "application/json"})
        print(f"{label}: {'OK' if reply.ok else 'FAILED'} ({reply.status_code})", flush=True)
        failed += [] if reply.ok else [label]
    if failed:
        raise SignInNeeded("no access to: " + ", ".join(failed))


if __name__ == "__main__":
    try:
        {"login": login, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()
    except (WrongAccount, SignInNeeded) as problem:
        sys.exit(f"RESULT failed: {problem}")
