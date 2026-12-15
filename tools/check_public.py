"""The text rules used by push_check.py: things that must never be published.

Covers tenant user names, tenant addresses, keys, passwords, personal e-mail addresses, publisher
contact details in a solution export, and the terms in a PRIVATE deny-list kept outside the repo.

Usage: python tools/check_public.py [--path .] [--denylist <file>]   (current text files only;
run tools/push_check.py before a push, it also covers the Git history)
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".superpowers", ".venv", "__pycache__", ".pytest_cache", "node_modules"}
IGNORE_MARKER = "public-check: ignore"  # for deliberate fake values in tests only
BINARY_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".mp4", ".ico", ".xlsx", ".docx"}

# Addresses that are made up (example.com, .example) or technical (@odata.bind, GitHub no-reply, Claude co-author).
ALLOWED_EMAIL = r"anthropic\.com\b|(?:[\w-]+\.)*(?:example|invalid|test|localhost)\b|example\.(?:com|org|net)\b|users\.noreply\.github\.com\b|github\.com\b|odata\.|microsoft\.dynamics\."

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("tenant user name", re.compile(r"[\w.+-]+@[\w-]+\.onmicrosoft\.com", re.I)),
    ("dataverse url", re.compile(r"[\w-]+\.crm\d*\.dynamics\.com", re.I)),
    ("sharepoint host", re.compile(r"[\w-]+\.sharepoint\.com", re.I)),
    ("function key", re.compile(r"[?&]code=[A-Za-z0-9_\-]{20,}={0,2}")),
    ("function key header", re.compile(r"x-functions-key[\"':=\s]+[A-Za-z0-9_\-]{20,}", re.I)),
    ("api key header", re.compile(r"ocp-apim-subscription-key[\"':=\s]+[0-9a-f]{32}", re.I)),
    ("client id/secret", re.compile(r"client[_-]?(?:secret|id)[\"'\s]*[:=][\"'\s]*[A-Za-z0-9_\-.~]{16,}", re.I)),
    ("token", re.compile(r"(?:refresh|access)[_-]?token[\"'\s]*[:=][\"'\s]*[A-Za-z0-9_\-.]{20,}", re.I)),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("password", re.compile(r"(?:password|passwd|pwd)[\"']?\s*[:=]\s*[\"'][^\"'\s<{$@][^\"'\s]{5,}[\"']", re.I)),
    ("password", re.compile(r"^\s*\w*(?:PASSWORD|SECRET)=[^\s<{$\"'][^\s]{5,}")),
    ("e-mail address", re.compile(rf"[\w.+-]+@(?!{ALLOWED_EMAIL})[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{{2,}}\b", re.I)),
    ("publisher contact detail", re.compile(r"<(City|County|Country|StateOrProvince|Line[123]|PostalCode|PostOfficeBox|Telephone[123]|Fax|Latitude|Longitude|PrimaryContactName|EMailAddress)(?:\s[^>]*)?>\s*[^<\s]", re.I)),
]

# The list of client names is shared with the earlier demo and lives outside every repo.
DEFAULT_DENYLIST = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ap-invoice-demo" / "denylist.txt"


def load_denylist(path: Path) -> list[str]:
    """Lower-case terms. Raises FileNotFoundError: a missing list must never look like a clean result."""
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line.lower() for line in lines if line and not line.startswith("#")]


def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            yield Path(dirpath) / name


def scan_name(name: str, deny: list[str]) -> list[str]:
    return [f"{name}: denylist term in file name"] if any(term in name.lower() for term in deny) else []


def scan_text(name: str, text: str, deny: list[str]) -> list[str]:
    """Hits as 'name:line: rule'. The text that matched is never included."""
    hits: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER in line:
            continue
        hits += [f"{name}:{lineno}: {rule}" for rule, pattern in RULES if pattern.search(line)]
        if any(term in line.lower() for term in deny):
            hits.append(f"{name}:{lineno}: denylist term")
    return hits


def scan(root: Path, deny: list[str]) -> list[str]:
    hits: list[str] = []
    for file in iter_files(root):
        rel = file.relative_to(root).as_posix()
        hits += scan_name(rel, deny)
        if file.suffix.lower() in BINARY_SUFFIXES:
            continue
        try:
            hits += scan_text(rel, file.read_text(encoding="utf-8"), deny)
        except (UnicodeDecodeError, OSError):
            continue
    return hits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--path", default=".", help="folder to scan")
    parser.add_argument("--denylist", default=str(DEFAULT_DENYLIST), help="private deny-list file")
    args = parser.parse_args(argv)

    hits = scan(Path(args.path).resolve(), load_denylist(Path(args.denylist)))
    for hit in hits:
        print(hit)
    print(f"{len(hits)} hit(s)" if hits else "clean")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
