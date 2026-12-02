"""Reranking (#113): a reranker model reorders the fused candidates before the answer model
reads the best of them.

Fusion ranks passages by where two searches put them; a reranker reads each passage against
the question, which places the one that actually answers it nearer the top. It is an
improvement, never a dependency: when the reranker fails, is slow, or its free quota is spent,
the fused order stands and the answer goes on.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import replace

from docent_api.providers.base import ProviderError, Ranking, Reranker
from docent_api.retrieval import PASSAGES, Passage, _spread

logger = logging.getLogger(__name__)

# How many fused candidates the reranker reads. Voyage's free tier allows 10,000 tokens a
# minute; 12 passages of about 250 tokens take about 0.8 s, 20 took about 1.5 s (measured
# 2026-12-02), which would put the first word of an answer past its 1.5 s target.
CANDIDATES = 12
# Past this, the answer goes on in the fused order rather than wait.
SECONDS = 1.2


async def rerank(
    reranker: Reranker | None,
    question: str,
    candidates: Sequence[Passage],
    limit: int = PASSAGES,
) -> list[Passage]:
    """The `limit` passages the answer model reads, best first: reranked when the reranker
    answers in time, otherwise in the fused order. Either way, spread across Documents."""
    if reranker is None or len(candidates) < 2:
        return _spread(list(candidates), limit)
    try:
        ranking = await asyncio.wait_for(
            reranker.rerank(question, [p.content for p in candidates]), SECONDS
        )
    except (ProviderError, TimeoutError) as error:
        logger.warning("reranking unavailable, keeping the fused order: %s", error or "timed out")
        return _spread(list(candidates), limit)
    return _spread(reordered(candidates, ranking), limit)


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
