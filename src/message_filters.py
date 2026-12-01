"""Message content gates shared by the slash command and on_message paths.

All patterns are compiled once at import. classify() returns "send",
"ignore", "prohibited", or "filler"; callers decide how to answer.
"""

import re

IGNORE_PREFIX = "!ignore"

GF_PATTERN = re.compile(
    r"(g[\W_]*f|g[\W_]*i[\W_]*r[\W_]*l[\W_]*f[\W_]*r[\W_]*i[\W_]*e[\W_]*n[\W_]*d)",
    re.IGNORECASE,
)
PRODEH_PATTERN = re.compile(r"p[\W_]*r[\W_]*o[\W_]*d[\W_]*e[\W_]*h", re.IGNORECASE)

# Small filler messages that are never worth an LLM turn.
FILLER_PATTERN = re.compile(
    r"^\s*(um{1,}|uh+|hmm+|hm+|huh+|ok(ay)?|lol+|lmao+|brb|idk|\?+|\.{2,})\s*$",
    re.IGNORECASE,
)

# A message that is only a user mention (e.g. <@123> or <@!123>).
MENTION_ONLY_PATTERN = re.compile(r"^\s*(?:<@!?\d+>\s*)+$")


def classify(text: str) -> str:
    """Classify an incoming message for the content gates."""
    if text.strip().startswith(IGNORE_PREFIX):
        return "ignore"
    if MENTION_ONLY_PATTERN.match(text):
        return "ignore"
    if GF_PATTERN.search(text) and PRODEH_PATTERN.search(text):
        return "prohibited"
    if FILLER_PATTERN.match(text):
        return "filler"
    return "send"
