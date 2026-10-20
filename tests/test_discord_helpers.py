"""Phase 04: Discord object helpers.

Seams under test: extract_role_names, resolve_roles, fetch_reply_context.
Stub Discord objects stand in for members, roles, and channels.
"""

import asyncio

import discord
import pytest

import discord_helpers


class Role:
    def __init__(self, name, is_default=False):
        self.name = name
        self.is_default = is_default


class CallableDefaultRole:
    def __init__(self, name, default):
        self.name = name
        self._default = default

    def is_default(self):
        return self._default


class Member:
    def __init__(self, roles):
        self.roles = roles


def test_role_names_excludes_everyone():
    member = Member([Role("@everyone", True), Role("Admin"), Role("Mod")])
    assert discord_helpers.extract_role_names(member) == ["Admin", "Mod"]


def test_role_names_empty_when_only_everyone():
    assert discord_helpers.extract_role_names(Member([Role("@everyone", True)])) == []


def test_role_names_callable_default_flag():
    member = Member([CallableDefaultRole("@everyone", True), Role("VIP")])
    assert discord_helpers.extract_role_names(member) == ["VIP"]


def test_role_names_missing_roles_is_unknown():
    assert discord_helpers.extract_role_names(object()) is None


def test_resolve_roles_prefers_primary():
    primary = Member([Role("A")])
    assert discord_helpers.resolve_roles(primary, Member([Role("B")])) == ["A"]


def test_resolve_roles_falls_back_when_unknown():
    assert discord_helpers.resolve_roles(object(), Member([Role("B")])) == ["B"]


def test_resolve_roles_none_when_both_unknown():
    assert discord_helpers.resolve_roles(object(), object()) is None


class StubMessage:
    def __init__(self, content, author):
        self.content = content
        self.author = author


class StubChannel:
    def __init__(self, message=None, error=None):
        self._message = message
        self._error = error

    async def fetch_message(self, message_id):
        assert message_id == 42
        if self._error is not None:
            raise self._error
        return self._message


def _not_found():
    response = type("Resp", (), {"status": 404, "reason": "Not Found"})()
    return discord.NotFound(response, "Unknown Message")


def test_fetch_reply_context_found():
    channel = StubChannel(StubMessage("hi there", "William#1"))
    assert asyncio.run(discord_helpers.fetch_reply_context(channel, 42)) == (
        "hi there",
        "William#1",
    )


def test_fetch_reply_context_not_found_gives_nones():
    channel = StubChannel(error=_not_found())
    assert asyncio.run(discord_helpers.fetch_reply_context(channel, 42)) == (None, None)


def test_fetch_reply_context_other_errors_propagate():
    channel = StubChannel(error=RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        asyncio.run(discord_helpers.fetch_reply_context(channel, 42))
