"""Discord object plumbing shared by commands and event handlers.

Pure-ish helpers over Discord objects: role names, reply fetching, and
role fallback. Response policy (what to send, when to ignore) stays with
the callers.
"""

from discord import NotFound


def extract_role_names(source):
    """Return role names excluding @everyone, or None if roles are unavailable.

    Returns None (unknown) when the object has no usable ``roles`` attribute
    so callers can preserve previously stored roles instead of wiping them
    with ``[]``. An empty list means the member genuinely has no extra roles.
    """
    roles = getattr(source, "roles", None)
    if roles is None:
        return None
    try:
        names = []
        for r in roles:
            is_default = getattr(r, "is_default", False)
            try:
                default = is_default() if callable(is_default) else bool(is_default)
            except Exception:
                default = False
            name = getattr(r, "name", None) or str(r)
            if default or name == "@everyone":
                continue
            names.append(name)
        return names
    except TypeError:
        return None


def resolve_roles(primary, fallback):
    """Role names from primary, falling back when primary roles are unknown."""
    roles = extract_role_names(primary)
    if roles is None:
        roles = extract_role_names(fallback)
    return roles


async def fetch_message_or_none(channel, message_id):
    """Fetch a referenced message, returning None when it no longer exists.

    Other errors propagate so callers apply their own policy.
    """
    try:
        return await channel.fetch_message(message_id)
    except NotFound:
        return None


async def fetch_reply_context(channel, message_id):
    """Fetch a referenced message, returning (content, author name).

    Returns (None, None) when the message no longer exists. Other
    errors propagate so callers apply their own policy.
    """
    original = await fetch_message_or_none(channel, message_id)
    if original is None:
        return None, None
    return original.content, str(original.author)
