Back to [[plans/01-extract-utils/overview]]

# Phase 02 — Text utilities module

## Goal

Remove the verbatim duplication of dash normalization between main.py and responses.py and give sentence splitting a single tested home.

## Changes

- Create src/text_utils.py owning three pure helpers: one that normalizes em dashes, en dashes, and non-breaking hyphens to their ASCII equivalents; one that splits a reply into sendable sentence chunks on period, question mark, and newline boundaries; and one that strips think blocks then applies the dash normalization for final LLM output.
- In src/responses.py, replace the body of clean_response and extract_response_content with thin calls into the new module, keeping both names as re-exports.
- In src/main.py, replace the inline dash substitution and sentence-splitting loop inside send_chunked_message with calls into the new module, keeping the Discord send loop itself untouched.

## Data structures

No new types. Inputs and outputs are plain strings and lists of strings.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Scaffolding | codex | gpt-5.4 | Boilerplate, mechanical transforms |

Pure mechanical move of string code with tests around it.

## Verification

Static: ruff check clean; confirm the old inline regexes no longer appear in main.py or responses.py.

Runtime: unit tests covering em dash with and without surrounding spaces, en dash ranges, non-breaking hyphens, think-block stripping, empty input producing the apology fallback path, and sentence splitting on mixed delimiters including trailing fragments. Also add one characterization test proving main-side chunking and response-side cleaning agree on dash handling for a shared fixture string.
