# Testing strategy — 02-william-random-thoughts

Back to [[plans/02-william-random-thoughts/overview]]

## Standing limitation

Like plan 01 in this repo, the bot needs a Discord token, a Groq key, and network access for true end-to-end proof. The repo has no pytest scaffold today (plan 01, still active, adds one). Until that lands, runtime verification is manual smoke plus targeted throwaway scripts, and static checks (ruff, py_compile, credential-free imports) carry the rest.

## What "proves it works" means here

1. **Persona (Phase 01).** With the new `system.md` loaded, a normal chat turn in a configured channel reads as ordinary banter most of the time; across enough turns, occasional tame cheeky moments appear, and explicit content never does. Cheapest proof: a few live conversations; a longer soak is optional.
2. **Thought generation (Phases 02–03).** The thought text is William-shaped: unprompted, short, no preamble, mostly ordinary, occasionally a tame joke, never explicit, never near-identical to the previous thought back-to-back.
3. **Scheduler (Phases 03–04).** One loop instance survives reconnect; posts land in the configured env channels; the first post happens one random draw after startup, not immediately; a dead channel ID gets logged and skipped on the next cycle without a retry storm; a generation failure is caught and the loop reaches its next cycle.
4. **Reply path (Phase 04, unchanged code).** Replying to (a) a random thought and (b) an ordinary reply opens or continues a William conversation via the existing reference path in `on_message`; replying to another user still does nothing.

## Practical harness for the live run

- Temporarily set `random_thoughts.min_seconds` and `random_thoughts.max_seconds` in a local-only copy of the config (for example 30 and 120 seconds) so several cycles pass within minutes and the test run stays observable; second-based keys override the minute-based ones when either is present. Keep the committed config at 180/360 minutes with no seconds keys.
- Use a single cheap test channel in `RANDOM_THOUGHT_CHANNEL_IDS` during the run so channel-pick behavior is deterministic to observe.
- Force a reconnect during the soak (watch log for a second `on_ready`) and confirm no second scheduler task spawns.
- After the soak, reply to the most recent thought from a user account and watch the conversation carry on.

## Regression watch-list

- `on_message` gate still keys off `PervertedOldMan_Channels` exactly as before.
- The `/grandpa` slash command path is untouched.
- Chat history, router, and DB behavior untouched by all phases.
- Prompt files still load through the existing loaders without code changes.

## Acceptance

All phases' static checks pass, and at least one full live cycle (thought posted, replied to, conversation continues) succeeds on real credentials before the plan is marked done.
