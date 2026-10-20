"""Shared fixtures: make src importable with stubbed credentials."""

import os
import sys

SRC_DIR = os.path.join(os.path.dirname(__file__), "..", "src")

if os.path.abspath(SRC_DIR) not in sys.path:
    sys.path.insert(0, os.path.abspath(SRC_DIR))


def _stub_env():
    os.environ.setdefault("GROQ_API_KEY", "test-groq-key")
    os.environ.setdefault("TAVILY_API_KEY", "test-tavily-key")
    os.environ.setdefault("DISCORD_TOKEN", "test-discord-token")
    os.environ.setdefault("PERVERTED_OLD_MAN_CHANNEL_IDS", "123")
    os.environ.setdefault("MINECRAFT_SERVER_CHANNEL_ID", "456")
    os.environ.setdefault("WORKERS_AI_ACCOUNT_ID", "test-account")
    os.environ.setdefault("WORKERS_AI_API_KEY", "test-cf-key")


_stub_env()
