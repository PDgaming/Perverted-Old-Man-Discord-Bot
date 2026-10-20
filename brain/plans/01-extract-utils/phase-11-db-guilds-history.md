Back to [[plans/01-extract-utils/overview]]

# Phase 11 — Database guild and history modules

## Goal

Split the guild and history operations out of db.py into domain modules with one shared guild-ensure pattern.

## Changes

- Create src/db_guilds.py owning guild registration and activation.
- Create src/db_history.py owning history reads, turn appends with pruning, and message counts.
- Unify the inline bare-guild creation inside turn appending onto the shared guild ensure helper so the foreign-key guarantee has one implementation.
- In src/db.py, re-export all moved names so callers are untouched in this phase.

## Data structures

No new types and no schema changes. The history row shape stays exactly as current callers expect.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Three small moves plus one narrow dedup of the ensure pattern.

## Verification

Static: ruff check clean; confirm the moved functions no longer live in db.py and that all three inline creations now route through the shared ensures.

Runtime: tests on a temporary database covering guild registration idempotency and reactivation, history windowing and pruning to the keep limit, chronological ordering, and one integration test that appends a turn then reads it back through the public names.
