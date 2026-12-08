"""How an answer was grounded (#120): what its Answer Log entry recorded, for the debug panel.

It shows the question as searched, each passage the answer model was given with its ranks
and scores, how its Citations were checked, and the whole prompt. The prompt holds the
passages' text, so the panel is shown only to someone who may still read and manage every
Document it drew on: the User who asked, while an Owner or Editor of every Collection searched
(Viewers of a shared Collection see answers, not how they were made), and anyone at all for
an answer from the Demo Collection alone (PRD decision log, 2026-11-15). A Visitor sees it
through the answer's id, as for a rating, for a day.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow
from pydantic import BaseModel

_MANAGES = ("owner", "editor")


class DebugPassage(BaseModel):
    number: int
    """The passage's number in the prompt, as Citations give it."""
    document_name: str | None
    """None once its Document is deleted."""
    heading_path: list[str]
    vector_rank: int | None
    """Its rank by meaning; None if only the keyword search found it."""
    similarity: float | None
    keyword_rank: int | None
    """Its rank by keywords; None if only the meaning search found it."""
    score: float
    """The fused score both ranks gave it."""
    rerank_score: float | None
    """The reranker's score; None when reranking wasn't used."""


class DebugCitation(BaseModel):
    number: int
    quote: str | None
    verified: bool
    reason: str | None


class DebugClaim(BaseModel):
    text: str
    kept: bool
    citations: list[DebugCitation]


class AnswerDebug(BaseModel):
    question: str
    searched_question: str
    """The question as searched: a follow-up rewritten to stand on its own, or the question."""
    passages: list[DebugPassage]
    claims: list[DebugClaim]
    """Each sentence that cited a passage, with how its Citations were checked."""
    removed: int
    """Sentences removed because no Citation of theirs could be verified."""
    citations_attached: bool
    """The model wrote no Citation markers, so its quotes were tied to sentences (#58)."""
    outcome: str
    decline_reason: str | None
    prompt: str
    model: str | None
    fell_back_from: str | None
    latency_ms: int | None
    first_token_ms: int | None
    created_at: datetime


class DebugNotFound(Exception):
    """No such answer, it isn't saved yet, or its debug panel isn't for this reader."""


_COLUMNS = """
    l.id, l.question, l.rewritten_question, l.scope, l.retrieved, l.prompt, l.outcome,
    l.decline_reason, l.verification, l.model, l.fell_back_from, l.latency_ms,
    l.first_token_ms, l.created_at
"""


def answer_debug(conn: Connection[DictRow], user_id: UUID, message_id: UUID) -> AnswerDebug:
    """How one of the User's answers was grounded, if they may see it."""
    log = conn.execute(
        f"""
        select {_COLUMNS}
        from app.answer_logs l
        join app.messages m on m.id = l.message_id
        join app.conversations c on c.id = m.conversation_id
        where m.id = %s and m.role = 'assistant' and c.user_id = %s
        """,
        (message_id, user_id),
    ).fetchone()
    if log is None or not _may_see(conn, user_id, log):
        raise DebugNotFound(message_id)
    return _debug(conn, log)


def visitor_answer_debug(
    conn: Connection[DictRow], collection_id: UUID, answer_id: UUID
) -> AnswerDebug:
    """How a Visitor's answer from the Demo Collection was grounded, by the id its stream
    ended with, for a day. Other Public Collections don't show it: their owners chose to
    share answers, not prompts."""
    log = conn.execute(
        f"""
        select {_COLUMNS}
        from app.answer_logs l
        where l.id = %(answer)s and l.channel = 'public' and l.scope = array[%(collection)s]::uuid[]
          and l.created_at > now() - interval '1 day'
          and exists (select 1 from app.collections where id = %(collection)s and is_demo)
        """,
        {"answer": answer_id, "collection": collection_id},
    ).fetchone()
    if log is None or not _may_see(conn, None, log):
        raise DebugNotFound(answer_id)
    return _debug(conn, log)


def _may_see(conn: Connection[DictRow], user_id: UUID | None, log: DictRow) -> bool:
    """Whether the reader may still manage every Collection the answer searched and every
    Document it was given (one may have moved since), the Demo Collection counting for all."""
    documents = [UUID(p["document_id"]) for p in log["retrieved"]]
    row = conn.execute(
        """
        with drawn_on as (
            select unnest(%(scope)s::uuid[]) as collection_id
            union
            select d.collection_id from app.documents d where d.id = any(%(documents)s)
        )
        select count(*) filter (
            where not coalesce(c.is_demo, false)
              and not exists (
                  select 1 from app.memberships m
                  where m.collection_id = o.collection_id and m.user_id = %(user)s
                    and m.role = any(%(manages)s::app.member_role[])
              )
        ) as barred
        from drawn_on o
        left join app.collections c on c.id = o.collection_id
        """,
        {
            "scope": list(log["scope"]),
            "documents": documents,
            "user": user_id,
            "manages": list(_MANAGES),
        },
    ).fetchone()
    return row is not None and row["barred"] == 0


def _debug(conn: Connection[DictRow], log: DictRow) -> AnswerDebug:
    retrieved: list[dict[str, Any]] = log["retrieved"]
    chunks = {
        str(row["id"]): row
        for row in conn.execute(
            """
            select ch.id, d.name, ch.heading_path
            from app.chunks ch join app.documents d on d.id = ch.document_id
            where ch.id = any(%s)
            """,
            ([UUID(p["chunk_id"]) for p in retrieved],),
        ).fetchall()
    }
    verification: dict[str, Any] = log["verification"] or {}
    return AnswerDebug(
        question=log["question"],
        searched_question=log["rewritten_question"] or log["question"],
        passages=[
            DebugPassage(
                number=p["number"],
                document_name=chunks[p["chunk_id"]]["name"] if p["chunk_id"] in chunks else None,
                heading_path=list(chunks[p["chunk_id"]]["heading_path"] or [])
                if p["chunk_id"] in chunks
                else [],
                vector_rank=p.get("vector_rank"),
                similarity=p.get("similarity"),
                keyword_rank=p.get("keyword_rank"),
                score=p["score"],
                rerank_score=p.get("rerank_score"),
            )
            for p in retrieved
        ],
        claims=[DebugClaim.model_validate(claim) for claim in verification.get("claims", [])],
        removed=verification.get("removed", 0),
        citations_attached=verification.get("citations_attached", False),
        outcome=log["outcome"],
        decline_reason=log["decline_reason"],
        prompt=log["prompt"],
        model=log["model"],
        fell_back_from=log["fell_back_from"],
        latency_ms=log["latency_ms"],
        first_token_ms=log["first_token_ms"],
        created_at=log["created_at"],
    )
