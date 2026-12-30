import asyncio

import pytest

import main


class FakeAuthor:
    def __init__(self, user_id: int, name: str = "user", roles=None):
        self.id = user_id
        self.name = name
        self.display_name = name
        self.roles = roles or []

    def __str__(self):
        return self.name


class FakeChannel:
    def __init__(self, channel_id: int, name: str = "chan"):
        self.id = channel_id
        self.name = name
        self.sent = []

    async def send(self, text):
        self.sent.append(text)

    def __str__(self):
        return self.name

    def typing(self):
        class _T:
            async def __aenter__(self_non):
                return self_non

            async def __aexit__(self_non, exc_type, exc, tb):
                return False

        return _T()


class FakeGuild:
    def __init__(self, guild_id: int = 1):
        self.id = guild_id


class FakeMessage:
    def __init__(self, content, author, channel, guild=None, reference=None, msg_id=1):
        self.content = content
        self.author = author
        self.channel = channel
        self.guild = guild or FakeGuild()
        self.reference = reference
        self.id = msg_id


class FakeRef:
    def __init__(self, message_id):
        self.message_id = message_id


class FakeOriginal:
    def __init__(self, content, author):
        self.content = content
        self.author = author


@pytest.fixture
def bot_env(monkeypatch):
    sent = []

    async def fake_send_message(message, user_message, replied_content, replied_author, username, **kwargs):
        sent.append({
            "user_message": user_message,
            "replied_content": replied_content,
            "replied_author": replied_author,
            "username": username,
            **kwargs,
        })

    bot_user = object()
    monkeypatch.setattr(main, "send_message", fake_send_message)
    monkeypatch.setattr(main, "_MESSAGE_BUFFER", None)
    monkeypatch.setattr(
        main,
        "get_startup",
        lambda: {"PervertedOldMan_Channels": {100}, "Message_Batch_Delay_Seconds": 0.03},
    )
    main.client._connection.user = bot_user
    return {"sent": sent, "bot_user": bot_user}


def test_batches_two_quick_messages_same_user_channel(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: ["r"])
        monkeypatch.setattr(main.discord_helpers, "fetch_message_or_none", lambda c, i: asyncio.sleep(0, result=None))

        await main.on_message(FakeMessage("hello", author, channel))
        await asyncio.sleep(0.01)
        await main.on_message(FakeMessage("there", author, channel))
        await asyncio.sleep(0.06)
        assert len(bot_env["sent"]) == 1
        assert bot_env["sent"][0]["user_message"] == "hello\n\nthere"
        assert bot_env["sent"][0]["username"] == "alice"

    asyncio.run(run())


def test_different_users_not_batched(bot_env, monkeypatch):
    async def run():
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])
        await main.on_message(FakeMessage("a", FakeAuthor(10, "alice"), channel))
        await main.on_message(FakeMessage("b", FakeAuthor(11, "bob"), channel))
        await asyncio.sleep(0.06)
        assert len(bot_env["sent"]) == 2
        texts = sorted(x["user_message"] for x in bot_env["sent"])
        assert texts == ["a", "b"]

    asyncio.run(run())


def test_same_user_different_channels_not_batched(bot_env, monkeypatch):
    async def run():
        monkeypatch.setattr(
            main, "get_startup", lambda: {"PervertedOldMan_Channels": {100, 101}, "Message_Batch_Delay_Seconds": 0.03}
        )
        author = FakeAuthor(10, "alice")
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])
        await main.on_message(FakeMessage("a", author, FakeChannel(100)))
        await main.on_message(FakeMessage("b", author, FakeChannel(101)))
        await asyncio.sleep(0.06)
        assert len(bot_env["sent"]) == 2

    asyncio.run(run())


def test_filler_and_ignore_not_buffered(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])
        await main.on_message(FakeMessage("!ignore hi", author, channel))
        await main.on_message(FakeMessage("umm", author, channel))
        await asyncio.sleep(0.05)
        assert bot_env["sent"] == []

    asyncio.run(run())


def test_prohibited_triggers_immediate_refusal_and_not_buffered(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])
        await main.on_message(FakeMessage("my girlfriend knows prodeh", author, channel))
        await asyncio.sleep(0.05)
        assert bot_env["sent"] == []
        assert channel.sent == [
            "Sorry, your message cannot contain prohibited words 'gf'/'girlfriend' and 'prodeh'."
        ]

    asyncio.run(run())


def test_reply_to_other_user_ignored(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])

        async def fake_fetch(c, i):
            return FakeOriginal("hi", FakeAuthor(99, "bob"))

        monkeypatch.setattr(main.discord_helpers, "fetch_message_or_none", fake_fetch)
        msg = FakeMessage("reply", author, channel, reference=FakeRef(5))
        await main.on_message(msg)
        await asyncio.sleep(0.05)
        assert bot_env["sent"] == []

    asyncio.run(run())


def test_reply_to_bot_passes_first_context(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])

        async def fake_fetch(c, i):
            return FakeOriginal("old bot msg", bot_env["bot_user"])

        monkeypatch.setattr(main.discord_helpers, "fetch_message_or_none", fake_fetch)
        await main.on_message(FakeMessage("first", author, channel, reference=FakeRef(5)))
        await main.on_message(FakeMessage("second", author, channel))
        await asyncio.sleep(0.06)
        assert len(bot_env["sent"]) == 1
        assert bot_env["sent"][0]["user_message"] == "first\n\nsecond"
        assert bot_env["sent"][0]["replied_content"] == "old bot msg"

    asyncio.run(run())


def test_missing_replied_to_bot_message_is_not_buffered(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])

        async def fake_fetch(c, i):
            return None

        monkeypatch.setattr(main.discord_helpers, "fetch_message_or_none", fake_fetch)
        msg = FakeMessage("reply", author, channel, reference=FakeRef(5))
        await main.on_message(msg)
        await asyncio.sleep(0.05)
        assert bot_env["sent"] == []

    asyncio.run(run())



def test_sliding_window_resets_delay(bot_env, monkeypatch):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        monkeypatch.setattr(main.discord_helpers, "extract_role_names", lambda a: [])
        await main.on_message(FakeMessage("one", author, channel))
        await asyncio.sleep(0.02)
        await main.on_message(FakeMessage("two", author, channel))
        await asyncio.sleep(0.02)
        assert bot_env["sent"] == []
        await main.on_message(FakeMessage("three", author, channel))
        await asyncio.sleep(0.05)
        assert len(bot_env["sent"]) == 1
        assert bot_env["sent"][0]["user_message"] == "one\n\ntwo\n\nthree"

    asyncio.run(run())


def test_message_batch_delay_default_and_fallback(monkeypatch):
    import json

    original_open = open

    def fake_open(path, *a, **k):
        if str(path).endswith("config.json"):
            import io

            return io.StringIO(json.dumps({"minecraft": {}}))
        return original_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    assert main._load_message_batch_delay_seconds() == 3.0


class FakeThreadChannel(FakeChannel):
    def __init__(self, channel_id: int, parent_id: int, name: str = "thread"):
        super().__init__(channel_id, name)
        self.parent_id = parent_id


def test_thread_under_allowed_parent_channel_is_processed(bot_env):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeThreadChannel(555, 100)
        await main.on_message(FakeMessage("hello", author, channel))
        await asyncio.sleep(0.06)
        assert len(bot_env["sent"]) == 1
        assert bot_env["sent"][0]["user_message"] == "hello"

    asyncio.run(run())


def test_reference_without_message_id_is_dropped(bot_env):
    async def run():
        author = FakeAuthor(10, "alice")
        channel = FakeChannel(100)
        msg = FakeMessage("reply", author, channel, reference=FakeRef(None))
        await main.on_message(msg)
        await asyncio.sleep(0.05)
        assert bot_env["sent"] == []

    asyncio.run(run())
