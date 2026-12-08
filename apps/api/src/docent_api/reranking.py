"""Reranking (#113): a reranker model reorders the fused candidates before the answer model
reads the best of them.

Fusion ranks passages by where two searches put them; a reranker reads each passage against
the question, which places the one that actually answers it nearer the top. It is an
improvement, never a dependency: when the reranker fails, is slow, or its free quota is spent,
the fused order stands, exactly as without a reranker, and the answer goes on.
"""

import asyncio
import logging
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from docent_api.providers.base import ProviderError, Ranking, Reranker
from docent_api.retrieval import PASSAGES, PER_DOCUMENT, Passage, spread

logger = logging.getLogger(__name__)

# How many fused candidates the reranker reads. Voyage's free tier allows 10,000 tokens a
# minute; 12 passages of about 250 tokens took about 0.8 s, 20 took about 1.5 s (measured
# 2026-12-02), which would put the first word of an answer past its 1.5 s target.
CANDIDATES = 12
EXTRA = 4  # more passages of Documents that reached their share (#154)
# Past this, the answer goes on in the fused order rather than wait.
SECONDS = 1.2


async def rerank(
    reranker: Reranker | None,
    question: str,
    found: Sequence[Passage],
    limit: int = PASSAGES,
) -> list[Passage]:
    """The `limit` passages the answer model reads, best first, from everything retrieval
    `found` (in fused order): reranked when the reranker answers in time, otherwise in the
    fused order. Either way, spread across Documents."""
    if reranker is None or len(found) < 2:
        return spread(list(found), limit)
    pool = reranked_pool(found)
    try:
        ranking = await asyncio.wait_for(
            reranker.rerank(question, [p.content for p in pool]), SECONDS
        )
    except (ProviderError, TimeoutError) as error:
        reason = str(error) or "timed out"
        logger.warning("reranking unavailable, keeping the fused order: %s", reason)
        return spread(list(found), limit)
    return spread(reordered(pool, ranking), limit)


def reranked_pool(found: Sequence[Passage]) -> list[Passage]:
    """The candidates the reranker reads, in fused order: the best fused ones, spread across
    Documents as the answer's passages are, so a Document that disagrees is among them (taking
    the top ones as they came lost a disagreeing version on the Eval Set); the passage closest
    in meaning is always one of them. Then up to EXTRA more near the top from Documents that
    reached their share, so the reranker can choose within a Document too: with only the
    share, the current rates table was left out behind three older ones of its Document
    (#154). The extras are added, never swapped in, so no Document loses its place."""
    pool = spread(list(found), CANDIDATES)
    chosen = {p.chunk_id for p in pool}
    per = Counter(p.document_id for p in pool)
    for passage in found[: 2 * CANDIDATES]:
        if len(chosen) == CANDIDATES + EXTRA:
            break
        if (
            passage.chunk_id not in chosen
            and PER_DOCUMENT <= per[passage.document_id] < 2 * PER_DOCUMENT
        ):
            chosen.add(passage.chunk_id)
            per[passage.document_id] += 1
    return [p for p in found if p.chunk_id in chosen]


def reordered(candidates: Sequence[Passage], ranking: Ranking) -> list[Passage]:
    """The candidates in the reranker's order, each with its score; any it left out (or an
    index it made up) keep their fused order after the rest."""
    ranked: list[Passage] = []
    seen: set[int] = set()
    for item in ranking.passages:
        if 0 <= item.index < len(candidates) and item.index not in seen:
            seen.add(item.index)
            ranked.append(replace(candidates[item.index], rerank_score=item.score))
    return ranked + [p for i, p in enumerate(candidates) if i not in seen]
