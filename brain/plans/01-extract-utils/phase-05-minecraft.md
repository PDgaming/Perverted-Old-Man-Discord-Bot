Back to [[plans/01-extract-utils/overview]]

# Phase 05 — Minecraft server module

## Goal

Move the entire Minecraft subsystem (roughly 215 lines) out of the Discord entrypoint into one module, so main.py no longer knows about tmux panes, process matching, or tunnel commands.

## Changes

- Create src/minecraft_server.py owning the config load plus derived settings, the running check (process list first, stale tmux session explicitly not counting as running), the start routine with its already-running and script-missing branches, and the terminal launch routine. Include a tiny tmux invocation helper so the five repeated spawn-and-wait sequences collapse into one call shape.
- In src/main.py, leave only the slash command handler and the running check call it needs; both delegate into the new module. No handler logic changes.

## Data structures

One small status shape for start results (success flag, method name, message or error text), matching the dictionaries the current code already returns. No schema or config format changes.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Large but self-contained move with only settings and logger as inputs.

## Verification

Static: ruff check clean; confirm no tmux, process-match, or tunnel references remain in main.py outside the delegation call.

Runtime: unit tests with stubbed process iteration and subprocess results covering running-process detection, stale-session treated as not running, missing script, already-running short circuit, and stale-session cleanup before fresh start. The real tmux path cannot run in CI, so cover it with a recorded-argument stub asserting the exact pane command sequence, and document the manual check (slash command on a host with tmux) as out of scope for automation.
