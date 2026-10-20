Back to [[plans/02-william-random-thoughts/overview]]

# Phase 03 — Scheduler module

## Goal

Build the background loop that, on a randomized 3–6 hour cycle, generates one William random thought through the existing Groq path and posts it to one configured channel. Dead or empty channels are skippable targets; the bot posts there regardless of activity. The loop does a dry sleep-time draw first so startup does not instant-spam channels.

## Changes

- Create `src/random_thoughts.py` exposing one async entry point: a `run_forever` coroutine taking the Discord client plus the resolved channel ID set. It:
  1. draws `random.uniform(min_minutes, max_minutes)` from the new config object and sleeps that long before the first post, then again between every post;
  2. each cycle picks one channel ID uniformly at random, resolves it through `client.get_channel` and skips the cycle with a logged warning if the channel no longer exists (never reschedules to another channel within the same sleep);
  3. reads the random-thought prompt through the same prompt-file loading mechanism the chat pipeline uses, calls the existing Groq client and chat model from the shared settings module with the same max-token and temperature knobs used by chat, and posts the raw text via the bot's existing chunked-send helper in `main` passed in as a callable, or as a plain `channel.send` fallback — the module itself never imports `main`;
  4. remembers the last posted text in a module-level variable and regenerates once (one extra attempt, then post anyway) if the new text duplicates it.
- Post behavior is a plain bot message with no mention, no prefix, no context wrap, so a human reply to it enters the existing reply-reference path unchanged.
- Loop bodies are fully wrapped in exception handling: any generation, API, or Discord failure logs and lets the loop sleep to the next cycle rather than dying.

## Data structures

Module-level singleton state: the last posted thought string. No classes; two plain async functions (the loop and a single thought generation-post helper) are enough.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | — | current agent | New code executed directly; no external model delegation |

The repo runs on Groq's `openai/gpt-oss-20b` for the bot itself; no GPT-based coding agent is used for implementation.

## Verification

Static: `ruff check` clean; `python -m py_compile` passes; a smoke import of `src/random_thoughts.py` succeeds in a process with no Discord token, no Groq key, and no network (the module imports without touching `main`'s lazy startup lock).

Runtime: unit-level, invoke the sleep draw and channel-pick logic with a stubbed client and stubbed Groq callable, short-circuiting the sleep to milliseconds, and assert it resolves a real channel, posts the generated text through the send callable, and honors the duplicate-regenerate rule. The async loop is verified to survive a raised exception inside a cycle and reach the next cycle. Live behavior (interval, in-persona text, replyability) is deferred to Phase 04 and [[plans/02-william-random-thoughts/testing]].
