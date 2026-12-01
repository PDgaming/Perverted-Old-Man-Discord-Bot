Back to [[plans/03-message-batching/overview]]

# Testing — Message batching and debounce

## Strategy

This change is timing-sensitive and event-loop driven, so verification prioritizes deterministic automated tests with stubbed Discord objects, stubbed clocks/short delays, and monkeypatched send/LLM boundaries. Live Discord/Groq runs are optional smoke checks, not required for plan completion.

## Automated checks

- **Buffer unit tests** (`src/message_buffer.py` or final module name):
  - Same `(channel_id, author_id)`: two survivors within window -> one flush, texts joined with `\n\n` in arrival order.
  - Sliding window: survivor arriving before timeout resets delay (flush occurs after last reset + delay, not after first).
  - Different users same channel: independent batches/flushes (no merging).
  - Same user different channels: independent batches/flushes.
  - Flush clears state; subsequent survivor starts a new batch.
- **`on_message` integration tests** (async, stubbed Discord `Message`/`Channel`/`Author`/guild/client):
  - `ignore` and `filler` classified messages are dropped individually, not buffered, and do not produce model calls.
  - `prohibited` message sends refusal immediately (existing behavior), not buffered/joined.
  - Reply to another user is ignored (not buffered), matching current behavior.
  - Reply to bot provides reply context; batch uses first surviving reply context when present.
  - `?` private-prefix batch behavior matches defined semantics.
  - `/grandpa` path unaffected (no tests should route slash command through debounce).
- **Regression/static**:
  - `ruff check` on touched files.
  - Full `pytest` run (or targeted suites plus full run if environment allows) shows no new failures.

## Manual smoke (optional, live environment)

- Send 2-3 messages quickly from the same user in a configured channel: bot responds once with context reflecting the combined input (not three separate replies).
- During that window, have a different user send a message: that user's message is handled separately/on its own timeline.
- Send `!ignore ...`, filler (`ok`, `hmm`), and a prohibited combo from the same user: each behaves per existing rules and does not get merged into a normal batch.
- Reply to a bot message and quickly send a follow-up: combined turn preserves reply context as specified.
- Invoke `/grandpa`: response remains immediate (no debounce delay).

## Commands (expected)

- `python -m py_compile` on touched modules (quick sanity).
- `ruff check src tests` (or narrower paths if repo convention differs).
- `pytest -q` (or targeted `pytest -q tests/test_message_buffer.py tests/test_on_message_batching.py` then full suite).
