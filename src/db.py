"""Guild-scoped SQLite storage for the bot (SQLAlchemy 2.0, sync).

Single bot process, single writer (enforced by the bot.lock singleton guard
in main.py), so a plain sync engine is enough. DB calls happen in the sync
``get_response`` path that already blocks on Groq; no async driver needed.

History scope is the guild: all channels in one server share one thread,
guilds never mix. ``channel_id`` on messages is provenance only.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
    func,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from paths import CHAT_HISTORY_PATH, DB_PATH, USER_MEMORY_PATH, ensure_runtime_dirs

logger = logging.getLogger(__name__)

_WRITE_LOCK = threading.Lock()


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Guild(Base):
    __tablename__ = "guilds"

    guild_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("guilds.guild_id"), nullable=False
    )
    channel_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user|assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    author_user_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    author_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (Index("idx_messages_guild", "guild_id", "id"),)


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    username: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class GuildMember(Base):
    __tablename__ = "guild_members"

    guild_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("guilds.guild_id"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.user_id"), primary_key=True
    )
    roles_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    nickname: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class UserNote(Base):
    __tablename__ = "user_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.user_id"), nullable=False
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    source_guild_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (Index("idx_notes_user", "user_id", "id"),)


_engine = None
_SessionLocal: Optional[sessionmaker] = None


def _apply_pragmas(dbapi_conn, _record) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        ensure_runtime_dirs()
        _engine = create_engine(
            f"sqlite:///{DB_PATH}",
            connect_args={"check_same_thread": False},
        )
        event.listen(_engine, "connect", _apply_pragmas)
        _SessionLocal = sessionmaker(bind=_engine, class_=Session, expire_on_commit=False)
        Base.metadata.create_all(_engine)
    return _engine


def init_db() -> None:
    """Create tables if missing. Safe to call on every startup."""
    get_engine()
    Base.metadata.create_all(get_engine())


def _session() -> Session:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


# ---------------------------------------------------------------------------
# Guilds
# ---------------------------------------------------------------------------


def ensure_guild(guild_id: str, name: Optional[str] = None) -> None:
    with _WRITE_LOCK, _session() as s:
        guild = s.get(Guild, guild_id)
        if guild is None:
            s.add(Guild(guild_id=guild_id, name=name, is_active=True))
            s.commit()
            logger.info(f"Registered guild {guild_id} ({name})")
        else:
            touched = False
            if name and guild.name != name:
                guild.name = name
                touched = True
            if not guild.is_active:
                guild.is_active = True
                touched = True
            if touched:
                s.commit()


def set_guild_active(guild_id: str, active: bool) -> None:
    with _WRITE_LOCK, _session() as s:
        guild = s.get(Guild, guild_id)
        if guild is None:
            s.add(Guild(guild_id=guild_id, is_active=active))
        else:
            guild.is_active = active
        s.commit()


# ---------------------------------------------------------------------------
# Chat history (per guild, both sides saved)
# ---------------------------------------------------------------------------


def get_history(guild_id: str, limit: int) -> list[dict[str, str]]:
    """Return the last ``limit`` turns as [{role, content}], chronological."""
    with _session() as s:
        rows = s.execute(
            select(Message)
            .where(Message.guild_id == guild_id)
            .order_by(Message.id.desc())
            .limit(limit)
        ).scalars().all()
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


def append_turn(
    guild_id: str,
    user_content: str,
    assistant_content: str,
    channel_id: str = "",
    author_user_id: Optional[str] = None,
    author_name: Optional[str] = None,
    keep: int = 10,
) -> None:
    """Append one user+assistant turn atomically, then prune to ``keep``."""
    with _WRITE_LOCK, _session() as s:
        if s.get(Guild, guild_id) is None:
            s.add(Guild(guild_id=guild_id))
            s.flush()
        s.add(
            Message(
                guild_id=guild_id,
                channel_id=channel_id,
                role="user",
                content=user_content,
                author_user_id=author_user_id,
                author_name=author_name,
            )
        )
        s.add(
            Message(
                guild_id=guild_id,
                channel_id=channel_id,
                role="assistant",
                content=assistant_content,
                author_user_id=None,
                author_name=None,
            )
        )
        s.flush()
        # Prune oldest rows beyond the window.
        ids_to_keep = s.execute(
            select(Message.id)
            .where(Message.guild_id == guild_id)
            .order_by(Message.id.desc())
            .limit(keep)
        ).scalars().all()
        if ids_to_keep:
            stale = s.execute(
                select(Message)
                .where(Message.guild_id == guild_id)
                .where(Message.id.notin_(ids_to_keep))
            ).scalars().all()
            for m in stale:
                s.delete(m)
        s.commit()


def guild_message_count(guild_id: str) -> int:
    with _session() as s:
        return s.execute(
            select(func.count()).select_from(Message).where(Message.guild_id == guild_id)
        ).scalar_one()


# ---------------------------------------------------------------------------
# Users / members / notes
# ---------------------------------------------------------------------------


def upsert_user(
    user_id: str,
    username: Optional[str] = None,
    display_name: Optional[str] = None,
) -> str:
    with _WRITE_LOCK, _session() as s:
        user = s.get(User, user_id)
        if user is None:
            s.add(User(user_id=user_id, username=username, display_name=display_name))
        else:
            if username:
                user.username = username
            if display_name:
                user.display_name = display_name
        s.commit()
    return user_id


def upsert_member(
    guild_id: str,
    user_id: str,
    roles: Optional[list[str]] = None,
    nickname: Optional[str] = None,
) -> None:
    """Per-guild roles/nickname. ``None`` roles preserves existing rows."""
    with _WRITE_LOCK, _session() as s:
        if s.get(User, user_id) is None:
            s.add(User(user_id=user_id))
            s.flush()
        if s.get(Guild, guild_id) is None:
            s.add(Guild(guild_id=guild_id))
            s.flush()
        member = s.get(GuildMember, (guild_id, user_id))
        if member is None:
            member = GuildMember(
                guild_id=guild_id,
                user_id=user_id,
                roles_json=json.dumps(list(roles or [])),
                nickname=nickname,
            )
            s.add(member)
        else:
            if roles is not None:
                if roles:
                    member.roles_json = json.dumps(list(roles))
                elif member.roles_json and json.loads(member.roles_json):
                    logger.info(
                        f"Ignoring empty roles update for user {user_id} "
                        f"in guild {guild_id}"
                    )
            if nickname:
                member.nickname = nickname
        s.commit()


def get_member_roles(guild_id: str, user_id: str) -> list[str]:
    with _session() as s:
        member = s.get(GuildMember, (guild_id, user_id))
        if member is None:
            return []
        try:
            return list(json.loads(member.roles_json or "[]"))
        except (json.JSONDecodeError, TypeError):
            return []


FUZZY_AUTO_THRESHOLD = 0.7
FUZZY_SUGGEST_THRESHOLD = 0.6


def normalize_lookup_name(name: str) -> str:
    """Canonical form for user lookup comparisons.

    NFKC + lowercase + strip leading @, surrounding whitespace, and a
    trailing #discriminator. Keeps internal spaces so 'notreal flow'
    still matches, while '@NotRealFlow' and 'name#1234' collapse.
    """
    import re
    import unicodedata

    text = unicodedata.normalize("NFKC", name or "").strip()
    text = text.lstrip("@").strip()
    text = re.sub(r"#\d{1,4}\s*$", "", text).strip()
    return text.lower()


def _parse_mention(text: str) -> Optional[str]:
    import re

    m = re.search(r"<@!?(\d+)>", text or "")
    if m:
        return m.group(1)
    cleaned = (text or "").strip()
    if cleaned.isdigit() and len(cleaned) >= 5:
        return cleaned
    return None


def resolve_user(
    user_id: Optional[str] = None, username: Optional[str] = None
) -> dict[str, Any]:
    """Deterministic identity resolution for memory.lookup.

    Returns a dict, never raises on miss:
    - {"status": "hit", "user_id": ..., "match_type": ...,
       "matched_as": ...} on exact, mention, or confident fuzzy match.
    - {"status": "ambiguous", "candidates": [...]} when several names
      score close together or the best score is suggest-only.
    - {"status": "miss"} when nothing is close.

    match_type is one of: exact_id, mention, exact_username,
    exact_display, fuzzy_username, fuzzy_display.
    """
    import difflib

    with _session() as s:
        if user_id is not None:
            key = str(user_id).strip()
            if key and s.get(User, key) is not None:
                return {
                    "status": "hit",
                    "user_id": key,
                    "match_type": "exact_id",
                    "matched_as": None,
                }
        if username:
            mention_id = _parse_mention(username)
            if mention_id and s.get(User, mention_id) is not None:
                return {
                    "status": "hit",
                    "user_id": mention_id,
                    "match_type": "mention",
                    "matched_as": None,
                }
            needle = normalize_lookup_name(username)
            if needle:
                row = s.execute(
                    select(User).where(func.lower(User.username) == needle)
                ).scalars().first()
                if row is not None:
                    return {
                        "status": "hit",
                        "user_id": row.user_id,
                        "match_type": "exact_username",
                        "matched_as": row.username,
                    }
                row = s.execute(
                    select(User).where(func.lower(User.display_name) == needle)
                ).scalars().first()
                if row is not None:
                    return {
                        "status": "hit",
                        "user_id": row.user_id,
                        "match_type": "exact_display",
                        "matched_as": row.display_name,
                    }
                # Fuzzy pass over every known username + display name.
                scored: list[tuple[float, str, str, str]] = []
                for user in s.execute(select(User)).scalars().all():
                    for kind, name in (
                        ("username", user.username),
                        ("display", user.display_name),
                    ):
                        if not name:
                            continue
                        cand_norm = normalize_lookup_name(name)
                        if not cand_norm:
                            continue
                        if needle == cand_norm:
                            return {
                                "status": "hit",
                                "user_id": user.user_id,
                                "match_type": f"exact_{kind}",
                                "matched_as": name,
                            }
                        score = difflib.SequenceMatcher(
                            None, needle, cand_norm
                        ).ratio()
                        scored.append((score, user.user_id, kind, name))
                if scored:
                    scored.sort(key=lambda t: t[0], reverse=True)
                    best_score = scored[0][0]
                    if best_score >= FUZZY_AUTO_THRESHOLD:
                        _, uid, kind, name = scored[0]
                        return {
                            "status": "hit",
                            "user_id": uid,
                            "match_type": f"fuzzy_{kind}",
                            "matched_as": name,
                        }
                    if best_score >= FUZZY_SUGGEST_THRESHOLD:
                        seen: set[str] = set()
                        candidates: list[dict[str, Any]] = []
                        for score, uid, kind, name in scored:
                            if score < FUZZY_SUGGEST_THRESHOLD or uid in seen:
                                continue
                            if len(candidates) >= 3:
                                break
                            seen.add(uid)
                            candidates.append(
                                {
                                    "user_id": uid,
                                    "username": s.get(User, uid).username
                                    if s.get(User, uid)
                                    else None,
                                    "score": round(score, 3),
                                }
                            )
                        return {"status": "ambiguous", "candidates": candidates}
    return {"status": "miss"}


def find_user(
    user_id: Optional[str] = None, username: Optional[str] = None
) -> Optional[str]:
    with _session() as s:
        if user_id is not None:
            if s.get(User, str(user_id)) is not None:
                return str(user_id)
        if username:
            result = resolve_user(username=username)
            # resolve_user opens its own session; re-check here cheaply.
            if result.get("status") == "hit":
                return result["user_id"]
            needle = username.lower()
            row = s.execute(
                select(User).where(func.lower(User.username) == needle)
            ).scalars().first()
            if row is None:
                row = s.execute(
                    select(User).where(func.lower(User.display_name) == needle)
                ).scalars().first()
            if row is not None:
                return row.user_id
    return None


def suggest_user(username: Optional[str]) -> Optional[str]:
    if not username:
        return None

    result = resolve_user(username=username)
    if result.get("status") == "hit":
        return result.get("matched_as")
    if result.get("status") == "ambiguous":
        candidates = result.get("candidates") or []
        if candidates:
            with _session() as s:
                user = s.get(User, candidates[0]["user_id"])
                if user is not None:
                    return user.username or user.display_name
    return None


def add_note(user_id: str, note: str, source_guild_id: Optional[str] = None) -> None:
    note = note.strip()
    if not note:
        return
    with _WRITE_LOCK, _session() as s:
        existing = s.execute(
            select(UserNote).where(
                UserNote.user_id == user_id, UserNote.note == note
            )
        ).scalars().first()
        if existing is not None:
            return
        s.add(UserNote(user_id=user_id, note=note, source_guild_id=source_guild_id))
        s.commit()


def get_profile(user_id: str) -> dict[str, Any]:
    """Global profile (identity + notes) for model injection."""
    with _session() as s:
        user = s.get(User, user_id)
        if user is None:
            return {}
        notes = s.execute(
            select(UserNote.note)
            .where(UserNote.user_id == user_id)
            .order_by(UserNote.id.desc())
            .limit(10)
        ).scalars().all()
    return {
        "user_id": user_id,
        "username": user.username,
        "display_name": user.display_name,
        "notes": list(reversed(notes)),
    }


# ---------------------------------------------------------------------------
# Legacy JSON migration (one-shot)
# ---------------------------------------------------------------------------


def migrate_legacy_json(guild_id: str) -> dict[str, int]:
    """Import chat_history.json + user_memory.json under ``guild_id``.

    Runs only when the guild has no messages yet, so restarts never
    duplicate. Returns counts of imported messages/users/notes.
    """
    if guild_message_count(guild_id) > 0:
        return {"messages": 0, "users": 0, "notes": 0}

    imported_messages = 0
    imported_users = 0
    imported_notes = 0

    if os.path.exists(CHAT_HISTORY_PATH):
        try:
            with open(CHAT_HISTORY_PATH, "r") as f:
                history = json.load(f)
            turns = [
                m
                for m in history
                if isinstance(m, dict)
                and m.get("role") in ("user", "assistant")
                and (m.get("content") or "").strip()
            ]
            # Pair user->assistant like the old saver did.
            with _WRITE_LOCK, _session() as s:
                if s.get(Guild, guild_id) is None:
                    s.add(Guild(guild_id=guild_id, name="legacy import"))
                    s.flush()
                i = 0
                while i < len(turns):
                    u = turns[i]
                    a = turns[i + 1] if i + 1 < len(turns) else None
                    if u["role"] == "user" and a and a["role"] == "assistant":
                        author = None
                        content = u["content"]
                        if ">" in content:
                            author, _, content = content.partition(">")
                        s.add(
                            Message(
                                guild_id=guild_id,
                                channel_id="",
                                role="user",
                                content=u["content"],
                                author_name=(author or "").strip() or None,
                            )
                        )
                        s.add(
                            Message(
                                guild_id=guild_id,
                                channel_id="",
                                role="assistant",
                                content=a["content"],
                            )
                        )
                        imported_messages += 2
                        i += 2
                    else:
                        i += 1
                s.commit()
            logger.info(f"Migrated {imported_messages} legacy messages to {guild_id}")
        except (IOError, json.JSONDecodeError) as e:
            logger.error(f"Legacy chat history migration failed: {e}")

    if os.path.exists(USER_MEMORY_PATH):
        try:
            with open(USER_MEMORY_PATH, "r") as f:
                store = json.load(f)
            if isinstance(store, dict):
                for key, profile in store.items():
                    if not isinstance(profile, dict):
                        continue
                    upsert_user(
                        str(key),
                        username=profile.get("username"),
                        display_name=profile.get("display_name"),
                    )
                    upsert_member(
                        guild_id,
                        str(key),
                        roles=profile.get("roles") or [],
                    )
                    imported_users += 1
                    for note in profile.get("notes") or []:
                        if isinstance(note, str) and note.strip():
                            add_note(str(key), note, source_guild_id=guild_id)
                            imported_notes += 1
            logger.info(
                f"Migrated {imported_users} legacy users, {imported_notes} notes"
            )
        except (IOError, json.JSONDecodeError) as e:
            logger.error(f"Legacy user memory migration failed: {e}")

    return {
        "messages": imported_messages,
        "users": imported_users,
        "notes": imported_notes,
    }
