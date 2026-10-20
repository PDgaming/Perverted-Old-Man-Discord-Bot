Back to [[plans/01-extract-utils/overview]]

# Phase 04 — Discord helpers module

## Goal

Pull Discord-object munging (role names, reply fetching, LLM argument assembly) out of the event handlers so the handlers read as policy, not plumbing.

## Changes

- Create src/discord_helpers.py owning three helpers. First, the role-name extractor already living in main.py, unchanged in behavior including its unknown-versus-empty distinction. Second, a reply-context fetcher that takes a channel plus a referenced message id and returns the original content and author, unifying the slash-command variant and the on_message variant (the bot-only-reply gate stays in on_message as policy, not in the helper). Third, a small builder that assembles the nine keyword arguments for get_response from a Discord author object plus guild and channel ids, replacing the two hand-rolled call sites and the member-or-user fallback logic.
- In src/main.py, replace the original extractor, both reply-fetch blocks, and both get_response argument assemblies with calls into the new module.

## Data structures

One lightweight container for reply context (content plus author name, both optional). Everything else uses existing Discord objects and plain argument passing.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Well-bounded moves with existing behavior to mirror exactly.

## Verification

Static: ruff check clean; confirm the original extractor and both fetch blocks are gone from main.py.

Runtime: unit tests with stub role objects covering default-role exclusion, callable versus boolean default flags, objects with no roles attribute, and empty role lists; reply fetcher tests covering found message, missing message, and fetch errors; argument-builder tests covering guild present, guild absent (direct message), and member-versus-user fallback. Handlers keep their policy branches, verified by inspection plus the existing filter tests from the prior phase.
