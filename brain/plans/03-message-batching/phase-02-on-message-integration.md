Back to [[plans/03-message-batching/overview]]

# Phase 02 — Integrate buffering into `on_message`

## Goal

Wire the debounce buffer into the normal `on_message` path so qualifying messages from the same user in the same channel are accumulated and delivered as one combined model turn, while preserving all existing gating and non-batched behavior.

## Changes

- In `src/main.py`, construct/hold a process-level buffer instance configured with the debounce delay (default 3s) and a flush callback that performs the existing response flow for one composed batch.
- Refactor `on_message` flow to keep early exits and gates before buffering, evaluated per incoming message:
  - Channel allowlist and self-author checks remain immediate (unchanged).
  - Reply-reference resolution remains per message: if reply target is missing, keep current warning/return behavior for that message; if reply is to a non-bot user, ignore that message as today (do not buffer); if reply is to bot, capture that message's reply content/author as candidate reply context.
  - Apply `message_filters.classify` per incoming message: `ignore` and `filler` are dropped silently (no buffering, no timer reset); `prohibited` triggers the existing channel refusal immediately for that message (no buffering); only `send` survivors proceed to buffering.
- For each surviving message, enqueue/add to buffer keyed by `(message.channel.id, message.author.id)`, passing the message text/content, resolved reply context candidate (if any), and author/channel metadata needed later. Each add resets the debounce timer (sliding window).
- On flush, compose the combined user message by joining survivor texts with `\n\n` in arrival order. Determine reply context as the first non-null reply context among survivors in arrival order; if later survivors include a different non-null reply context, keep the first and emit a debug/warning log (deterministic, no user-facing error). Invoke the existing send path once with composed text and chosen reply context.
- Preserve `?` private-reply semantics in a defined way for batches: if the first surviving text begins with `?`, treat the batch as private and strip the leading `?` from that first fragment (or rely on existing `send_message` behavior) so behavior remains predictable; document the choice.
- Ensure `/grandpa` and all Minecraft/random-thought/other handlers remain untouched and immediate. Ensure errors in flush/send are logged and do not corrupt buffer state for future messages.

## Data structures

- Buffer instance/state owned at module/client scope in `main.py` (or equivalent lifecycle-safe location) with no cross-user/channel sharing.
- A composed batch payload passed to the flush/send path containing joined text, selected reply context, username/user_id/roles/display_name/guild_id/channel_id, and the Discord message/channel target required by `send_message`.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Integrating async control flow into existing handler |
| Architecture / judgment | claude | claude-opus-4-6 | Validate edge cases (reply conflicts, private prefix, error handling) |

## Verification

Static: `ruff check` on touched files; confirm `on_message` still contains channel/self gates, reply-to-other-user ignore, missing-original handling, and per-message classification calls before buffering.

Runtime (automated): integration-style async tests with stubbed `message`/`channel`/`client` and monkeypatched `send_message` (and/or `get_response`) assert: two quick `send` messages from same user/channel produce one send with joined text after debounce; messages from different users in same channel produce separate sends; messages from same user in different channels produce separate sends; `!ignore` and filler do not flush or extend incorrectly; prohibited message triggers refusal immediately and is excluded; reply-to-bot context from first survivor is passed through. Include a case showing timer reset (third message arrives before initial delay elapses and delays flush accordingly, within test timing tolerance).
