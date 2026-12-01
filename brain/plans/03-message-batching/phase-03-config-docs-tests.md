Back to [[plans/03-message-batching/overview]]

# Phase 03 — Configuration, docs, and test hardening

## Goal

Make the debounce delay configurable and documented, finalize automated coverage, and ensure the feature is understandable and safe to operate.

## Changes

- Add a debounce/batching config key (default 3 seconds) in the appropriate config surface used by this bot. Prefer `config/config.json` / `config/config.example.json` for a non-secret numeric setting, consistent with `random_thoughts` intervals; load it in `main.py` startup/settings path with a safe default when absent.
- Update docs that describe message handling behavior: `docs/discord-bot.md` (and `README.md` only if it summarizes this behavior) to explain that rapid `on_message` inputs from the same user in the same channel are briefly debounced and combined into one turn, while other users remain separate and `/grandpa` is unchanged. Keep wording factual and concise.
- Add or refine tests introduced in earlier phases into stable locations under `tests/` (for example `tests/test_message_buffer.py` and/or `tests/test_on_message_batching.py`) using existing pytest/async patterns. Cover configuration default/fallback behavior if logic is added for it.
- Confirm logging is sufficient for debugging (batch created/reset/flushed, dropped survivors, conflicting reply contexts) without being noisy; adjust only if needed for operability.

## Data structures

- Config field(s) representing debounce delay in seconds (and any enable flag only if chosen; default behavior should match requested 3s debounce without requiring operator action beyond defaults).
- No persistent data structures.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Config/docs/test edits |
| Scaffolding | codex | gpt-5.4 | Boilerplate test fixtures and config wiring |

## Verification

Static: `ruff check` on touched source/tests/docs-adjacent code files; JSON config files parse; `config/config.example.json` includes the new key with documented default.

Runtime (automated): `pytest` passes for new batching tests and existing relevant suites (at minimum message filter/discord helper/text/random-thoughts tests that share patterns are not regressed). Manual smoke checklist in [[plans/03-message-batching/testing]] is runnable by an operator with live Discord access.
