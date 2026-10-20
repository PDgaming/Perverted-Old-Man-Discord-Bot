Back to [[plans/01-extract-utils/overview]]

# Phase 03 — Message filters module

## Goal

Collapse the three copy-pasted content gates (ignore prefix, prohibited word pair, filler message) shared by the slash command and on_message paths into one tested module with precompiled patterns.

## Changes

- Create src/message_filters.py exposing a single predicate that classifies an incoming text as sendable or blocked with a reason, backed by three module-level compiled patterns for the ignore prefix, the girlfriend-plus-username fuzzy pair, and the filler-message shape. Patterns compile once at import, not per message.
- In src/main.py, replace both copies of the gf pattern block, both copies of the filler pattern block, and both ignore-prefix checks with calls to the new predicate. The only per-callsite difference that stays is how the block is answered (slash followup message versus silent return in on_message).

## Data structures

One small result shape naming the block reason (ignore, prohibited, filler) or a sendable verdict. A string-valued reason plus a boolean is sufficient; no new classes needed.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Clear spec with exact existing patterns to preserve.

## Verification

Static: ruff check clean; confirm no inline gf, prodeh, or filler regex literals remain in main.py.

Runtime: unit tests with the exact example strings from the current code comments (variants of umm, uh, hmm, ok, lol, lmao, brb, idk, question marks, ellipsis), obfuscated girlfriend spellings paired and unpaired with the username, the ignore prefix with leading whitespace, and normal messages that must pass. Assert both Discord call sites still take their original response branches for a blocked input.
