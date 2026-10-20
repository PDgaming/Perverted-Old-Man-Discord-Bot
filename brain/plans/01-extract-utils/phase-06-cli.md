Back to [[plans/01-extract-utils/overview]]

# Phase 06 — CLI and process setup module

## Goal

Shrink main.py's top-level startup script (lock, logging, env bootstrap, argument parsing, run loop) into a dedicated module while keeping the one-way flag flow into responses intact.

## Changes

- Create src/cli.py owning the singleton file-lock acquisition, the logging configuration, the channel ID readers, the argument parser including the router-backend default display, and the startup runner that applies the no-LLM flag and router override then starts the client.
- In src/main.py, the module keeps only client construction, command definitions, and event handlers; startup behavior is reached through the new runner. Preserve the exact exit codes and log lines, including the quiet exit when another instance holds the lock.
- Guard the import direction explicitly: the CLI layer imports responses to set its flags, and responses must never import the CLI layer, so the DAG constraint holds.

## Data structures

No new types. Parsed arguments reuse the existing flag names and defaults.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Mechanical relocation with exit-code and log-line fidelity as the spec.

## Verification

Static: ruff check clean; review confirms no sys.exit, file-lock, or logging-setup code remains at main.py top level.

Runtime: unit tests for argument parsing (defaults, no-llm flag, router choices, invalid choice rejected), channel ID parsing (missing variable exits, non-integer exits, comma and space separated lists, inline comments stripped), and lock-held behavior with a stubbed lock asserting the quiet exit code. Manual check is starting the real bot once to confirm identical startup logs.
