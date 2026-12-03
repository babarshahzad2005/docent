"""Thumbs up or down on an answer (#119): saved on its Answer Log entry, replaced when changed."""

from uuid import UUID

import pytest
from psycopg import Connection
from psycopg.rows import DictRow
from pydantic import ValidationError
from test_answers import (  # the same database pool, and no weak-retrieval decline
    LEAVE,
    QUOTES,
    ScriptedModel,
    _no_weak_retrieval_decline,  # noqa: F401
    _pool,  # noqa: F401
    add,
    ask,
    make_user,
)

from docent_api.answers import Started, load_conversation
from docent_api.auth import AuthUser
from docent_api.ratings import AnswerNotFound, AnswerStillSaving, Rating, rate_answer


@pytest.fixture
def reader(conn: Connection[DictRow]) -> AuthUser:
    user = make_user(conn)
    add(conn, user, "leave.md", LEAVE)
    return user


def answered(user: AuthUser) -> tuple[UUID, UUID]:
    model = ScriptedModel(["Up to 10 days carry over [1].", QUOTES])
    start = ask(user, "How much unused annual leave carries over?", model)[0]
    assert isinstance(start, Started) and start.message_id and start.conversation_id
    return UUID(start.conversation_id), UUID(start.message_id)


def logged(conn: Connection[DictRow], message_id: UUID) -> tuple[object, ...]:
    row = conn.execute(
        "select rating, rating_reason, rating_note, rated_at is not null as rated"
        " from app.answer_logs where message_id = %s",
        (message_id,),
    ).fetchone()
    assert row is not None
    return tuple(row.values())


def test_a_thumbs_down_saves_its_reason_and_note(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    _, message = answered(reader)

    rate_answer(
        conn, reader.id, message, Rating(rating="down", reason="incomplete", note=" Missed one ")
    )

    assert logged(conn, message) == ("down", "incomplete", "Missed one", True)


def test_changing_your_mind_replaces_the_rating(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    conversation, message = answered(reader)
    rate_answer(conn, reader.id, message, Rating(rating="down", reason="incorrect", note="No"))

    rate_answer(conn, reader.id, message, Rating(rating="up", reason="other", note="ignored"))

    assert logged(conn, message) == ("up", None, None, True)
    answer = load_conversation(conn, reader.id, conversation)["messages"][1]
    assert (answer["rating"], answer["rating_reason"]) == ("up", None)


def test_an_unrated_answer_shows_no_rating(conn: Connection[DictRow], reader: AuthUser) -> None:
    conversation, _ = answered(reader)

    answer = load_conversation(conn, reader.id, conversation)["messages"][1]

    assert answer["rating"] is None


def test_only_answers_can_be_rated(conn: Connection[DictRow], reader: AuthUser) -> None:
    conversation, _ = answered(reader)
    question = load_conversation(conn, reader.id, conversation)["messages"][0]["id"]

    with pytest.raises(AnswerNotFound):
        rate_answer(conn, reader.id, question, Rating(rating="up"))


def test_a_note_is_kept_short() -> None:
    with pytest.raises(ValidationError):
        Rating(rating="down", note="x" * 501)


def test_an_answer_whose_log_isnt_saved_yet_says_so(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    _, message = answered(reader)
    conn.execute("delete from app.answer_logs where message_id = %s", (message,))

    with pytest.raises(AnswerStillSaving):
        rate_answer(conn, reader.id, message, Rating(rating="up"))


def test_a_reason_needs_a_thumbs_down(conn: Connection[DictRow], reader: AuthUser) -> None:
    import psycopg

    _, message = answered(reader)

    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute(
            "update app.answer_logs set rating_reason = 'other' where message_id = %s", (message,)
        )
