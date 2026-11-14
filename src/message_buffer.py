import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

BatchKey = tuple[int, int]



@dataclass
class ReplyContext:
    content: str | None
    author: str | None


@dataclass
class PendingBatch:
    channel_id: int
    author_id: int
    username: str
    user_id: int | None
    roles: list[str] | None
    display_name: str | None
    guild_id: str
    channel_id_str: str
    target_message: Any
    texts: list[str] = field(default_factory=list)
    reply_context: ReplyContext | None = None
    timer_task: asyncio.Task | None = None


@dataclass
class FlushPayload:
    key: BatchKey
    channel_id: int
    author_id: int
    username: str
    user_id: int | None
    roles: list[str] | None
    display_name: str | None
    guild_id: str
    channel_id_str: str
    target_message: Any
    text: str
    reply_context: ReplyContext | None
    is_private: bool


class MessageDebounceBuffer:
    def __init__(
        self,
        delay_seconds: float,
        flush_callback: Callable[[FlushPayload], Awaitable[None]],
    ) -> None:
        self.delay_seconds = float(delay_seconds)
        self.flush_callback = flush_callback
        self._pending: dict[BatchKey, PendingBatch] = {}

    async def add(
        self,
        *,
        channel_id: int,
        author_id: int,
        text: str,
        username: str,
        user_id: int | None,
        roles: list[str] | None,
        display_name: str | None,
        guild_id: str,
        channel_id_str: str,
        target_message: Any,
        reply_content: str | None = None,
        reply_author: str | None = None,
    ) -> None:
        key = (channel_id, author_id)
        batch = self._pending.get(key)
        reply = (
            ReplyContext(reply_content, reply_author)
            if reply_content is not None or reply_author is not None
            else None
        )
        if batch is None:
            batch = PendingBatch(
                channel_id=channel_id,
                author_id=author_id,
                username=username,
                user_id=user_id,
                roles=roles,
                display_name=display_name,
                guild_id=guild_id,
                channel_id_str=channel_id_str,
                target_message=target_message,
                texts=[text],
                reply_context=reply,
            )
            self._pending[key] = batch
            logger.debug("Batch created for %s", key)
        else:
            batch.texts.append(text)
            batch.username = username
            batch.user_id = user_id
            batch.roles = roles
            batch.display_name = display_name
            batch.guild_id = guild_id
            batch.channel_id_str = channel_id_str
            batch.target_message = target_message
            if batch.reply_context is None and reply is not None:
                batch.reply_context = reply
            elif batch.reply_context is not None and reply is not None and (
                reply.content != batch.reply_context.content
                or reply.author != batch.reply_context.author
            ):
                logger.warning(
                    "Conflicting reply context for batch %s; keeping first", key
                )
            logger.debug("Batch reset for %s (%d messages)", key, len(batch.texts))


        self._cancel_timer(batch)
        batch.timer_task = asyncio.create_task(self._delayed_flush(key))

    def _cancel_timer(self, batch: PendingBatch) -> None:
        task = batch.timer_task
        if task is not None and not task.done():
            task.cancel()
        batch.timer_task = None

    async def _delayed_flush(self, key: BatchKey) -> None:
        try:
            await asyncio.sleep(self.delay_seconds)
            await self.flush(key)
        except asyncio.CancelledError:
            return
        except Exception:
            logger.exception("Error in delayed flush for %s", key)
            self._pending.pop(key, None)

    async def flush(self, key: BatchKey) -> None:
        batch = self._pending.pop(key, None)
        if batch is None:
            return
        self._cancel_timer(batch)
        joined = "\n\n".join(batch.texts)
        is_private = bool(batch.texts and batch.texts[0].lstrip().startswith("?"))
        payload = FlushPayload(
            key=key,
            channel_id=batch.channel_id,
            author_id=batch.author_id,
            username=batch.username,
            user_id=batch.user_id,
            roles=batch.roles,
            display_name=batch.display_name,
            guild_id=batch.guild_id,
            channel_id_str=batch.channel_id_str,
            target_message=batch.target_message,
            text=joined,
            reply_context=batch.reply_context,
            is_private=is_private,
        )
        logger.info(
            "Flushing batch %s with %d messages", key, len(batch.texts)
        )
        try:
            await self.flush_callback(payload)
        except Exception:
            logger.exception("Flush callback failed for %s", key)
            # state already cleared so future messages start fresh

    def pending_count(self, key: BatchKey | None = None) -> int:
        if key is None:
            return len(self._pending)
        return 1 if key in self._pending else 0

    async def cancel(self, key: BatchKey) -> None:
        batch = self._pending.pop(key, None)
        if batch is not None:
            self._cancel_timer(batch)

    async def cancel_all(self) -> None:
        keys = list(self._pending.keys())
        for key in keys:
            await self.cancel(key)
