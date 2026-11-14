import asyncio

from message_buffer import MessageDebounceBuffer, ReplyContext


class DummyMessage:
    def __init__(self, name="m"):
        self.name = name


def test_same_key_batches_and_resets_timer():
    async def run():
        flushed = []

        async def cb(payload):
            flushed.append(payload)

        buf = MessageDebounceBuffer(delay_seconds=0.05, flush_callback=cb)
        msg = DummyMessage()
        await buf.add(
            channel_id=1,
            author_id=10,
            text="first",
            username="u",
            user_id=10,
            roles=["r"],
            display_name="U",
            guild_id="g",
            channel_id_str="1",
            target_message=msg,
        )
        await asyncio.sleep(0.03)
        await buf.add(
            channel_id=1,
            author_id=10,
            text="second",
            username="u",
            user_id=10,
            roles=["r"],
            display_name="U",
            guild_id="g",
            channel_id_str="1",
            target_message=msg,
        )
        await asyncio.sleep(0.03)
        assert flushed == []
        await asyncio.sleep(0.04)
        assert len(flushed) == 1
        payload = flushed[0]
        assert payload.text == "first\n\nsecond"
        assert payload.key == (1, 10)
        assert buf.pending_count((1, 10)) == 0

    asyncio.run(run())


def test_different_users_and_channels_independent():
    async def run():
        flushed = []

        async def cb(payload):
            flushed.append(payload.key)

        buf = MessageDebounceBuffer(delay_seconds=0.03, flush_callback=cb)
        msg = DummyMessage()
        await buf.add(channel_id=1, author_id=10, text="a", username="u", user_id=10, roles=None, display_name="u", guild_id="g", channel_id_str="1", target_message=msg)
        await buf.add(channel_id=1, author_id=11, text="b", username="u2", user_id=11, roles=None, display_name="u2", guild_id="g", channel_id_str="1", target_message=msg)
        await buf.add(channel_id=2, author_id=10, text="c", username="u", user_id=10, roles=None, display_name="u", guild_id="g", channel_id_str="2", target_message=msg)
        await asyncio.sleep(0.06)
        assert set(flushed) == {(1, 10), (1, 11), (2, 10)}
        assert len(flushed) == 3

    asyncio.run(run())


def test_flush_clears_state_for_new_batch():
    async def run():
        flushed = []

        async def cb(payload):
            flushed.append(payload.text)

        buf = MessageDebounceBuffer(delay_seconds=0.02, flush_callback=cb)
        msg = DummyMessage()
        await buf.add(channel_id=1, author_id=10, text="one", username="u", user_id=10, roles=None, display_name="u", guild_id="g", channel_id_str="1", target_message=msg)
        await asyncio.sleep(0.04)
        await buf.add(channel_id=1, author_id=10, text="two", username="u", user_id=10, roles=None, display_name="u", guild_id="g", channel_id_str="1", target_message=msg)
        await asyncio.sleep(0.04)
        assert flushed == ["one", "two"]

    asyncio.run(run())


def test_first_reply_context_kept_on_conflict():
    async def run():
        flushed = []

        async def cb(payload):
            flushed.append(payload.reply_context)

        buf = MessageDebounceBuffer(delay_seconds=0.03, flush_callback=cb)
        msg = DummyMessage()
        await buf.add(channel_id=1, author_id=10, text="a", username="u", user_id=10, roles=None, display_name="u", guild_id="g", channel_id_str="1", target_message=msg, reply_content="r1", reply_author="bot")
        await buf.add(channel_id=1, author_id=10, text="b", username="u", user_id=10, roles=None, display_name="u", guild_id="g", channel_id_str="1", target_message=msg, reply_content="r2", reply_author="bot")
        await asyncio.sleep(0.05)
        assert flushed == [ReplyContext("r1", "bot")]

    asyncio.run(run())
