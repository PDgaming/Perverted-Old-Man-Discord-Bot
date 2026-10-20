Back to [[plans/02-william-random-thoughts/overview]]

# Phase 04 — Startup wiring

## Goal

Start the scheduler when the bot is actually connected, exactly once per bot run, and make sure the reply-reference conversation path still works when a user replies to a random thought.

## Changes

- Edit `src/main.py`, `on_ready` only:
  - resolve the random-thought channel set via the existing `_get_channel_ids` helper (new env var names `RANDOM_THOUGHT_CHANNEL_IDS`, falling back to `PERVERTED_OLD_MAN_CHANNEL_IDS` when unset so the feature works with no extra setup);
  - register the new key in `_STARTUP_KEYS` and `__getattr__`-backed declarations so it loads lazily like every other startup setting;
  - spawn `random_thoughts.run_forever` with `asyncio.create_task` guarded by a module-level "already started" flag so Discord reconnects that re-fire `on_ready` cannot stack duplicate loops; skip silently when the kill switch or channel set is empty, with a single info log.
- No other events or handlers change. `on_message` reply handling is left strictly alone; this phase only verifies it.

## Data structures

One module-level boolean "scheduler started" guard in `main`. Otherwise it reuses Phase 03's module state.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | — | current agent | Small wiring change executed directly; no external model delegation |

The repo runs on Groq's `openai/gpt-oss-20b` for the bot itself; no GPT-based coding agent is used for implementation.

## Verification

Static: `ruff check` clean; `py_compile` passes; grep confirms no second run-forever spawn can be reached without passing the started-guard; `on_message` diff is empty for this phase.

Runtime: run the bot live per [[plans/02-william-random-thoughts/testing]]: exactly one scheduler startup log per connection even after a forced reconnect, a thought posts within the configured range with bounds crossed down for the test run, replying to that thought opens a William conversation, and a normal direct message in a configured channel still gets ordinary replies. Also offline: with a missing Groq key the bot still starts and the loop logs errors per cycle without killing the process.
