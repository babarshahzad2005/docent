"""Keeping a User's Conversations in order (#116): rename, pin, and delete; and exporting one
to Markdown (#118).

Only the Conversation's owner can do any of this. Deleting removes its messages and Citations;
its Answer Log entries stay, without the link to the message (privacy notice: kept for 90
days, even after the Conversation is deleted).
"""

import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow
from pydantic import BaseModel

from docent_api.answers import ConversationNotFound, load_conversation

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


_MARKER = re.compile(r"\[(\d{1,2})\]")


def export_markdown(conn: Connection[DictRow], user_id: UUID, conversation_id: UUID) -> str:
    """The User's Conversation as Markdown (#118): each question and answer, then the sources
    it cites with their passages quoted, numbered as the app shows them. A passage the User
    can no longer read is left out, as the app leaves it out. Raises ConversationNotFound."""
    conversation = load_conversation(conn, user_id, conversation_id)
    lines = [f"# {_one_line(conversation['title'])}", ""]
    today = datetime.now(UTC)
    lines += [f"Exported from Docent on {today.day} {today:%B %Y}.", ""]
    question: str | None = None
    for message in conversation["messages"]:
        if message["role"] == "user":
            question = message["content"]
            continue
        lines += [f"## {_one_line(question or 'Question')}", ""]
        lines += _answer(message)
        question = None
    if question is not None:  # asked last, with no answer saved
        lines += [f"## {_one_line(question)}", "", "*No answer was saved.*", ""]
    return "\n".join(lines).rstrip() + "\n"


def _answer(message: dict[str, Any]) -> list[str]:
    citations = {c["number"]: c for c in message["citations"]}
    shown = _shown_numbers(message["content"], citations)

    def renumber(match: re.Match[str]) -> str:
        number = int(match.group(1))
        return f"[{shown[number]}]" if number in shown else match.group(0)

    lines = [_MARKER.sub(renumber, message["content"]).strip() or "(No answer.)", ""]
    if message["status"] in ("interrupted", "streaming"):  # streaming: never finished
        lines += ["*This answer was cut off.*", ""]
    elif message["status"] == "failed":
        lines += ["*Docent couldn't answer this.*", ""]
    if not shown:
        return lines
    declined = message["outcome"] == "declined"
    lines += ["**Closest passages**" if declined else "**Sources**", ""]
    for number, display in sorted(shown.items(), key=lambda item: item[1]):
        citation = citations[number]
        where = " \u203a ".join([citation["document_name"], *citation["heading_path"]])
        if citation["page"] is not None:
            where += f", page {citation['page']}"
        lines += [f"[{display}] {_one_line(where)}", ""]
        if citation["passage"]:
            lines += [*(f"> {line}".rstrip() for line in citation["passage"].splitlines()), ""]
        elif citation.get("access_lost"):
            lines += ["*You no longer have access to this passage.*", ""]
    return lines


def _shown_numbers(answer: str, citations: dict[int, Any]) -> dict[int, int]:
    """Citation numbers as the app shows them (displayNumbers in the web app): 1, 2, 3… in
    the order the answer first cites them, then the rest in their own order."""
    shown: dict[int, int] = {}
    cited = [int(m.group(1)) for m in _MARKER.finditer(answer) if int(m.group(1)) in citations]
    for number in [*cited, *sorted(citations)]:
        shown.setdefault(number, len(shown) + 1)
    return shown


def _one_line(text: str) -> str:
    return " ".join(text.split())
