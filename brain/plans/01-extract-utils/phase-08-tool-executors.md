Back to [[plans/01-extract-utils/overview]]

# Phase 08 — Tool executors module

## Goal

Move the five tool executor functions plus the dispatcher out of responses.py into two focused modules, leaving responses.py with only the Groq turn loop that calls them.

## Changes

- Create src/tools_web.py owning the web search executor, the fetch domain allowlist check, and the fetch executor including truncation and blocked-domain messaging.
- Create src/tools_memory.py owning the memory lookup executor with its server-side identity resolution and ambiguous-candidate shaping, plus the memory remember executor with its speaker-fallback key resolution.
- Keep the dispatcher by name in responses.py as a thin router over the two new modules, or move it alongside them with a re-export, whichever keeps the tool loop call site to a single unchanged call.
- Tavily client usage moves with the web module behind the lazy accessor from phase one; user-memory access moves with the memory module.

## Data structures

No new types. Tool results stay JSON strings in the shapes the current code returns (profiles, candidates with hint, blocked-domain message, truncation marker).

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Three files touched at most, each executor moving verbatim with its tests.

## Verification

Static: ruff check clean; confirm the executor bodies no longer live in responses.py.

Runtime: unit tests with stubbed Tavily and user-memory layers covering search argument clamping, fetch allowlist (subdomain acceptance, scheme rejection, bare-host rejection), blocked fetch returning the configured message, fetch truncation marker, lookup by id, by mention, by exact and fuzzy name, ambiguous candidates with the clarification hint, speaker fallback when no user is named, remember with empty note rejected, and unknown tool name producing the error shape. The dispatcher gets one test per tool name.
