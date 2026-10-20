Back to [[plans/01-extract-utils/overview]]

# Phase 10 — Database models and engine

## Goal

Lift the SQLAlchemy models and the engine/session plumbing out of db.py so later domain splits build on a stable base.

## Changes

- Create src/db_models.py owning the five table models with their keys, defaults, and indexes exactly as declared today.
- Create src/db_engine.py owning the write lock, the pragma setup, the lazy engine singleton, the session factory, and the table-creation entry point.
- In src/db.py, import both and re-export every name callers use today, so no caller changes in this phase. Table definitions and pragma statements move verbatim.

## Data structures

The existing five models move unchanged: guilds, messages with the guild index, users, guild members with the composite key, and user notes with the user index. No column or schema changes of any kind.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Scaffolding | codex | gpt-5.4 | Boilerplate, mechanical transforms |

Verbatim relocation with re-exports.

## Verification

Static: ruff check clean; confirm the model class declarations and engine functions no longer live in db.py.

Runtime: tests against a temporary database file covering table creation on a fresh path, WAL and foreign-key pragmas applied, guild round trip, and the lazy singleton returning the same engine across calls. Then run the existing application import graph check proving main, responses, and user_memory resolve their db names through the re-exports.
