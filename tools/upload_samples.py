"""Copy the test documents to the 'Test samples' library of the demo site and check they arrived unchanged.

Files with the same name are replaced (older versions stay in the version history). Only owners can open
this library, and files there never start the intake flow.

Usage: python tools/upload_samples.py
"""
from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import envfile  # noqa: E402
from tools.signin import token  # noqa: E402

LIBRARY = "TestSamples"


def main() -> int:
    site = envfile.read()["SITE_URL"]
    folder = f"/sites/{site.rsplit('/', 1)[1]}/{LIBRARY}"
    headers = {"Authorization": f"Bearer {token('sharepoint')}", "Accept": "application/json"}
    with open(ROOT / "test-set" / "expected.csv", encoding="utf-8", newline="") as f:
        files = [ROOT / "test-set" / row["file"] for row in csv.DictReader(f)]
    wrong = 0
    for file in files:
        data = file.read_bytes()
        requests.post(f"{site}/_api/web/GetFolderByServerRelativeUrl('{folder}')/Files/add(url='{file.name}',overwrite=true)",
                      headers=headers, data=data, timeout=120).raise_for_status()
        back = requests.get(f"{site}/_api/web/GetFileByServerRelativeUrl('{folder}/{file.name}')/$value", headers=headers, timeout=120)
        back.raise_for_status()
        same = hashlib.sha256(back.content).digest() == hashlib.sha256(data).digest()
        wrong += not same
        print(f"{'OK   ' if same else 'DIFFERENT'} {file.name}")
    print(f"{len(files) - wrong} of {len(files)} uploaded unchanged")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
