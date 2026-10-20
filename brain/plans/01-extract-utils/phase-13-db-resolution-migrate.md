Back to [[plans/01-extract-utils/overview]]

# Phase 12 — Identity resolution and legacy migration

## Goal

Give the 180-line identity resolution chain and the 100-line legacy migration their own modules, and remove the internal duplication where the simple finder repeats work the resolver already did.

## Changes

- Create src/db_resolution.py owning name normalization, mention parsing, the full resolve routine with its exact, mention, and fuzzy tiers plus thresholds, and the thin find and suggest wrappers. Collapse the finder's redundant lowercase re-lookup so it trusts the resolver hit and keeps only its id fast path.
- Create src/db_migrate.py owning the one-shot legacy import with two helpers, one for the chat history pairing loop and one for the user and notes import. The chat half reuses the shared turn-append path where possible instead of its inline inserts, after proving row equivalence in tests first.
- In src/db.py, re-export the resolution and migration names. Threshold constants move with the resolution module.

## Data structures

The resolver result shapes stay exactly as today: hit with user id, match type, and matched name; ambiguous with up to three scored candidates; miss. The migration count shape is unchanged.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Architecture / judgment | claude | claude-opus-4-6 | Design decisions, complex refactoring |

The finder unification and the migration rewrite onto shared helpers change subtle behavior edges (case folding, session boundaries, author parsing) and need judgment plus equivalence proof.

## Verification

Static: ruff check clean; review confirms threshold values and tier order are untouched.

Runtime: unit tests covering exact id, mention and raw-digit ids, exact username and display matches, normalized forms with leading at-signs and trailing discriminators, fuzzy auto-hit above the high threshold, ambiguous candidates with the score floor and three-candidate cap, complete miss, and find/suggest agreement with resolve. Migration tests use fixture legacy JSON files asserting message pairing, author splitting on the separator, import counts, the run-once guard when messages exist, and row-for-row equivalence between the old inline inserts and the shared append path.
