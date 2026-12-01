"""Keeping a User's Conversations in order (#116): rename, pin, and delete.

Only the Conversation's owner can do any of this. Deleting removes its messages and Citations;
its Answer Log entries stay, without the link to the message (privacy notice: kept for 90
days, even after the Conversation is deleted).
"""

from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow
from pydantic import BaseModel

from docent_api.answers import ConversationNotFound

TITLE_LENGTH = 80


class ConversationSummary(BaseModel):
    id: UUID
    title: str
    updated_at: datetime
    pinned: bool


class BadTitle(Exception):
    """The title is empty or too long; the message says which."""


def _title(title: str) -> str:
    title = " ".join(title.split())
    if not title:
        raise BadTitle("Give the conversation a title.")
    if len(title) > TITLE_LENGTH:
        raise BadTitle(f"Keep the title to {TITLE_LENGTH} characters or fewer.")
    return title


def update_conversation(
    conn: Connection[DictRow],
    user_id: UUID,
    conversation_id: UUID,
    title: str | None = None,
    pinned: bool | None = None,
) -> ConversationSummary:
    """Rename and/or pin or unpin the User's Conversation. Neither counts as activity, so its
    place among the unpinned ones doesn't change."""
    new_title = _title(title) if title is not None else None
    with conn.transaction():
        row = conn.execute(
            """
            update app.conversations set
                title = coalesce(%(title)s, title),
                pinned_at = case
                    when %(pinned)s::boolean is null then pinned_at
                    when %(pinned)s then coalesce(pinned_at, now())
                    else null
                end
            where id = %(id)s and user_id = %(user_id)s
            returning id, title, updated_at, pinned_at is not null as pinned
            """,
            {"title": new_title, "pinned": pinned, "id": conversation_id, "user_id": user_id},
        ).fetchone()
    if row is None:
        raise ConversationNotFound(conversation_id)
    return ConversationSummary.model_validate(row)


def delete_conversation(conn: Connection[DictRow], user_id: UUID, conversation_id: UUID) -> None:
    """Delete the User's Conversation with its messages and Citations. Raises
    ConversationNotFound if it isn't theirs (or is already gone)."""
    with conn.transaction():
        row = conn.execute(
            "delete from app.conversations where id = %s and user_id = %s returning id",
            (conversation_id, user_id),
        ).fetchone()
    if row is None:
        raise ConversationNotFound(conversation_id)
