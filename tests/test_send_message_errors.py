"""send_message must never raise out of its error handlers."""

import asyncio
import types

import discord

import main


def _forbidden():
    resp = types.SimpleNamespace(status=403, reason="Forbidden")
    return discord.errors.Forbidden(
        resp, "403 Forbidden (error code: 50001): Missing Access"
    )


class FailingChannel:
    def __init__(self, exc):
        self.exc = exc
        self.sent = []

    async def send(self, text):
        self.sent.append(text)
        raise self.exc


class OkChannel:
    def __init__(self):
        self.sent = []

    async def send(self, text):
        self.sent.append(text)


class FakeTarget:
    def __init__(self, channel):
        self.channel = channel


def _patch_response(monkeypatch):
    monkeypatch.setattr(main, "get_response", lambda *a, **k: "the answer")


def test_send_message_swallows_failing_fallback_send(monkeypatch):
    channel = FailingChannel(RuntimeError("boom"))
    _patch_response(monkeypatch)

    async def run():
        await main.send_message(FakeTarget(channel), "hi", None, None, "alice")

    asyncio.run(run())
    # The primary send and the fallback send were both attempted, both raised.
    assert len(channel.sent) == 2


def test_send_message_forbidden_fallback_also_forbidden(monkeypatch):
    channel = FailingChannel(_forbidden())
    _patch_response(monkeypatch)

    async def run():
        await main.send_message(FakeTarget(channel), "hi", None, None, "alice")

    asyncio.run(run())
    assert len(channel.sent) == 2


def test_send_message_success(monkeypatch):
    channel = OkChannel()
    _patch_response(monkeypatch)

    async def run():
        await main.send_message(FakeTarget(channel), "hi", None, None, "alice")

    asyncio.run(run())
    assert channel.sent == ["the answer"]
