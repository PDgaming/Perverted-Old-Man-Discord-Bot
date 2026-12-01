Back to [[plans/03-message-batching/overview]]

# Phase 01 — Message debounce buffer component

## Goal

Introduce a small, testable buffering component that tracks pending message batches per `(channel_id, author_id)`, schedules a delayed flush, and resets the delay on each added survivor (sliding 3-second window by default).

## Changes

- Add a new module under `src/` (for example `src/message_buffer.py`) that owns debounce state and timer tasks. Keep it independent of Discord-specific side effects except minimal data it must carry for flushing (or accept a flush callback).
- Define a pending-batch structure holding: accumulated survivor texts in arrival order, first reply-context payload present (author/content or equivalent), metadata needed to invoke the existing send path (channel/message reference target, author identity fields, guild/channel ids), and the scheduled `asyncio` timer/task handle.
- Provide operations to: add a survivor to a key (creating or updating the batch and resetting the timer), cancel/replace an existing timer safely, flush a batch by invoking a provided async callback with the composed payload, and discard state on flush/cancel.
- Make the delay injectable/configurable (seconds, float) so tests can run without real 3-second waits.
- Ensure batches are isolated strictly by `(channel_id, author_id)`. No helper may merge or inspect across keys except for independent lifecycle management.

## Data structures

- A batch key type/value representing `(channel_id, author_id)` (tuple of ints or strings as appropriate for Discord IDs).
- A pending-batch record containing: ordered list of text fragments, optional reply context, author/display/role/user-id snapshot, target channel/message object or send target, and timer handle.
- A buffer/registry mapping keys to pending-batch records. One scheduled flush at most per key.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding a focused module against a clear spec |
| Review | claude | claude-opus-4-6 | Verify timer/reset/isolation edge cases |

## Verification

Static: `ruff check` passes on the new module; `py_compile`/import succeeds without Discord connection or API keys.

Runtime (automated): tests exercise adding two survivors for the same key within the delay and assert one flush with both texts joined by `\n\n` in order and timer reset behavior; adding survivors for different users or different channels produces independent flushes; a key with no second message flushes after delay; flush clears state so later messages start a fresh batch. Use stub clocks/short delays and async test support consistent with repo tooling.
