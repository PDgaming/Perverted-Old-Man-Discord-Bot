Back to [[plans/01-extract-utils/overview]]

# Phase 07 — Tool definitions module

## Goal

Move the four LLM tool definition dictionaries (roughly 90 lines of static payload) out of responses.py so the chat logic file no longer carries tool schema text.

## Changes

- Create src/tool_defs.py owning the web search, web fetch, memory lookup, and memory remember tool definition dictionaries plus the name-to-definition registry that responses.py currently builds by mutation.
- In src/responses.py, import the registry and the individual definitions instead of declaring them inline. The forced-tool narrowing logic in the chat pipeline reads from the imported registry unchanged.

## Data structures

No new types. The registry maps the existing tool name strings to their definition dictionaries, identical in content.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Scaffolding | codex | gpt-5.4 | Boilerplate, mechanical transforms |

Pure data relocation with byte-identical payloads.

## Verification

Static: ruff check clean; confirm no tool definition literals remain in responses.py.

Runtime: a registry test asserting all four names resolve, required parameter lists are intact (query for search, url for fetch, note for remember), and the serialized payloads equal the pre-move fixtures captured before the change. One pipeline-level assertion that forced-tool narrowing still selects the same definitions for a sample router decision.
