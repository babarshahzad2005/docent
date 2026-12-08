"""How an answer was grounded (#120): what the debug panel shows, and to whom."""

from uuid import UUID, uuid4

import pytest
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb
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

from docent_api.answers import Started
from docent_api.auth import AuthUser
from docent_api.collection_settings import create_collection
from docent_api.debugging import DebugNotFound, answer_debug, visitor_answer_debug


@pytest.fixture
def reader(conn: Connection[DictRow]) -> AuthUser:
    user = make_user(conn)
    add(conn, user, "leave.md", LEAVE)
    return user


def answered(user: AuthUser) -> UUID:
    model = ScriptedModel(["Up to 10 days carry over [1].", QUOTES])
    start = ask(user, "How much unused annual leave carries over?", model)[0]
    assert isinstance(start, Started) and start.message_id
    return UUID(start.message_id)


def test_it_shows_the_search_the_passages_the_checks_and_the_prompt(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    shown = answer_debug(conn, reader.id, answered(reader))

    assert shown.searched_question == "How much unused annual leave carries over?"
    first = shown.passages[0]
    assert (first.number, first.document_name) == (1, "leave.md")
    assert first.vector_rank is not None or first.keyword_rank is not None
    assert shown.claims[0].citations[0].verified
    assert "up to 10 days carries into the next year" in shown.prompt
    assert shown.outcome == "answered"


def test_nobody_else_sees_it(conn: Connection[DictRow], reader: AuthUser) -> None:
    message = answered(reader)
    other = make_user(conn, "other@example.com")

    with pytest.raises(DebugNotFound):
        answer_debug(conn, other.id, message)


def test_it_is_withheld_once_a_document_it_drew_on_moves_out_of_reach(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    message = answered(reader)
    owner = make_user(conn, "owner@example.com")
    elsewhere = create_collection(conn, owner.id, "Not yours").id
    conn.execute("update app.documents set collection_id = %s", (elsewhere,))
    conn.commit()

    with pytest.raises(DebugNotFound):
        answer_debug(conn, reader.id, message)


def test_a_viewer_of_a_shared_collection_does_not_see_it(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    message = answered(reader)
    conn.execute("update app.memberships set role = 'viewer' where user_id = %s", (reader.id,))
    conn.commit()

    with pytest.raises(DebugNotFound):
        answer_debug(conn, reader.id, message)


def visitors_answer(conn: Connection[DictRow], reader: AuthUser, demo: bool) -> tuple[UUID, UUID]:
    """A Visitor's answer from a Collection of the reader's, made the Demo Collection or not.
    (Personal Collections are never public, so the Document moves to a team one.)"""
    team = create_collection(conn, reader.id, "Team").id
    conn.execute("update app.documents set collection_id = %s", (team,))
    conn.execute("update app.chunks set collection_id = %s", (team,))
    collection = conn.execute("select collection_id, id from app.documents limit 1").fetchone()
    assert collection is not None
    chunk = conn.execute(
        "select id from app.chunks where document_id = %s limit 1", (collection["id"],)
    ).fetchone()
    assert chunk is not None
    conn.execute(
        "update app.collections set public = true, is_demo = %s where id = %s",
        (demo, collection["collection_id"]),
    )
    answer = uuid4()
    conn.execute(
        """
        insert into app.answer_logs (id, question, scope, retrieved, prompt, outcome, channel)
        values (%s, 'Leave?', array[%s]::uuid[], %s, 'the prompt', 'answered', 'public')
        """,
        (
            answer,
            collection["collection_id"],
            Jsonb(
                [
                    {
                        "number": 1,
                        "chunk_id": str(chunk["id"]),
                        "document_id": str(collection["id"]),
                        "score": 0.03,
                        "vector_rank": 1,
                        "keyword_rank": None,
                    }
                ]
            ),
        ),
    )
    conn.commit()
    return collection["collection_id"], answer


def test_a_visitor_sees_it_for_a_demo_collection_answer(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    collection, answer = visitors_answer(conn, reader, demo=True)

    shown = visitor_answer_debug(conn, collection, answer)

    assert (shown.prompt, shown.passages[0].document_name) == ("the prompt", "leave.md")
    with pytest.raises(DebugNotFound):
        visitor_answer_debug(conn, uuid4(), answer)


def test_other_public_collections_do_not_show_it(
    conn: Connection[DictRow], reader: AuthUser
) -> None:
    collection, answer = visitors_answer(conn, reader, demo=False)

    with pytest.raises(DebugNotFound):
        visitor_answer_debug(conn, collection, answer)
