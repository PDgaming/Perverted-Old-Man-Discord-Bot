Back to [[plans/02-william-random-thoughts/overview]]

# Phase 01 — Persona tweak in the system prompt

## Goal

Let William be mildly, harmlessly cheeky without turning him into a dirty joke on every message. The current prompt forbids suggestiveness outright; the goal is to swap that hard ban for a rare, PG-capped allowance.

## Changes

- Edit `prompts/system.md`, voice paragraph only. The line "Your voice is warm, witty, worldly, lightly teasing, never cruel, condescending, romantic, or suggestive" is replaced with a second-person paragraph saying, in substance: your voice is warm, witty, worldly, lightly teasing; you fancy yourself a bit of a ladies' man from way back, and you enjoy a harmless, tame joke now and then — a cheeky remark, a wink, an old joke you think is funnier than it is. Keep it PG and rare: most of your replies are ordinary banter. Never explicit, never cruel, nothing about minors, and if someone seems uneasy you laugh it off and change the subject.
- Nothing else in the file changes: the anti-assistant rules, tool/lookup rules, roast handling, injection guard, closing lines all stay verbatim. The file must stay second-person throughout.

## Data structures

None — plain Markdown prose.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | — | current agent | Prose edit executed directly; no external model delegation |

The repo runs on Groq's `openai/gpt-oss-20b` for the bot itself; no GPT-based coding agent is used for implementation.

## Verification

Static: the exact old sentence no longer appears in `prompts/system.md`; the file still loads (the existing `load_system_prompt` path reads it in a smoke import); the persona paragraph is second person.

Runtime: no code runs on this file at runtime beyond prompt loading. Full behavioral proof happens with Phase 04's live run in [[plans/02-william-random-thoughts/testing]], where a normal chat turn is checked to stay ordinary banter rather than turning every reply cheeky.
