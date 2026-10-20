Back to [[plans/01-extract-utils/overview]]

# Phase 01 — Import-safe lazy initialization

## Goal

Make src/main.py and src/responses.py importable in a test process with stubbed environment variables and no network, without changing production startup behavior. Everything later depends on this.

## Changes

- In src/responses.py, defer the Groq client construction, Tavily client construction, config file load, and system prompt file read behind small accessor functions that cache on first use. Module level keeps only pure data (tool dict shapes can stay, but anything read from disk or env moves behind the accessors). The missing-key errors still raise, just at first use rather than at import.
- In src/main.py, apply the same treatment to the channel ID reads, the Minecraft config load, and the token guard so importing the module for helper tests does not call sys.exit. The singleton lock acquisition and logging setup stay in the startup path, not at import.
- Keep every existing public name importable from its current module so no caller changes in this phase.

## Data structures

No new types. The cached values are the existing module constants (clients, chat model settings, channel ID sets, Minecraft settings), now populated lazily behind the same names.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Architecture / judgment | claude | claude-opus-4-6 | Design decisions, complex refactoring |

This phase needs judgment because moving import-time failures to first-use changes error timing, and the implementer must preserve exact production failure semantics.

## Verification

Static: ruff check passes on the touched files, and a grep-style review confirms no remaining module-level raise, sys.exit, network call, or file read outside the accessors.

Runtime: write an import-safety test that imports both modules with dummy env values and asserts no exception and no network traffic; then clear the stubs and assert the same first-use errors as before (missing Groq key, missing token, missing config) still surface with equivalent messages. Run the full suite for the phase and confirm green.
