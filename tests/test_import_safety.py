"""Phase 01: import safety.

Seams under test: module import (must not raise / exit without
credentials) and first use of settings (must still fail loudly).
"""

import importlib
import sys

import dotenv
import pytest


@pytest.fixture()
def no_dotenv(monkeypatch):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)


@pytest.fixture()
def scrubbed_env(monkeypatch):
    for key in (
        "GROQ_API_KEY",
        "TAVILY_API_KEY",
        "DISCORD_TOKEN",
        "PERVERTED_OLD_MAN_CHANNEL_IDS",
        "PERVERTED_OLD_MAN_CHANNEL_ID",
        "MINECRAFT_SERVER_CHANNEL_ID",
    ):
        monkeypatch.delenv(key, raising=False)


def _reload(name):
    sys.modules.pop(name, None)
    return importlib.import_module(name)


def test_responses_imports_without_keys(no_dotenv, scrubbed_env):
    _reload("responses")  # must not raise


def test_responses_first_use_still_fails_without_keys(no_dotenv, scrubbed_env):
    responses = _reload("responses")
    with pytest.raises(ValueError):
        _ = responses.CHAT_MODEL


def test_main_imports_without_env(no_dotenv, scrubbed_env):
    _reload("responses")
    _reload("main")  # must not raise SystemExit


def test_main_channel_ids_still_fail_without_env(no_dotenv, scrubbed_env):
    _reload("responses")
    main = _reload("main")
    with pytest.raises(SystemExit):
        _ = main.PervertedOldMan_Channels
