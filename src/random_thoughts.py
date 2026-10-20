"""Random unprompted "thoughts" posted into configured Discord channels.

A background loop sleeps a random interval (minutes bounded by the
`random_thoughts` block in config.json), picks one configured channel at
random, generates a single short William remark through the same Groq
settings the chat pipeline uses, and posts it as one plain bot message.
Reposting works with zero extra plumbing: replying to any bot message
falls through the reply-reference path in main.on_message.

This module must NOT import main (circular import; main imports this one).
It receives the Discord client and the channel set at spawn time.
"""

import asyncio
import logging
import random
from collections.abc import Iterable

import responses
from paths import resolve_root_relative

logger = logging.getLogger(__name__)

_THOUGHT_PROMPT_PATH = "prompts/random_thought.md"

# gpt-oss spends its output budget on the reasoning channel first. The
# casual chat path reasons little, but the thought prompt makes the model
# deliberate, so cap the analysis and reserve a floor for the final text.
_THOUGHT_REASONING_EFFORT = "low"
_THOUGHT_MIN_MAX_TOKENS = 2000

# Last thought actually posted, used to avoid repeating ourselves
# back-to-back. Module-level state on purpose: one process, one bot.
_LAST_THOUGHT: str | None = None

# Plain single-message send. A thought is short, and one message keeps
# reply targeting unambiguous, so the chat pipeline's per-sentence
# chunking is deliberately NOT used here.
async def _send_thought(channel, text: str) -> None:
    await channel.send(text)


def _load_thought_prompt() -> str:
    """Read the random-thought system prompt from its markdown file."""
    prompt_file = resolve_root_relative(_THOUGHT_PROMPT_PATH)
    with open(prompt_file, "r") as f:
        return f.read().strip()


def _call_groq(cfg: dict, messages: list[dict]) -> str:
    """One Groq completion for the thought prompt; returns stripped text."""
    resp = cfg["groq_client"].chat.completions.create(
        messages=messages,
        model=cfg["CHAT_MODEL"],
        max_tokens=max(int(cfg["MAX_TOKENS"]), _THOUGHT_MIN_MAX_TOKENS),
        temperature=cfg["TEMPERATURE"],
        reasoning_effort=_THOUGHT_REASONING_EFFORT,
    )
    choice = resp.choices[0]
    text = (choice.message.content or "").strip()
    if not text:
        # gpt-oss can answer with only its reasoning channel (often a
        # silent refusal). Log enough to diagnose exactly that.
        reasoning = getattr(choice.message, "reasoning", None) or ""
        logger.warning(
            "Random thought: empty content (finish_reason=%s, "
            "reasoning_len=%d, reasoning head: %r)",
            getattr(choice, "finish_reason", None),
            len(reasoning),
            reasoning[:200],
        )
    return text


def generate_thought_text(previous: str | None) -> str | None:
    """Generate one unprompted William remark via the shared Groq settings.

    Returns the stripped text, or None when generation is unavailable.
    `previous` is the last posted thought; when supplied, one retry is
    made if the model hands it straight back.
    """
    if responses.NO_LLM:
        logger.info("Random thought skipped: offline mode, no LLM calls")
        return None
    try:
        prompt = _load_thought_prompt()
    except (OSError, ValueError) as e:
        logger.error(f"Random thought prompt unavailable: {e}")
        return None

    user_turn = "Post one random unprompted thought to the Discord channel right now."
    if previous:
        user_turn += (
            f"\nYour last thought was: '{previous}'\n"
            "Do not post it again, reword it, or reuse its same punchline."
        )

    cfg = responses.get_settings()
    messages: list[dict] = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": user_turn},
    ]
    try:
        thought = _call_groq(cfg, messages)
    except Exception as e:
        logger.error(f"Random thought generation failed: {e}")
        return None

    if not thought:
        logger.warning("Random thought generation returned an empty response")
        return None
    if previous and thought == previous:
        # One retry against a verbatim repeat, then take what we have.
        try:
            retried = _call_groq(cfg, messages)
            if retried:
                thought = retried
        except Exception as e:
            logger.warning(f"Random thought retry failed: {e}")
    logger.info(f"Random thought generated: {thought[:80]!r}")
    return thought


async def post_random_thought(client, channels: Iterable[int]) -> bool:
    """Generate and post one thought into one random configured channel.

    Skips with a logged warning when the picked channel no longer exists;
    the next cycle simply picks again. Returns True when posted.
    """
    ids = list(channels)
    if not ids:
        logger.warning("Random thought skipped: no channels configured")
        return False

    channel_id = random.choice(ids)
    channel = client.get_channel(channel_id)
    if channel is None:  # dead or removed channel; do not retry this cycle
        logger.warning(
            f"Random thought skipped: channel {channel_id} not found, "
            "retrying on the next cycle"
        )
        return False

    global _LAST_THOUGHT
    # The Groq call is synchronous; offload it so the bot's event loop
    # keeps ticking for other users during the request.
    thought = await asyncio.to_thread(
        generate_thought_text, previous=_LAST_THOUGHT
    )
    if not thought:
        return False
    await _send_thought(channel, thought)
    _LAST_THOUGHT = thought
    return True


async def run_forever(
    client,
    channels: Iterable[int],
    min_minutes: float = 180.0,
    max_minutes: float = 360.0,
) -> None:
    """Loop forever: sleep a random interval, then try to post one thought."""
    ids = set(channels)
    if min_minutes > max_minutes:
        min_minutes, max_minutes = max_minutes, min_minutes
    logger.info(f"Random thoughts loop started (channels: {sorted(ids)})")
    while True:
        delay_min = random.uniform(min_minutes, max_minutes)
        if delay_min >= 1.0:
            logger.info(f"Next random thought in {delay_min:.1f} minutes")
        else:
            logger.info(f"Next random thought in {delay_min * 60:.1f} seconds")
        await asyncio.sleep(delay_min * 60)
        try:
            await post_random_thought(client, ids)
        except Exception as e:
            # Never let one cycle kill the loop.
            logger.error(f"Random thought cycle failed: {e}")
