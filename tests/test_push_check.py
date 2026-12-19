"""Tests for tools/push_check.py: the gate that runs before every push, private or public.

All secrets here are fake and are put together at run time, so this file itself stays clean.
"""
import subprocess
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from tools.push_check import main

NO_REPLY = "1+someone@users.noreply.github.com"
FAKE_PASSWORD_LINE = "pass" + 'word = "' + "Summer" + '2027!xyz"\n'
FAKE_GITHUB_KEY = "gh" + "p_" + "aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY1zA3"


class Repo:
    def __init__(self, base: Path):
        self.dir = base / "repo"
        self.env = base / "private.env"
        self.deny = base / "denylist.txt"
        self.dir.mkdir()
        self.env.write_text("TENANT_ID=11112222-aaaa-bbbb-cccc-333344445555\nSITE_URL=https://quokkaville.example/sites/X\n", encoding="utf-8")
        self.deny.write_text("acme widgets\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Someone")
        self.git("config", "user.email", NO_REPLY)
        self.write("readme.md", "A clean file.\n")
        self.commit("first")

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.dir, check=True, capture_output=True)

    def write(self, name: str, text: str) -> None:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def check(self, *extra: str) -> int:
        return main(["--repo", str(self.dir), "--env", str(self.env), "--denylist", str(self.deny), *extra])


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_clean_repo_passes(repo, capsys):
    assert repo.check() == 0
    assert "SAFE TO PUSH" in capsys.readouterr().out


def test_password_in_file_blocks(repo, capsys):
    repo.write("config.py", FAKE_PASSWORD_LINE)
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert "config.py:1" in out and "2027!" not in out


def test_access_key_found_by_gitleaks_blocks(repo, capsys):
    repo.write("notes.txt", f"use {FAKE_GITHUB_KEY} here\n")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert "notes.txt" in out and "gitleaks" in out and FAKE_GITHUB_KEY not in out


def test_secret_deleted_in_later_commit_still_blocks(repo, capsys):
    repo.write("config.py", FAKE_PASSWORD_LINE)
    repo.commit("add")
    (repo.dir / "config.py").unlink()
    repo.commit("remove")
    assert repo.check() == 1
    assert "history" in capsys.readouterr().out


def test_key_deleted_in_later_commit_still_blocks(repo):
    repo.write("notes.txt", f"use {FAKE_GITHUB_KEY} here\n")
    repo.commit("add")
    (repo.dir / "notes.txt").unlink()
    repo.commit("remove")
    assert repo.check() == 1


@pytest.mark.parametrize("text", ["id 11112222-AAAA-bbbb-cccc-333344445555", "see QuokkaVille.example for more", "the quokkaville tenant"])
def test_env_value_blocks_and_is_not_printed(repo, capsys, text):
    repo.write("notes.md", f"{text}\n")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert "notes.md" in out and "private value" in out
    assert "11112222" not in out and "quokkaville" not in out.lower()


def test_ignore_marker_never_hides_a_private_value(repo):
    repo.write("notes.md", "the quokkaville tenant  # public-check: ignore\n")
    assert repo.check() == 1


def test_private_value_in_commit_message_blocks(repo, capsys):
    repo.write("a.md", "ok\n")
    repo.commit("setup for quokkaville")
    assert repo.check() == 1
    assert "commit message" in capsys.readouterr().out


def test_denylist_name_in_an_old_file_name_blocks(repo):
    repo.write("acme widgets.md", "ok\n")
    repo.commit("add")
    (repo.dir / "acme widgets.md").unlink()
    repo.commit("remove")
    assert repo.check() == 1


def test_personal_email_blocks(repo):
    repo.write("notes.md", "write to jane.doe" + "@" + "mailservice.com\n")
    assert repo.check() == 1


def test_made_up_and_technical_addresses_pass(repo):
    repo.write("notes.md", "mia@fenmarrow.example, x@odata.bind, someone@example.com\n")
    assert repo.check() == 0


def test_account_name_of_a_test_user_blocks_as_a_word_only(repo, capsys):
    repo.env.write_text("REVIEWER_UPN=zoe@quokkaville.example\n", encoding="utf-8")
    repo.write("ok.md", "Zoetrope and benzoene are ordinary words.\n")
    assert repo.check() == 0
    repo.write("tool.py", "people = {}\nowner, zoe = 1, 2\n")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert "tool.py:2: private value (REVIEWER_UPN)" in out and "ok.md" not in out


@pytest.mark.parametrize("which", ["env", "deny"])
def test_missing_denylist_or_env_blocks(repo, capsys, which):
    getattr(repo, which).unlink()
    assert repo.check() == 1
    assert "missing" in capsys.readouterr().out


def test_empty_denylist_blocks(repo):
    repo.deny.write_text("# nothing\n", encoding="utf-8")
    assert repo.check() == 1


def test_wrong_commit_email_blocks(repo, capsys):
    repo.git("config", "user.email", "jane@" + "client-company.com")
    repo.write("a.md", "ok\n")
    repo.commit("with the wrong identity")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert "commit email" in out and "client-company" not in out


def make_pdf(path: Path, text: str, author: str = "") -> None:
    pdf = canvas.Canvas(str(path))
    pdf.setAuthor(author)
    if text:
        pdf.drawString(72, 720, text)
    pdf.save()


def test_text_inside_pdf_is_checked(repo, capsys):
    make_pdf(repo.dir / "doc.pdf", "Prepared for Acme Widgets")
    assert repo.check() == 1
    assert "doc.pdf" in capsys.readouterr().out


def test_pdf_properties_are_checked(repo):
    make_pdf(repo.dir / "doc.pdf", "Clean text", author="Acme Widgets")
    assert repo.check() == 1


def test_unreadable_file_is_listed(repo, capsys):
    (repo.dir / "picture.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    make_pdf(repo.dir / "scan.pdf", "")
    assert repo.check() == 0
    out = capsys.readouterr().out
    assert "check by eye" in out and "picture.png" in out and "scan.pdf" in out


def test_utf16_text_is_read(repo):
    (repo.dir / "from_powershell.txt").write_text("the quokkaville tenant", encoding="utf-16")
    assert repo.check() == 1


def test_path_mode_checks_a_plain_folder(repo, tmp_path, capsys):
    export = tmp_path / "export"
    export.mkdir()
    (export / "Solution.xml").write_text("<City>Somewhere</City>", encoding="utf-8")  # public-check: ignore
    assert repo.check("--path", str(export)) == 1
    assert "Solution.xml:1" in capsys.readouterr().out
    (export / "Solution.xml").write_text("<City></City>", encoding="utf-8")
    assert repo.check("--path", str(export)) == 0


def test_missing_folder_blocks(repo, tmp_path):
    assert repo.check("--path", str(tmp_path / "nowhere")) == 1


def test_claude_co_author_line_is_allowed(repo):
    repo.write("a.md", "ok\n")
    repo.commit("add a\n\nCo-Authored-By: Claude <noreply" + "@" + "anthropic.com>")
    assert repo.check() == 0


def test_python_cache_is_not_scanned(repo):
    repo.write(".gitignore", "__pycache__/\n")
    repo.write("tests/__pycache__/x.pyc", f"use {FAKE_GITHUB_KEY} here\n")
    assert repo.check() == 0


def test_cache_file_that_was_committed_still_blocks(repo):
    repo.write("tests/__pycache__/x.pyc", f"use {FAKE_GITHUB_KEY} here\n")
    repo.commit("cache by mistake")
    assert repo.check() == 1


def test_only_tenant_addresses_give_a_tenant_word(repo):
    with repo.env.open("a", encoding="utf-8") as env:
        env.write("CHANNEL_ID=19:abcdef" + "@" + "thread.tacv2\nMIA_UPN=mia" + "@" + "wallabyco.onmicro" + "soft.com\n")
    repo.write("a.md", "a comment thread\n")
    assert repo.check() == 0
    repo.write("a.md", "the wallabyco tenant\n")
    assert repo.check() == 1
