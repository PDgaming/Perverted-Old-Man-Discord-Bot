Back to [[plans/02-william-random-thoughts/overview]]

# Phase 02 — Random-thought prompt and configuration

## Goal

Provide everything the scheduler will consume before the scheduler exists: its prompt file and its knobs. This keeps Phase 03 exercisable with only real code changes.

## Changes

- Create `prompts/random_thought.md`: a short second-person prompt in William's voice, sharing his persona but asking for a single unprompted remark he might blurt into a channel when nobody asked him anything — an observation, a grumble about his crossword, a comment on the weather, or occasionally one of his tame cheeky jokes. It must state the same PG ceiling (never explicit, never cruel, nothing about minors), demand one short remark (a couple of sentences at most), no preamble, no greeting, no meta-commentary, and forbid repeats of a previous thought when one is supplied.
- Edit `config/config.json`: add a `random_thoughts` object with `"min_minutes": 180` and `"max_minutes": 360` (the 3–6 hour range) plus an optional `"enabled": true` kill switch defaulted on. No other keys change.
- Edit `.env.example`: document a new `RANDOM_THOUGHT_CHANNEL_IDS` env var (comma-separated Discord channel IDs, same shape as `PERVERTED_OLD_MAN_CHANNEL_IDS`).

## Data structures

The JSON `random_thoughts` settings object: enabled flag plus the two interval bounds as numbers in minutes. Runtime code reads it through the existing config load; no new types.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | — | current agent | Prose + mechanical config edits executed directly; no external model delegation |

The repo runs on Groq's `openai/gpt-oss-20b` for the bot itself; no GPT-based coding agent is used for implementation.

## Verification

Static: both prompt files still parse as plain text and load via the existing loaders in a smoke import; `config/config.json` parses as JSON; `.env.example` lists the new variable.

Runtime: a manual call to the Groq client with the random-thought prompt as the system message (outside the bot, or via a throwaway script if credentials are available) returns a single short in-character remark and stays PG. Without credentials this check defers to Phase 04's live run in [[plans/02-william-random-thoughts/testing]].
