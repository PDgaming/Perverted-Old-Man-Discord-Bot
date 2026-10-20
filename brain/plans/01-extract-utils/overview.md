---
id: 01-extract-utils
created: 2026-10-12
status: active
---

# Extract utility modules from the Discord bot codebase

## Context

The bot is seven Python files under src totalling about 2764 lines. Three files carry nearly all of it: main.py at 841 lines, responses.py at 780, db.py at 668. Three independent exploration passes confirmed the same findings: verbatim duplicated blocks across main.py and responses.py, the largest function (chat_with_history, roughly 245 lines) doing message building plus prescanning plus routing plus tool looping plus history saving, a Minecraft subsystem embedded in the Discord entrypoint, and zero existing tests anywhere in the repo. Import-time side effects in main.py and responses.py (env reads that raise, client construction, config file loads) currently make both modules unimportable in a test process without real credentials, which blocks every later phase until fixed. This plan therefore starts with import safety and proceeds from pure, easily tested extractions toward the I/O-bound ones.

## Scope

Included: extracting pure helpers (text normalization, message filters, role extraction), the Minecraft server block, CLI and singleton-lock setup, tool definitions and executors, the chat pipeline split, the db.py domain split, and small router cleanups. Adding a minimal pytest scaffold so each phase can prove itself, since none exists today.

Explicitly excluded: any behavior change to bot replies, routing decisions, history semantics, or the database schema. No new bot features, no prompt tuning, no Go migration work (see the existing plans directory for that track), no changes to config.json keys or the Discord command surface.

## Constraints

- The import graph must stay a DAG in the order main into responses into db, router, user_memory, into paths. In particular main.py currently mutates responses.NO_LLM and responses.ROUTER_CFG.backend from CLI flags, so extracted CLI code may only write one way, never letting responses import the CLI layer back.
- No phase may change observable behavior: same replies, same router decisions, same history rows, same schema. Each phase keeps old import paths working as re-exports until the final cleanup.
- This repo has no brain/principles.md vault file, so no principle wikilinks are cited here rather than inventing citations. Recommend creating that file before the next planning cycle.
- The repo already has a top-level plans directory with prior design docs. This plan lives under brain/plans per the planning workflow; implementers should read the SQLITE_MULTISERVER and WEB_FETCH plans there for background but change nothing in them.
- Full end-to-end runtime verification is impossible in CI because the bot needs a Discord token plus Groq, Tavily, and Cloudflare credentials. Verification therefore rests on unit tests around pure functions plus import-safety and offline-path smoke checks.

## Alternatives considered

Flat sibling modules versus packages: a full src/tools package plus src/db package plus src/chat package was sketched first. Chosen instead is flat sibling modules first (for example src/text_utils.py, src/tools_web.py), because each phase then touches at most three files and stays independently revertible. If any module grows past roughly 300 lines again, a follow-up may promote it to a package.

Big-bang rewrite of responses.py versus incremental splits: rejected the rewrite because there are no tests to catch regressions. Every split here extracts one seam and proves it before the next.

Deleting the Minecraft block instead of extracting it: left open as a product decision. The plan extracts it cleanly so deletion later is a one-file removal, and the question is recorded rather than decided here.

## Applicable skills

Implementers should invoke these during execution: execute for the phased implementation workflow, tdd for the test-first approach each phase assumes, review for the final gate over the whole series, and codex for delegation of the mechanical extraction phases.

## Phases

- [[plans/01-extract-utils/phase-01-lazy-init]]
- [[plans/01-extract-utils/phase-02-text-utils]]
- [[plans/01-extract-utils/phase-03-message-filters]]
- [[plans/01-extract-utils/phase-04-discord-helpers]]
- [[plans/01-extract-utils/phase-05-minecraft]]
- [[plans/01-extract-utils/phase-06-cli]]
- [[plans/01-extract-utils/phase-07-tool-defs]]
- [[plans/01-extract-utils/phase-08-tool-executors]]
- [[plans/01-extract-utils/phase-09-chat-pipeline]]
- [[plans/01-extract-utils/phase-10-db-models-engine]]
- [[plans/01-extract-utils/phase-11-db-guilds-history]]
- [[plans/01-extract-utils/phase-12-db-users]]
- [[plans/01-extract-utils/phase-13-db-resolution-migrate]]
- [[plans/01-extract-utils/phase-14-router-micro]]
- [[plans/01-extract-utils/testing]]

## Verification

Project-level proof for the whole series: the full pytest suite passes from a clean checkout with stubbed credentials, ruff check is clean on src and tests, every module imports without real API keys or network access, the offline no-LLM path still records history and returns the configured offline message, and a startup smoke test reaches the Discord login attempt (failing only on credentials, never on imports or config parsing). Per-phase checks live in each phase file plus the shared strategy in the testing note.
