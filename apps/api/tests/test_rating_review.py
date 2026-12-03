"""`docent-ratings` (#119): thumbs-down Demo answers listed, and promoted to the Eval Set
unreviewed."""

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from docent_api.demo import demo_collection
from docent_api.rating_review import promote, thumbs_down

PASSAGE = "Statutory Sick Pay is paid for up to 28 weeks."


@pytest.fixture
def demo(conn: Connection[DictRow]) -> tuple[UUID, UUID]:
    """The Demo Collection, with one Document of one passage."""
    collection = demo_collection(conn)
    document = conn.execute(
        """
        insert into app.documents (collection_id, name, size_bytes, storage_path, status)
        values (%s, 'ssp.md', 10, %s, 'indexed') returning id
        """,
        (collection, f"demo/{uuid4()}"),
    ).fetchone()
    assert document is not None
    conn.execute(
        """
        insert into app.chunks (document_id, collection_id, ordinal, content, content_hash)
        values (%s, %s, 0, %s, 'h')
        """,
        (document["id"], collection, PASSAGE),
    )
    conn.commit()
    return collection, document["id"]


def logged(
    conn: Connection[DictRow],
    scope: list[UUID],
    document: UUID,
    question: str = "How long is SSP paid for?",
    rating: str | None = "down",
) -> UUID:
    row = conn.execute(
        """
        insert into app.answer_logs (question, scope, retrieved, prompt, answer, outcome,
                                     channel, rating, rating_reason, rating_note)
        values (%s, %s, %s, '', 'I couldn’t find that.', 'declined', 'public', %s,
                %s, %s)
        returning id
        """,
        (
            question,
            scope,
            Jsonb([{"number": 1, "document_id": str(document)}]),
            rating,
            "should_answer" if rating == "down" else None,
            "It's in the SSP guide" if rating == "down" else None,
        ),
    ).fetchone()
    assert row is not None
    conn.commit()
    return UUID(str(row["id"]))


def eval_set(tmp_path: Path) -> Path:
    path = tmp_path / "eval-set.jsonl"
    path.write_text(
        json.dumps(
            {
                "id": "old",
                "question": "Old?",
                "kind": "unanswerable",
                "expected": [],
                "reviewed": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def test_lists_only_thumbs_down_answers_on_the_demo_alone(
    conn: Connection[DictRow], demo: tuple[UUID, UUID]
) -> None:
    collection, document = demo
    down = logged(conn, [collection], document)
    logged(conn, [collection], document, "Liked?", rating="up")
    other = conn.execute(
        "insert into app.collections (name) values ('Team') returning id"
    ).fetchone()
    assert other is not None
    logged(conn, [collection, other["id"]], document, "Asked of two?")

    rated = thumbs_down(conn)

    assert [row["id"] for row in rated] == [down]
    assert rated[0]["documents"] == ["ssp.md"]
    assert rated[0]["rating_note"] == "It's in the SSP guide"


def test_promotes_a_question_unreviewed(
    conn: Connection[DictRow], demo: tuple[UUID, UUID], tmp_path: Path
) -> None:
    collection, document = demo
    answer = logged(conn, [collection], document, "  How long is   SSP paid for? ")
    path = eval_set(tmp_path)

    promote(conn, answer, "ssp-weeks", [{"document": "ssp.md", "contains": "up to 28 weeks"}], path)

    added = json.loads(path.read_text(encoding="utf-8").splitlines()[-1])
    assert added == {
        "id": "ssp-weeks",
        "question": "How long is SSP paid for?",
        "kind": "answerable",
        "expected": [{"document": "ssp.md", "contains": "up to 28 weeks"}],
        "reviewed": False,
    }


def test_refuses_an_expected_passage_the_demo_doesnt_have(
    conn: Connection[DictRow], demo: tuple[UUID, UUID], tmp_path: Path
) -> None:
    collection, document = demo
    answer = logged(conn, [collection], document)
    path = eval_set(tmp_path)
    before = path.read_text(encoding="utf-8")

    with pytest.raises(SystemExit, match="contains"):
        promote(conn, answer, "ssp-weeks", [{"document": "ssp.md", "contains": "52 weeks"}], path)
    with pytest.raises(SystemExit, match="already has"):
        promote(conn, answer, "old", [], path)

    assert path.read_text(encoding="utf-8") == before
