"""The one safety check before any push. Exit code 0 = safe, 1 = do not push.

Checks the files AND every version in the Git history, because making a repo public also publishes
its old commits. Looks for passwords, keys, tenant details, client names and the real values from
the private .env. It prints where a problem is, never the value itself.

Usage: python tools/push_check.py                  this repo, history included
       python tools/push_check.py --path <folder>  a plain folder, e.g. a solution export
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pypdfium2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import check_public, envfile  # noqa: E402

NO_REPLY = "@users.noreply.github.com"


class CheckFailed(Exception):
    """The check itself could not run. That blocks the push like a hit does."""


def private_terms(env_path: Path) -> dict[str, re.Pattern[str]]:
    """Key name -> what to look for: the whole value, its host or domain, the tenant's own name, and as a whole word
    the account name in front of an @."""
    terms: dict[str, re.Pattern[str]] = {}
    for key, value in envfile.read(env_path).items():
        found = {value}
        host = account = ""
        if value.lower().startswith("http"):
            host = re.sub(r"^https?://", "", value, flags=re.I).split("/")[0]
        elif "@" in value:
            account, host = value.lower().split("@", 1)
        if host:
            found.add(host)
        if host and ("://" in value or host.lower().endswith(".onmicrosoft.com")):
            found.add(host.split(".")[0])
        looks = [re.escape(t.lower()) for t in sorted(found) if len(t) >= 4]
        if account:
            looks.append(rf"(?<![a-z0-9]){re.escape(account)}(?![a-z0-9])")
        if looks:
            terms[key] = re.compile("|".join(looks))
    return terms


def read_text(name: str, data: bytes) -> str | None:
    """The text of a file, or None when a person has to look at it."""
    if name.lower().endswith(".pdf"):
        try:
            pdf = pypdfium2.PdfDocument(data)
            pages = "\n".join(page.get_textpage().get_text_range() for page in pdf)
            properties = "\n".join(str(v) for v in pdf.get_metadata_dict().values())
        except pypdfium2.PdfiumError:
            return None
        return f"{pages}\n{properties}" if pages.strip() else None
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


class Checker:
    def __init__(self, deny: list[str], private: dict[str, re.Pattern[str]]):
        self.deny, self.private = deny, private
        self.hits: list[str] = []
        self.by_eye: list[str] = []

    def private_values(self, where: str, text: str) -> None:
        low = text.lower()
        for key, look in self.private.items():
            hit = look.search(low)
            if hit:
                self.hits.append(f"{where}:{low.count(chr(10), 0, hit.start()) + 1}: private value ({key})")

    def name(self, name: str, where: str = "") -> None:
        self.hits += [where + hit for hit in check_public.scan_name(name, self.deny)]

    def text(self, where: str, text: str) -> None:
        self.hits += check_public.scan_text(where, text, self.deny)
        self.private_values(where, text)

    def file(self, where: str, data: bytes) -> None:
        text = read_text(where, data)
        if text is None:
            self.by_eye.append(where)
            self.private_values(where, data.decode("utf-8", errors="ignore"))  # raw bytes, in case
        else:
            self.text(where, text)


def git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    done = subprocess.run(["git", *args], cwd=repo, input=data, capture_output=True)
    if done.returncode:
        raise CheckFailed(f"git {args[0]} failed")
    return done.stdout


def check_files(root: Path, checker: Checker) -> int:
    files = list(check_public.iter_files(root))
    for file in files:
        rel = file.relative_to(root).as_posix()
        checker.name(rel)
        checker.file(rel, file.read_bytes())
    return len(files)


def check_history(repo: Path, checker: Checker) -> int:
    """Every stored file version, old file name, commit message and commit address, on all branches."""
    log = git(repo, "log", "--all", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x01").decode("utf-8", "replace")
    commits = [c.strip("\n") for c in log.split("\x01") if c.strip("\n")]
    for commit in commits:
        sha, author, author_mail, committer, committer_mail, message = commit.split("\x00", 5)
        checker.text(f"commit message {sha[:7]}", f"{author} {committer}\n{message}")
        if not (author_mail.endswith(NO_REPLY) and committer_mail.endswith(NO_REPLY)):
            checker.hits.append(f"commit {sha[:7]}: commit email is not the GitHub no-reply address")

    names = git(repo, "log", "--all", "-m", "--format=", "--name-only", "-z").decode("utf-8", "replace")
    for name in sorted({n.strip("\n") for n in names.split("\x00")} - {""}):
        checker.name(name, "history: ")

    listed = git(repo, "rev-list", "--objects", "--all").decode("utf-8", "replace").splitlines()
    paths = dict(line.split(" ", 1) for line in listed if " " in line)
    if paths:
        stream = git(repo, "cat-file", "--batch", data=("\n".join(paths) + "\n").encode())
        pos = 0
        for sha, name in paths.items():
            end = stream.index(b"\n", pos)
            _, kind, size = stream[pos:end].split()
            data = stream[end + 1:end + 1 + int(size)]
            pos = end + 2 + int(size)
            if kind == b"blob":
                checker.file(f"history {sha[:7]} {name}", data)
    return len(commits)


def gitleaks_path() -> str:
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    found = shutil.which("gitleaks") or next((str(p) for p in packages.glob("Gitleaks.Gitleaks*/gitleaks.exe")), None)
    if not found:
        raise CheckFailed("gitleaks is missing (winget install Gitleaks.Gitleaks)")
    return found


def check_gitleaks(mode: str, root: Path, checker: Checker) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        done = subprocess.run(
            [gitleaks_path(), mode, ".", "--redact", "--no-banner", "--ignore-gitleaks-allow", "--exit-code", "3",
             "--report-format", "json", "--report-path", str(report)], cwd=root, capture_output=True)
        if done.returncode not in (0, 3) or not report.exists():
            raise CheckFailed(f"gitleaks {mode} did not run")
        for leak in json.loads(report.read_text(encoding="utf-8") or "[]") or []:
            if mode == "dir" and check_public.SKIP_DIRS & set(Path(leak["File"]).parts):
                continue  # caches and tool folders; anything committed is found in the history
            commit = f" (history {leak['Commit'][:7]})" if leak.get("Commit") else ""
            checker.hits.append(f"{leak['File']}:{leak['StartLine']}: gitleaks {leak['RuleID']}{commit}")


def run(args: argparse.Namespace) -> Checker:
    for label, path in (("deny-list", args.denylist), ("private .env", args.env)):
        if not Path(path).is_file():
            raise CheckFailed(f"the {label} is missing")
    deny, private = check_public.load_denylist(Path(args.denylist)), private_terms(Path(args.env))
    if not deny or not private:
        raise CheckFailed("the deny-list or the private .env is empty")
    root = Path(args.path or args.repo).resolve()
    if not root.is_dir():
        raise CheckFailed("the folder to check is missing")

    checker = Checker(deny, private)
    count = check_files(root, checker)
    check_gitleaks("dir", root, checker)
    commits = 0
    if not args.path:
        commits = check_history(root, checker)
        check_gitleaks("git", root, checker)
    print(f"checked: {count} files, {commits} commits, {len(deny)} deny-list terms, {len(private)} private settings")
    return checker


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--path", help="check a plain folder instead of the repo")
    parser.add_argument("--denylist", default=str(check_public.DEFAULT_DENYLIST))
    parser.add_argument("--env", default=str(envfile.DEFAULT))
    try:
        checker = run(parser.parse_args(argv))
    except CheckFailed as problem:
        print(f"DO NOT PUSH: the check could not finish: {problem}")
        return 1
    for where in checker.by_eye:
        print(f"check by eye: {where}")
    for hit in dict.fromkeys(checker.hits):
        print(f"PROBLEM  {hit}")
    print("DO NOT PUSH" if checker.hits else "SAFE TO PUSH")
    return 1 if checker.hits else 0


if __name__ == "__main__":
    sys.exit(main())
