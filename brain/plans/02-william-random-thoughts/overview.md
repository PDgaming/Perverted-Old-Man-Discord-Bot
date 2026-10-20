---
id: 02-william-random-thoughts
created: 2026-10-20
status: active
---

# Lewd-but-PG William persona tweak and random-thoughts scheduler

## Context

The bot plays William Hartwell, a retired literature professor, but the system prompt (`prompts/system.md`) explicitly forbids any suggestiveness ("never cruel, condescending, romantic, or suggestive"), which fights the bot's name and concept. The user wants William to occasionally make harmless, tame (PG) cheeky jokes in conversation, plus a new feature: the bot autonomously drops an unprompted "random thought" into configured Discord channels every 3 to 6 hours overall. A random thought must follow the same persona rules (mostly ordinary remarks, occasionally a tame cheeky joke), and posting in empty or quiet channels is fine — no audience checks. Replying to any bot message already activates the chatbot via the reply-reference path in `on_message` (`src/main.py`, replies to `client.user` fall through to the model), so a random thought needs no special wiring to be conversation-startable; that path only gets verified, not changed.

## Scope

Included: rewriting the voice paragraph of `prompts/system.md` in second person; adding a second-person random-thought prompt file; adding config keys for channels and interval bounds; a new background scheduler module that posts one generated thought per cycle; startup wiring from `on_ready`; verification that replying to a bot message still starts a chat.

Explicitly excluded: any change to `on_message` reply handling, the router, history semantics, the database, safety-setting parameters passed to the Groq call, the model or temperature, and any escalation of lewdness beyond PG. No new tests beyond what already exists in the repo.

## Constraints

- Tone ceiling is PG: wink-worthy and slightly risqué but tame; never explicit, never cruel, nothing involving minors, and back off if someone is uncomfortable. This is a hard user requirement and also keeps the content safe for the Groq provider, which currently receives no safety settings at all.
- Both prompt edits are written in second person ("You fancy yourself a bit of a ladies' man from way back..."), matching the existing prompt's address of William. The user explicitly requested this.
- The scheduler must not import `main.py` (circular import; `main` already lazily loads it). It receives the Discord client and channel list at spawn time instead.
- New Discord channel IDs follow the existing env-var convention (`_get_channel_ids` in `src/main.py`), not the JSON config, because that is how `PervertedOldMan_Channels` already works.
- The scheduler must survive `on_ready` firing more than once (Discord reconnect) without starting duplicate loops.
- No dedicated rescheduling of thoughts into the conversation: a thought is a standalone post; its history is not pushed into `chat_with_history` before a user replies.
- This repo has no `brain/principles.md` vault file, so no principle wikilinks are cited here, matching the precedent set by plan 01.
- End-to-end runtime verification requires live Discord plus Groq credentials, like plan 01; static checks carry most of the weight and the manual steps are listed in [[plans/02-william-random-thoughts/testing]].

## Alternatives considered

Channels in JSON config versus env vars: JSON was sketched first, but every existing channel in this bot comes from env vars through `_get_channel_ids`; consistency won. Interval bounds (minutes) stay in JSON because they are plain numbers with no secrets.

Dedicated prompt file versus reusing the chat system prompt: reusing `system.md` alone would make thoughts sound like replies, not unprompted musing. A separate short prompt that shares the persona but asks for a lone spontaneous remark, biased toward ordinary content with an occasional cheeky joke, was chosen.

`discord.ext.tasks.loop` versus a plain asyncio task: `tasks.loop` wants a fixed interval; the requirement is a *random* interval per cycle. A plain asyncio task that sleeps a freshly drawn random duration each loop is simpler and matches the requirement exactly.

## Applicable skills

Implementers should invoke during execution: `execute` for the phased workflow, `review` as the final gate. `tdd` is not needed since this repo has no test scaffold for new features at the moment; verification is smoke-based per the testing note.

## Phases

- [[plans/02-william-random-thoughts/phase-01-persona]]
- [[plans/02-william-random-thoughts/phase-02-thoughts-assets]]
- [[plans/02-william-random-thoughts/phase-03-scheduler]]
- [[plans/02-william-random-thoughts/phase-04-wiring]]
- [[plans/02-william-random-thoughts/testing]]

## Verification

Project-level proof for the whole series: `ruff check` clean on the new module and `python -m py_compile` passes on every touched file; `src/random_thoughts.py` imports in a process without Discord or Groq credentials; the prompt files are read cleanly by the existing loaders; with live credentials, one thought posts into a configured channel, stays PG and in-character, and replying to it starts a William conversation through the existing reference path. Per-phase checks live in each phase file plus the shared strategy in [[plans/02-william-random-thoughts/testing]].
