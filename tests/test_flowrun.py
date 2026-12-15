"""Tests for tools/flowrun.py."""
import requests

from tools.flowrun import read_outputs


def reply(text):
    answer = requests.Response()
    answer.status_code, answer._content = 200, text.encode()
    return answer


def test_json_outputs_are_read():
    assert read_outputs(reply('{"body": {"code": 100}}')) == {"body": {"code": 100}}


def test_outputs_that_are_not_json_are_kept_as_text():
    assert read_outputs(reply("Bot hasn't been installed")) == {"text": "Bot hasn't been installed"}
