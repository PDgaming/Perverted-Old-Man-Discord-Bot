"""User memory backed by SQLite (see db.py).

Public API mirrors the old JSON store so callers barely change, with one
addition: every function that touches roles takes an optional ``guild_id``
because Discord roles are per-server.
"""

from typing import Dict, List, Optional

import db

MAX_NOTES_IN_CONTEXT: int = 3
MAX_NOTES_CHARS: int = 400


def upsert_user_profile(
    user_id: int,
    username: str,
    roles: Optional[List[str]] = None,
    display_name: Optional[str] = None,
    guild_id: Optional[str] = None,
) -> str:
    """Create/refresh identity globally + per-guild membership. Keeps notes."""
    key = str(user_id)
    db.upsert_user(key, username=username, display_name=display_name)
    if guild_id is not None:
        db.upsert_member(guild_id, key, roles=roles)
    return key


def find_user(
    user_id: Optional[int] = None, username: Optional[str] = None
) -> Optional[str]:
    return db.find_user(
        str(user_id) if user_id is not None else None, username=username
    )


def suggest_user(username: Optional[str]) -> Optional[str]:
    return db.suggest_user(username)


def resolve_user(
    user_id: Optional[int] = None, username: Optional[str] = None
) -> Dict:
    return db.resolve_user(
        str(user_id) if user_id is not None else None, username=username
    )


def add_note(key: str, note: str, source_guild_id: Optional[str] = None) -> None:
    db.add_note(key, note, source_guild_id=source_guild_id)


def get_stored_profile(key: str, guild_id: Optional[str] = None) -> Dict:
    """Full stored profile dict (for the memory.lookup tool output)."""
    profile = db.get_profile(key)
    if not profile:
        return {}
    roles = db.get_member_roles(guild_id, key) if guild_id is not None else []
    return {
        "username": profile.get("username"),
        "display_name": profile.get("display_name"),
        "roles": roles,
        "notes": profile.get("notes", []),
    }


def profile_to_context(key: str, guild_id: Optional[str] = None) -> str:
    """Render a user's stored profile as a compact string for injection."""
    profile = db.get_profile(key)
    if not profile:
        return ""
    lines = [f"User ID: {key}"]
    if profile.get("username"):
        lines.append(f"Username: {profile['username']}")
    display_name = profile.get("display_name")
    if display_name and display_name != profile.get("username"):
        lines.append(f"Display name: {display_name}")
    roles = db.get_member_roles(guild_id, key) if guild_id is not None else []
    if roles:
        lines.append(f"Roles: {', '.join(roles)}")
    notes = profile.get("notes") or []
    if notes:
        combined = " ".join(notes[-MAX_NOTES_IN_CONTEXT:])
        if len(combined) > MAX_NOTES_CHARS:
            combined = combined[:MAX_NOTES_CHARS].rstrip() + "..."
        lines.append(f"Notes: {combined}")
    return "\n".join(lines)
