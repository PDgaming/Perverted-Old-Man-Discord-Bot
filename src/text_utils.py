"""Shared plain-text helpers for bot replies.

Single home for dash normalization and sentence chunking, previously
duplicated between main.send_chunked_message and responses.clean_response.
All functions are pure string-in, string-out.
"""

import re

_SENTENCE_BOUNDARY = re.compile(r"([.?\n])")


def normalize_dashes(text: str) -> str:
    """Map em/en dashes and non-breaking hyphens to plain ASCII."""
    text = re.sub(r"\s*—\s*", ", ", text)
    text = re.sub(r"\s*–\s*", "-", text)
    return text.replace("‑", "-")


def split_sentences(text: str) -> list:
    """Split a reply on '.', '?' and newline, keeping the delimiter."""
    parts = _SENTENCE_BOUNDARY.split(text)
    sentences = []
    current = ""
    for part in parts:
        if part in [".", "?", "\n"]:
            current += part
            if current.strip():
                sentences.append(current.strip())
            current = ""
        else:
            current += part
    if current.strip():
        sentences.append(current.strip())
    return [s for s in sentences if s]


def extract_think_content(response: str) -> str:
    """Drop the content between think tags if present."""
    start_index = response.find("<think>")
    end_index = response.find("</think>")
    if start_index != -1 and end_index != -1:
        return response[:start_index] + response[end_index + len("</think>") :]
    return response


def clean_response(response: str) -> str:
    """Strip think tags, normalize dashes, and trim whitespace."""
    cleaned = response.replace("<think>", "").replace("</think>", "").strip()
    return normalize_dashes(cleaned).strip()
