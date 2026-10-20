Back to [[plans/01-extract-utils/overview]]

# Phase 09 — Chat pipeline split

## Goal

Break the 245-line chat_with_history function into named stages inside responses.py without moving files, so each stage can be read and tested in isolation.

## Changes

- Within src/responses.py only, extract four helpers from the body of chat_with_history. First, a reply-context message builder shared with the no-LLM offline path, removing the duplicated template. Second, a blocked-domain prescan that returns either a fixed reply to save or nothing. Third, a message-list builder that assembles history plus ephemeral clock, profile, router nudges, and voice-lock inserts in the current order. Fourth, a tool-loop runner that performs the bounded Groq turns, the single-writer remember rule, tool dispatch, and voice-lock re-appending, returning the final text.
- The outer function keeps its current signature and behavior: guard, history load, stage calls, warning on skipped forced tools, cleaning, and history save. The offline path in get_response reuses the shared message builder and the same history-save shape.

## Data structures

No new types. Stages pass around the existing message-list and settings values already in scope.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Architecture / judgment | claude | claude-opus-4-6 | Design decisions, complex refactoring |

Stage boundaries and ephemeral-versus-saved message ordering need careful judgment to preserve prompt semantics exactly.

## Verification

Static: ruff check clean; review confirms the assembled message sequence is identical in order and content to the pre-split version for representative inputs.

Runtime: unit tests with a stubbed Groq client and stubbed router covering the reply-template versus plain-template message shapes, blocked-domain early return with history saved and no client call, clock and profile inserts present but never persisted, plain-chat versus forced-tool branch selection, single-writer remember firing at most once, skipped-forced-tool warning, and error mapping for empty input and rate limits. A golden test records the full ephemeral message list for one fixed input before the split and asserts equality after.
