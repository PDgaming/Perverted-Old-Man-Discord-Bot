---
id: 03-message-batching
created: 2026-11-14
status: done
---

# Debounce and batch rapid messages per user in channel chat

## Context

`src/main.py:on_message` currently treats every qualifying Discord message as an immediate, separate LLM turn: each message is filtered, routed through `send_message`/`get_response`, and answered on its own. Fast bursts from the same person (common on mobile or when splitting thoughts) produce multiple model calls, fragmented history turns, and disjointed replies.

The requested change adds a short debounce window for normal channel messages so rapid messages from the same user in the same channel are combined into one model request, while messages from different users remain independent.

## Scope

Included:
- A configurable debounce delay (default 3 seconds) for normal channel messages handled by `on_message` in configured `PervertedOldMan_Channels`.
- Batching key `(channel_id, author_id)` so only the same user in the same channel is coalesced.
- Sliding window behavior: each new surviving message in the window resets the timer.
- Per-message filtering before buffering: `ignore`/`filler` verdicts drop that message silently; `prohibited` verdicts trigger the existing refusal response immediately and are not buffered; only `send` survivors enter the batch.
- Joining survivor message texts with `\n\n` in arrival order and sending one combined turn through the existing `send_message`/`get_response` path.
- Reply-context handling for batches (use the first surviving reply context present; deterministic behavior when later messages carry different reply contexts).
- Tests covering debounce timing semantics, per-user/per-channel isolation, filtering, and reply-context composition.
- Config/docs updates needed to expose and document the delay.

Explicitly excluded:
- `/grandpa` slash-command behavior (remains immediate as today).
- Changes to the LLM, router, memory, database schema, or history storage format beyond the natural effect of receiving one combined user turn instead of several.
- Cross-channel or cross-guild batching, batching for different users, or batching bot/random-thought messages.
- Delivery guarantees across process restarts (in-memory buffer only).
- Refactoring unrelated parts of `main.py`, `responses.py`, or the Minecraft subsystem.

## Constraints

- No `brain/principles.md` vault file exists in this repo, so principle wikilinks are not cited (matching plans 01 and 02). Before implementation, treat these as the governing constraints for this change: preserve existing user-visible behavior except the intended coalescing, keep `on_message` readable by isolating buffer/timer logic, and make timing behavior deterministic and testable.
- Preserve all existing gates and semantics: channel allowlist, self-message ignore, reply-to-other-user ignore, missing replied-to-bot message handling, `!ignore` prefix, filler skip, prohibited-word refusal, `?` private-reply behavior, guild/channel/user metadata, logging, and chunked response sending.
- The debounce must not merge work across different users or channels. A message from another user must be handled like normal and must never be appended to someone else's pending batch.
- Batching runs inside the Discord async event loop; timer handling must use `asyncio` primitives (no blocking sleeps) and avoid races that drop or duplicate messages under rapid arrivals.
- `send_message` and `get_response` currently expect a single message payload plus optional single reply context; the design must compose one payload per flushed batch without changing downstream contracts more than necessary.
- End-to-end verification with live Discord/Groq credentials is not assumed; plan verification relies on unit/async tests with stubs plus static checks, consistent with existing repo practice.

## Alternatives considered

Debounce in `on_message` inline versus a dedicated buffer module: inline state/timers in the event handler would make `on_message` harder to reason about and test. Chosen approach is a small dedicated buffering component (new module) owned by `main`/`on_message`, keeping event handling thin and timing logic unit-testable.

Fixed 3s window from first message versus sliding/reset window: fixed windows can cut off a fast burst near the boundary and send two turns. The user selected sliding window (reset on each surviving message) to better capture rapid follow-ups; plan adopts that.

Batching after all filters versus filtering each message individually: batching raw messages would let `!ignore`/filler text leak into combined content or keep noise alive. The user selected per-message filtering before buffering; plan applies existing `message_filters.classify` per incoming message and only joins `send` survivors.

One in-flight LLM call per batch key with queue versus "latest batch only": queuing preserves every burst but adds complexity. Given 3s debounce and current single-turn behavior, the plan favors a simple pending-batch model (at most one scheduled flush per key, replaced/reset on new survivors) and documents that a flush performs one normal send path; follow-up bursts after flush start a new batch.

## Applicable skills

Implementers should invoke: `execute` for phased implementation, `tdd` for timing/filter/batching tests, and `review` as a final gate.

## Phases

- [[plans/03-message-batching/phase-01-buffer]]
- [[plans/03-message-batching/phase-02-on-message-integration]]
- [[plans/03-message-batching/phase-03-config-docs-tests]]
- [[plans/03-message-batching/testing]]

## Verification

Project-level proof: automated tests cover buffering/timer semantics and `on_message`-level integration with stubbed Discord objects and stubbed `send_message`/LLM boundary; `ruff check` is clean on touched files and the full pytest suite remains green (or at least unchanged failures are documented). Static review confirms different `(channel_id, author_id)` keys never share state, `/grandpa` is unchanged, and prohibited/filler/ignore/reply-to-other-user behaviors remain correct. Manual smoke (optional, requires live bot): send 2-3 quick messages from the same user in a configured channel and observe one reply turn; send a message from another user during/near the window and observe it handled separately. See [[plans/03-message-batching/testing]].
