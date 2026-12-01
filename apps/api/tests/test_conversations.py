"""Renaming, pinning and deleting Conversations (#116), against a real database."""

from uuid import UUID, uuid4

import pytest
from psycopg import Connection
from psycopg.rows import DictRow

from docent_api.answers import ConversationNotFound, list_conversations
from docent_api.auth import AuthUser
from docent_api.conversations import BadTitle, delete_conversation, update_conversation
from docent_api.library import ensure_user


def a_user(conn: Connection[DictRow]) -> AuthUser:
    user = AuthUser(id=uuid4(), email=f"{uuid4().hex[:8]}@example.com")
    ensure_user(conn, user)
    conn.commit()
    return user


def a_conversation(conn: Connection[DictRow], user: AuthUser, title: str, minutes_ago: int) -> UUID:
    row = conn.execute(
        """
        insert into app.conversations (user_id, title, updated_at)
        values (%s, %s, now() - make_interval(mins => %s)) returning id
        """,
        (user.id, title, minutes_ago),
    ).fetchone()
    assert row is not None
    message = conn.execute(
        "insert into app.messages (conversation_id, role, content, status)"
        " values (%s, 'user', %s, 'complete') returning id",
        (row["id"], title),
    ).fetchone()
    assert message is not None
    conn.execute(
        "insert into app.answer_logs (message_id, user_id, question, scope, retrieved, prompt,"
        " outcome) values (%s, %s, %s, '{}', '[]', '', 'answered')",
        (message["id"], user.id, title),
    )
    conn.commit()
    conversation_id: UUID = row["id"]
    return conversation_id


def titles(conn: Connection[DictRow], user: AuthUser) -> list[str]:
    rows = list_conversations(conn, user.id)
    conn.commit()
    return [row["title"] for row in rows]


def test_pinned_conversations_come_first(conn: Connection[DictRow]) -> None:
    user = a_user(conn)
    old = a_conversation(conn, user, "Old", 60)
    a_conversation(conn, user, "Newer", 30)
    middle = a_conversation(conn, user, "Middle", 45)
    a_conversation(conn, user, "Newest", 1)

    update_conversation(conn, user.id, old, pinned=True)
    pinned = update_conversation(conn, user.id, middle, pinned=True)

    assert pinned.pinned
    # Pinned first, then the rest; each most recently active first. Pinning isn't activity.
    assert titles(conn, user) == ["Middle", "Old", "Newest", "Newer"]
    assert not update_conversation(conn, user.id, old, pinned=False).pinned
    assert titles(conn, user) == ["Middle", "Newest", "Newer", "Old"]


def test_renaming_tidies_the_title_and_keeps_the_rest(conn: Connection[DictRow]) -> None:
    user = a_user(conn)
    chat = a_conversation(conn, user, "how to play chess", 5)
    update_conversation(conn, user.id, chat, pinned=True)

    renamed = update_conversation(conn, user.id, chat, title="  Chess   openings ")

    assert renamed.title == "Chess openings"
    assert renamed.pinned  # renaming leaves the pin alone
    for bad in ("   ", "x" * 81):
        with pytest.raises(BadTitle):
            update_conversation(conn, user.id, chat, title=bad)


def test_deleting_keeps_the_answer_log_unlinked(conn: Connection[DictRow]) -> None:
    user = a_user(conn)
    chat = a_conversation(conn, user, "Leave", 5)

    delete_conversation(conn, user.id, chat)

    assert titles(conn, user) == []
    messages = conn.execute(
        "select count(*) as n from app.messages where conversation_id = %s", (chat,)
    ).fetchone()
    log = conn.execute(
        "select message_id, question from app.answer_logs where user_id = %s", (user.id,)
    ).fetchone()
    conn.commit()
    assert messages is not None and messages["n"] == 0
    assert log == {"message_id": None, "question": "Leave"}
    with pytest.raises(ConversationNotFound):
        delete_conversation(conn, user.id, chat)


def test_only_the_owner(conn: Connection[DictRow]) -> None:
    owner, other = a_user(conn), a_user(conn)
    chat = a_conversation(conn, owner, "Mine", 5)

    with pytest.raises(ConversationNotFound):
        update_conversation(conn, other.id, chat, title="Theirs")
    with pytest.raises(ConversationNotFound):
        delete_conversation(conn, other.id, chat)
    assert titles(conn, owner) == ["Mine"]


def test_an_answer_finishing_after_its_conversation_was_deleted_is_still_logged(
    database_url: str, conn: Connection[DictRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from docent_api.answers import Turn, _finish

    user = a_user(conn)
    chat = a_conversation(conn, user, "Leave", 5)
    row = conn.execute(
        "insert into app.messages (conversation_id, role, content, status)"
        " values (%s, 'assistant', '', 'streaming') returning id",
        (chat,),
    ).fetchone()
    conn.commit()
    assert row is not None
    turn = Turn(user.id, "Leave?", [], chat, row["id"], answer="Ten days.")
    delete_conversation(conn, user.id, chat)  # while the answer was still streaming

    pool = ConnectionPool(
        database_url, min_size=0, max_size=1, kwargs={"row_factory": dict_row}, open=True
    )
    monkeypatch.setattr("docent_api.answers.get_pool", lambda: pool)
    try:
        _finish(turn, "complete", "answered", None, 10.0, "test")
    finally:
        pool.close()

    log = conn.execute(
        "select message_id, answer from app.answer_logs where question = 'Leave?'"
    ).fetchone()
    conn.commit()
    assert log == {"message_id": None, "answer": "Ten days."}


def test_search_finds_words_in_titles_questions_and_answers(conn: Connection[DictRow]) -> None:
    user, other = a_user(conn), a_user(conn)
    chess = a_conversation(conn, user, "how to play chess", 10)
    leave = a_conversation(conn, user, "Holiday", 5)
    conn.execute(
        "insert into app.messages (conversation_id, role, content, status)"
        " values (%s, 'assistant', 'Most workers get 5.6 weeks of paid leave [1].', 'complete')",
        (leave,),
    )
    a_conversation(conn, other, "Chess openings", 1)  # someone else's
    conn.commit()

    def found(search: str) -> list[UUID]:
        rows = list_conversations(conn, user.id, search=search)
        conn.commit()
        return [row["id"] for row in rows]

    assert found("CHESS") == [chess]  # the title, ignoring case; never someone else's
    assert found("paid leave") == [leave]  # every word, here from an answer
    assert found("weeks chess") == []  # each word must be in the same Conversation
    assert found("100%") == []  # % and _ are taken literally
    assert found("   ") == [leave, chess]  # no words: everything


def test_export_has_the_title_questions_and_answers(conn: Connection[DictRow]) -> None:
    from docent_api.conversations import export_markdown

    user, other = a_user(conn), a_user(conn)
    chat = a_conversation(conn, user, "Leave", 5)
    conn.execute(
        "insert into app.messages (conversation_id, role, content, status, outcome)"
        " values (%s, 'assistant', 'Ten days carry over.', 'complete', 'answered')",
        (chat,),
    )
    conn.commit()

    markdown = export_markdown(conn, user.id, chat)

    assert markdown.startswith("# Leave\n\nExported from Docent on ")
    assert "## Leave\n\nTen days carry over.\n" in markdown
    with pytest.raises(ConversationNotFound):
        export_markdown(conn, other.id, chat)
