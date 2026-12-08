"""Reranking the fused candidates (#113): the reranker's order when it answers, the fused order
when it doesn't."""

import asyncio
from collections.abc import Sequence
from uuid import uuid4

from docent_api.answers import _logged
from docent_api.providers.base import (
    ProviderUnavailable,
    RankedPassage,
    Ranking,
    RateLimited,
    Usage,
)
from docent_api.reranking import reordered, rerank
from docent_api.retrieval import Passage

USAGE = Usage(provider="fake", model="fake", model_version="fake", latency_ms=1.0)


def candidates(count: int) -> list[Passage]:
    # Each from its own Document, all equally close in meaning, so spreading changes nothing.
    return [
        Passage(
            chunk_id=uuid4(),
            document_id=uuid4(),
            document_name="doc.md",
            heading_path=(),
            page=None,
            content=f"p{n}",
            score=1.0 - n / 100,
            vector_rank=n + 1,
            keyword_rank=None,
            similarity=0.7,
        )
        for n in range(count)
    ]


class Reversing:
    """Ranks the passages in reverse, scoring the first-ranked highest."""

    async def rerank(
        self, query: str, passages: Sequence[str], top_k: int | None = None
    ) -> Ranking:
        n = len(passages)
        return Ranking(
            [RankedPassage(index=i, score=(i + 1) / n) for i in reversed(range(n))], USAGE
        )


class Failing:
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def rerank(
        self, query: str, passages: Sequence[str], top_k: int | None = None
    ) -> Ranking:
        raise self.error


class Slow:
    async def rerank(
        self, query: str, passages: Sequence[str], top_k: int | None = None
    ) -> Ranking:
        await asyncio.sleep(10)
        raise AssertionError("should have timed out")


def contents(passages: list[Passage]) -> list[str]:
    return [p.content for p in passages]


def test_the_answer_reads_the_rerankers_best_eight_with_their_scores() -> None:
    chosen = asyncio.run(rerank(Reversing(), "q", candidates(12)))

    assert contents(chosen) == [f"p{n}" for n in range(11, 3, -1)]
    assert chosen[0].rerank_score == 1.0
    assert all(p.rerank_score is not None for p in chosen)


def test_a_refused_or_failed_rerank_keeps_the_fused_order() -> None:
    for error in (RateLimited("voyage", "per-minute quota"), ProviderUnavailable("voyage", "down")):
        chosen = asyncio.run(rerank(Failing(error), "q", candidates(12)))

        assert contents(chosen) == [f"p{n}" for n in range(8)]
        assert all(p.rerank_score is None for p in chosen)


def test_a_slow_rerank_is_given_up_on(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("docent_api.reranking.SECONDS", 0.05)

    chosen = asyncio.run(rerank(Slow(), "q", candidates(12)))

    assert contents(chosen) == [f"p{n}" for n in range(8)]


def test_without_a_reranker_the_fused_order_stands() -> None:
    assert contents(asyncio.run(rerank(None, "q", candidates(12)))) == [f"p{n}" for n in range(8)]


def test_passages_the_reranker_left_out_or_made_up_keep_their_place() -> None:
    found = candidates(4)
    ranking = Ranking([RankedPassage(2, 0.9), RankedPassage(9, 0.8), RankedPassage(2, 0.7)], USAGE)

    assert contents(reordered(found, ranking)) == ["p2", "p0", "p1", "p3"]


def test_the_answer_log_records_each_passages_rerank_score() -> None:
    reranked, fused = asyncio.run(rerank(Reversing(), "q", candidates(2)))[0], candidates(1)[0]

    assert _logged(1, reranked)["rerank_score"] == 1.0
    assert _logged(1, fused)["rerank_score"] is None


def test_the_reranker_always_reads_the_passage_closest_in_meaning() -> None:
    from dataclasses import replace

    from docent_api.reranking import reranked_pool

    found = candidates(20)
    found[15] = replace(found[15], similarity=0.95)

    pool = reranked_pool(found)

    assert len(pool) == 12 and found[15] in pool


def test_the_reranker_reads_passages_from_more_than_one_document() -> None:
    from dataclasses import replace

    from docent_api.reranking import reranked_pool

    one, other = uuid4(), uuid4()
    found = [replace(p, document_id=one) for p in candidates(15)]
    found.append(replace(candidates(1)[0], document_id=other, content="newer version"))

    assert "newer version" in contents(reranked_pool(found))


def test_the_reranker_chooses_among_more_of_a_documents_passages_than_an_answer_takes() -> None:
    from dataclasses import replace

    from docent_api.reranking import reranked_pool

    # One Document's 4th passage was the current rates table, left out behind 3 older ones (#154).
    one, other = uuid4(), uuid4()
    found = [replace(p, document_id=one) for p in candidates(4)]
    found += [replace(p, document_id=other) for p in candidates(12)]
    found[3] = replace(found[3], content="current rates")

    pool = reranked_pool(found)

    assert "current rates" in contents(pool)
    assert sum(p.document_id == one for p in pool) == 4


def test_more_of_one_documents_passages_never_push_another_document_out() -> None:
    from dataclasses import replace

    from docent_api.reranking import reranked_pool

    a, c, b = uuid4(), uuid4(), uuid4()
    found = [replace(p, document_id=a) for p in candidates(6)]
    found += [replace(p, document_id=c) for p in candidates(6)]
    found.append(replace(candidates(1)[0], document_id=b, content="disagrees"))

    pool = reranked_pool(found)

    assert "disagrees" in contents(pool)
    assert len(pool) <= 16


def test_an_answer_still_takes_at_most_three_passages_from_one_document() -> None:
    from dataclasses import replace

    one, other = uuid4(), uuid4()
    found = [replace(p, document_id=one) for p in candidates(8)]
    found += [replace(p, document_id=other) for p in candidates(8)]

    passages = asyncio.run(rerank(Reversing(), "q", found))

    assert sum(p.document_id == one for p in passages) <= 3
