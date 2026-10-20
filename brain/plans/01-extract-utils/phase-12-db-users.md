Back to [[plans/01-extract-utils/overview]]

# Phase 12 — Database users module

## Goal

Split the user, member, and note operations out of db.py into one domain module, building on the guild ensures from the prior phase.

## Changes

- Create src/db_users.py owning user upserts, member upserts with the preserve-existing-roles rule, role reads, note adds with dedup, and profile reads.
- Unify the inline bare-user creation inside member upserts onto the shared user ensure helper, matching the pattern established for guilds in the prior phase.
- In src/db.py, re-export all moved names so callers are untouched in this phase.

## Data structures

No new types and no schema changes. The profile dictionary shape stays exactly as current callers expect.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

One cohesive move with a narrow dedup.

## Verification

Static: ruff check clean; confirm the moved functions no longer live in db.py and the inline user creation now routes through the shared ensure.

Runtime: tests on a temporary database covering user upsert refreshing names, member upsert preserving existing roles on empty updates, role reads with corrupt stored JSON returning empty, note dedup on identical text, empty notes ignored, and profile note ordering with the ten-note cap.
