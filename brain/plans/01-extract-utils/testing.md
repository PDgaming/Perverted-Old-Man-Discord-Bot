Back to [[plans/01-extract-utils/overview]]

# Testing strategy for the extraction series

## Starting point

The repo has no tests directory, no test runner dependency, and no test configuration. Modules under src currently fail at import without real credentials, which phase one removes. This note sets the shared approach so phases do not each reinvent it.

## Test layout

Each phase adds its tests under a top-level tests directory mirroring the new module names, using plain pytest style with stubbed Discord objects, stubbed Tavily and Groq clients, and temporary database files. No test may touch the network or require real API keys. A small shared fixture module provides dummy environment values, fixed clock values for the ephemeral time insert, and sample router decisions for the forced and fallback branches.

## Static checks per phase

Every phase runs the linter over src and tests, compiles all touched files, and includes a duplication check confirming the moved code no longer exists at its old location (inline regexes, tool dictionaries, model declarations, executor bodies, depending on the phase).

## Runtime checks per phase

Every phase follows test-first practice: capture the current behavior as a characterization or golden test before moving code (recorded tool payloads, recorded message sequences, recorded migration rows), then move the code and prove equality. Pure modules get full branch coverage of their predicates and thresholds. I/O modules get stub-boundary tests asserting exact call sequences (tmux pane commands, HTTP envelopes, SQL round trips on temp files) without live services.

## Series-level proof

After the final phase, the whole suite runs green from a clean checkout with stubbed credentials, every module imports without keys or network, the offline path returns the configured message while still recording history, and one startup smoke test reaches the Discord login step failing only on credentials. The implementer then invokes the review skill over the full diff as the closing gate before any merge.
