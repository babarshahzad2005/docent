"""Thumbs up or down on an answer (#119), saved on its Answer Log entry.

Nothing is learned from a rating automatically: ratings are read by people, who may turn a
rated Demo Collection answer into an Eval Set question.
"""

from typing import Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow
from pydantic import BaseModel, Field, field_validator

Reason = Literal["incorrect", "incomplete", "unsupported", "should_answer", "other"]


class Rating(BaseModel):
    rating: Literal["up", "down"]
    reason: Reason | None = None
    """Why a thumbs-down: wrong, missed something, not supported by its sources, or it
    declined when the documents do say. Ignored with a thumbs-up."""
    note: str | None = Field(default=None, max_length=500)
    """Anything else the reader wants to say about a thumbs-down. Ignored with a thumbs-up."""

    @field_validator("note")
    @classmethod
    def _blank_is_none(cls, note: str | None) -> str | None:
        return note.strip() or None if note is not None else None


class AnswerNotFound(Exception):
    """No such answer, or not the User's."""


class AnswerStillSaving(Exception):
    """The User's answer has finished streaming, but its Answer Log entry isn't saved yet."""


def rate_answer(conn: Connection[DictRow], user_id: UUID, message_id: UUID, rating: Rating) -> None:
    """Save the User's rating of one of their answers, replacing any earlier one."""
    down = rating.rating == "down"
    row = conn.execute(
        """
        update app.answer_logs l
        set rating = %(rating)s, rating_reason = %(reason)s, rating_note = %(note)s,
            rated_at = now()
        from app.messages m
        join app.conversations c on c.id = m.conversation_id
        where l.message_id = m.id and m.id = %(message)s and m.role = 'assistant'
          and c.user_id = %(user)s
        returning l.id
        """,
        {
            "rating": rating.rating,
            "reason": rating.reason if down else None,
            "note": rating.note if down else None,
            "message": message_id,
            "user": user_id,
        },
    ).fetchone()
    if row is None:
        mine = conn.execute(
            """
            select 1 from app.messages m
            join app.conversations c on c.id = m.conversation_id
            where m.id = %s and m.role = 'assistant' and c.user_id = %s
            """,
            (message_id, user_id),
        ).fetchone()
        raise AnswerStillSaving(message_id) if mine else AnswerNotFound(message_id)
