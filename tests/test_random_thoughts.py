"""Random-thoughts scheduler: channel pick, dedupe, and loop resilience."""

import asyncio
import contextlib

import pytest

import random_thoughts
import responses


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, text):
        self.sent.append(text)


class FakeClient:
    def __init__(self, channels):
        self._channels = channels

    def get_channel(self, cid):
        return self._channels.get(cid)


def _groq_reply(text, calls):
    """Build a settings dict whose groq_client answers with `text`."""

    class _Message:
        def __init__(self):
            self.content = text

    class _Choice:
        def __init__(self):
            self.message = _Message()

    class _Resp:
        def __init__(self):
            self.choices = [_Choice()]

    class _Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return _Resp()

    class _Chat:

        def __init__(self) -> None:
            self.completions = _Completions()

    class _Groq:

        def __init__(self) -> None:
            self.chat = _Chat()

    return {
        "groq_client": _Groq(),
        "CHAT_MODEL": "test/model",
        "MAX_TOKENS": 100,
        "TEMPERATURE": 0.7,
    }


@pytest.fixture(autouse=True)
def clean_last_thought():
    random_thoughts._LAST_THOUGHT = None
    yield
    random_thoughts._LAST_THOUGHT = None


def test_posts_to_random_channel(monkeypatch):
    calls = []
    monkeypatch.setattr(
        responses, "get_settings", lambda: _groq_reply("Forty years of teaching and I still lose my reading glasses.", calls)
    )
    monkeypatch.setattr(
        random_thoughts, "_load_thought_prompt", lambda: "SYSTEM PROMPT"
    )
    channel = FakeChannel()
    client = FakeClient({123: channel, 456: FakeChannel()})

    posted = asyncio.run(random_thoughts.post_random_thought(client, [123]))

    assert posted is True
    assert channel.sent == ["Forty years of teaching and I still lose my reading glasses."]
    assert random_thoughts._LAST_THOUGHT == "Forty years of teaching and I still lose my reading glasses."
    # One turn: system prompt from file, user turn asking for a thought.
    create = calls[0]
    assert create["model"] == "test/model"
    assert create["messages"][0]["role"] == "system"
    assert create["messages"][0]["content"] == "SYSTEM PROMPT"
    assert "last thought" not in create["messages"][1]["content"].lower()


def test_generation_retries_once_on_verbatim_repeat(monkeypatch):
    calls = []
    settings = _groq_reply("same joke", calls)
    # First answer repeats the previous thought verbatim; the second call
    # (the single retry) succeeds. Both calls share the same client, so
    # flip settings[""][0].content between calls via calls length.
    monkeypatch.setattr(responses, "get_settings", lambda: settings)
    monkeypatch.setattr(
        random_thoughts, "_load_thought_prompt", lambda: "SYSTEM PROMPT"
    )

    class _Message:
        def __init__(self, content):
            self.content = content

    class _Choice:
        def __init__(self, content):
            self.message = _Message(content)

    class _Resp:
        def __init__(self, content):
            self.choices = [_Choice(content)]

    # Replace the completions create to answer repeatably.
    def create(**kwargs):
        calls.append(kwargs)
        return _Resp("same joke" if len(calls) == 1 else "a different remark")

    settings["groq_client"].chat.completions.create = create  # type: ignore[method-assign]

    thought = random_thoughts.generate_thought_text(previous="same joke")

    assert thought == "a different remark"
    assert len(calls) == 2  # exactly one retry, not a loop


def test_generation_takes_single_call_without_repeat(monkeypatch):
    calls = []
    monkeypatch.setattr(
        responses, "get_settings", lambda: _groq_reply("something fresh", calls)
    )
    monkeypatch.setattr(
        random_thoughts, "_load_thought_prompt", lambda: "SYSTEM PROMPT"
    )

    thought = random_thoughts.generate_thought_text(previous="an older remark")

    assert thought == "something fresh"
    assert len(calls) == 1
    assert "Your last thought was: 'an older remark'" in calls[0]["messages"][1]["content"]


def test_skips_dead_channel(monkeypatch):
    monkeypatch.setattr(
        responses, "get_settings", lambda: _groq_reply("hi", [])
    )
    client = FakeClient({})  # channel 123 does not exist
    posted = asyncio.run(random_thoughts.post_random_thought(client, [123]))
    assert posted is False


def test_skips_empty_thought(monkeypatch):
    monkeypatch.setattr(responses, "get_settings", lambda: _groq_reply("", []))
    monkeypatch.setattr(
        random_thoughts, "_load_thought_prompt", lambda: "SYSTEM PROMPT"
    )
    channel = FakeChannel()
    client = FakeClient({123: channel})
    posted = asyncio.run(random_thoughts.post_random_thought(client, [123]))
    assert posted is False
    assert channel.sent == []


def test_run_forever_survives_cycle_failure(monkeypatch):
    outcomes = ["fail", "ok"]
    posted = []

    async def cycle(client, ids):
        if outcomes.pop(0) == "fail":
            raise RuntimeError("first cycle fails")
        posted.append(True)

    real_sleep = asyncio.sleep

    async def instant_sleep(seconds):
        await real_sleep(0)  # must actually suspend, or the task starves the loop

    monkeypatch.setattr(asyncio, "sleep", instant_sleep)
    monkeypatch.setattr(random_thoughts, "post_random_thought", cycle)

    async def run_two_cycles():
        task = asyncio.create_task(
            random_thoughts.run_forever(
                None, [123], min_minutes=0.001, max_minutes=0.001
            )
        )
        while not posted and outcomes:
            await asyncio.sleep(0)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    asyncio.run(run_two_cycles())
    assert posted == [True]


def test_swapped_bounds_do_not_crash(monkeypatch):
    # min > max must not raise or hang; the module swaps internally. Run one
    # artificially short cycle with an always-failing post then cancel.
    started = asyncio.Event()

    async def cycle(client, ids):
        started.set()
        raise RuntimeError("no-op")

    monkeypatch.setattr(random_thoughts, "post_random_thought", cycle)

    async def run():
        task = asyncio.create_task(
            random_thoughts.run_forever(
                None, [123], min_minutes=0.001, max_minutes=0.0005
            )
        )
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(run())
