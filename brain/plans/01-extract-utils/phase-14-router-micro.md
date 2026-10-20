Back to [[plans/01-extract-utils/overview]]

# Phase 13 — Router micro-cleanup

## Goal

Remove the two small duplications in router.py, the already well-factored file, without touching its decision semantics.

## Changes

- In src/router.py only, split the single Cloudflare request function into a transport half (request, HTTP and network error mapping, response envelope unwrapping) and keep the shape validation where it is. No URL, payload, header, timeout, or error-message changes.
- Extract one shared timing wrapper used by both the local-model route and the Cloudflare route, so elapsed measurement, decision delegation, and logging happen once. The credential check, backend dispatch, and fallback reasons stay exactly as they are.

## Data structures

No new types. RouteDecision and RouterConfig are untouched, including all threshold field names.

## Routing

| Phase type | Provider | Model | When |
|------------|----------|-------|------|
| Implementation | codex | gpt-5.4 | Coding against a clear spec |

Small, pure-adjacent refactor in the cleanest file of the codebase.

## Verification

Static: ruff check clean; review confirms request bytes and error strings are identical.

Runtime: unit tests covering decision outcomes already documented as pure (no answers, unknown choice, low confidence, plain chat with and without self-fact, forced route with remember), transport tests with stubbed HTTP responses covering success envelope, bare-dict forward compatibility, API error envelope, HTTP error with detail truncation, and network failure mapping, plus one test per backend proving the timing wrapper logs the reason and elapsed time. No live Cloudflare or Ollama calls in tests.
