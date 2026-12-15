"""Tests for tools/envfile.py: the private settings file outside the repo."""
from tools import envfile


def test_set_value_replaces_existing_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A=1\nB=old\n", encoding="utf-8")
    envfile.set_value(env, "B", "new")
    assert envfile.read(env) == {"A": "1", "B": "new"}


def test_set_value_appends_missing_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A=1\n", encoding="utf-8")
    envfile.set_value(env, "B", "2")
    assert envfile.read(env) == {"A": "1", "B": "2"}


def test_read_ignores_comments_and_blank_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# note=1\n\nA=x=y\n", encoding="utf-8")
    assert envfile.read(env) == {"A": "x=y"}


def test_default_is_outside_the_repo():
    assert envfile.DEFAULT.parent.name == "document-intake-demo"
