"""The Eval Set and its harness (#46): the set's shape, and how results are scored."""

from collections import Counter
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

import pytest

from docent_api.evaluation import (
    Result,
    combined,
    found,
    load,
    markdown,
    regressions,
    report,
    shared_questions,
    threshold_sweep,
    to_answer,
)
from docent_api.retrieval import Passage
from docent_api.settings import Settings


@pytest.fixture(autouse=True)
def _own_embedding_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Each test starts with no cached question vectors, and leaves none behind."""
    import docent_api.evaluation as evaluation

    monkeypatch.setattr(evaluation, "EMBEDDING_CACHE", tmp_path / "eval-embeddings.json")


def test_the_eval_set_meets_the_prd_size() -> None:
    items = load()
    kinds = Counter(item.kind for item in items)

    # PRD §4: at least 100 questions, at least 25 unanswerable; #67: at least 5 conflicts.
    assert len(items) >= 100
    assert kinds["unanswerable"] >= 25 and kinds["conflict"] >= 5
    assert len({item.id for item in items}) == len(items)
    assert all(item.reviewed for item in items)  # every item checked by the maintainer
    for item in items:
        assert item.question.strip()
        if item.kind == "unanswerable":
            assert item.expected == []
        else:
            assert item.expected and all(e["document"] and e["contains"] for e in item.expected)
        if item.kind == "conflict":
            assert len({e["document"] for e in item.expected}) >= 2  # both versions


def passage(document: str, content: str) -> Passage:
    return Passage(uuid4(), uuid4(), document, (), None, content, 0.0, 1, None, 0.7)


def test_an_expected_passage_is_found_by_document_and_words_ignoring_spacing() -> None:
    expected = {"document": "ssp.md", "contains": "for up to 28 weeks"}

    assert found(expected, [passage("ssp.md", "It’s paid for up\nto 28 weeks.")])
    assert not found(expected, [passage("other.md", "It’s paid for up to 28 weeks.")])
    assert not found(expected, [passage("ssp.md", "It’s paid for 28 weeks.")])


def results() -> list[Result]:
    return [
        Result("a", "answerable", 0.75, hit_at_5=True, answered=True, claims=4, supported=3),
        Result("b", "answerable", 0.70, hit_at_5=False, answered=False, outcome="declined"),
        Result("c", "conflict", 0.72, hit_at_5=True, both_versions=False),
        Result("d", "unanswerable", 0.60, answered=False, outcome="declined"),
        Result("e", "unanswerable", 0.68, answered=True, outcome="answered", claims=1, supported=0),
    ]


def test_the_report_scores_each_metric_over_the_right_questions() -> None:
    metrics = report(results(), Settings())["metrics"]

    assert metrics["hit_at_5"] == {"rate": 0.6667, "of": 3, "count": 2}
    assert metrics["conflicts_both_retrieved"] == {"rate": 0.0, "of": 1, "count": 0}
    assert metrics["unanswerable_declined"] == {"rate": 0.5, "of": 2, "count": 1}
    assert metrics["answerable_answered"] == {"rate": 0.5, "of": 2, "count": 1}
    assert metrics["faithfulness"] == {"rate": 0.6, "of": 5, "count": 3}  # by sentence


def test_the_threshold_sweep_shows_what_each_threshold_would_decline() -> None:
    rows = {row["threshold"]: row for row in threshold_sweep(results())}

    assert rows[0.65]["unanswerable_declined"]["count"] == 1  # 0.60 only
    assert rows[0.69]["unanswerable_declined"]["count"] == 2
    assert rows[0.69]["answerable_let_through"]["count"] == 3  # 0.70, 0.72, 0.75
    assert rows[0.71]["answerable_let_through"]["count"] == 2


def test_judge_failures_are_counted_not_left_out() -> None:
    rows = [
        *results(),
        Result("f", "answerable", 0.74, hit_at_5=True, answered=True, judge_failed=True),
    ]

    metrics = report(rows, Settings())["metrics"]

    assert metrics["answers_judged"] == {"rate": 0.6667, "of": 3, "count": 2}  # "f" unjudged


def test_questions_naming_an_identifier_reach_the_model_at_any_threshold() -> None:
    rows = [Result("form", "answerable", 0.55, bypasses_threshold=True)]

    sweep = threshold_sweep(rows)

    assert all(row["answerable_let_through"]["count"] == 1 for row in sweep)


def test_the_judges_verdicts_are_read_from_prose_and_strings() -> None:
    from docent_api.evaluation import _verdicts

    assert _verdicts('Here you go {"supported": [true, "false", "True"]} (done {ok})') == [
        True,
        False,
        True,
    ]


def test_a_bare_verdict_for_a_one_sentence_answer_is_read() -> None:
    from docent_api.evaluation import _verdicts

    assert _verdicts('{"supported": true}') == [True]


def test_conflict_questions_count_as_noticed_only_with_a_notice() -> None:
    rows = [
        Result("c1", "conflict", 0.7, hit_at_5=True, answered=True, notice_complete=True),
        Result("c2", "conflict", 0.7, hit_at_5=True, answered=True, notice_complete=False),
    ]

    assert report(rows, Settings())["metrics"]["conflicts_noticed"] == {
        "rate": 0.5,
        "of": 2,
        "count": 1,
    }


def test_the_markdown_summary_is_a_table_of_rates() -> None:
    text = markdown(report(results(), Settings()))

    assert "| hit at 5 | 66.7% | 2 of 3 |" in text
    assert "judge `gemini:" in text


def metrics(of: int = 100, **rates: float) -> dict[str, object]:
    return {"metrics": {k: {"rate": v, "of": of, "count": 0} for k, v in rates.items()}}


def test_a_drop_of_more_than_two_points_against_main_blocks() -> None:
    main = metrics(hit_at_5=0.86, faithfulness=1.0)

    assert regressions(main, metrics(hit_at_5=0.85, faithfulness=0.98)) == []
    assert regressions(main, metrics(hit_at_5=0.83, faithfulness=1.0)) == [
        "hit_at_5 fell from 86.0% to 83.0%"
    ]


def test_one_lost_retrieval_question_blocks_since_retrieval_doesnt_vary() -> None:
    # One question of 36 is 2.8 points: retrieval is deterministic, so no allowance.
    assert regressions(metrics(36, hit_at_5=31 / 36), metrics(36, hit_at_5=30 / 36))


def test_a_metric_main_has_but_this_run_lacks_blocks() -> None:
    current = {"metrics": {"hit_at_5": {"rate": 0.86, "of": 36, "count": 31}, "faithfulness": None}}

    assert regressions(metrics(faithfulness=1.0, hit_at_5=0.86), current) == [
        "faithfulness is missing from this run (main has 100.0%)"
    ]


def test_one_unsupported_sentence_below_target_is_tolerated_two_are_not() -> None:
    main = metrics(15, faithfulness=1.0)

    assert regressions(main, metrics(15, faithfulness=14 / 15)) == []
    assert regressions(main, metrics(15, faithfulness=13 / 15))


def test_falling_below_a_target_blocks_only_once_main_meets_it() -> None:
    assert regressions(metrics(hit_at_5=0.86), metrics(hit_at_5=0.85)) == []  # not yet met
    problems = regressions(metrics(faithfulness=0.96), metrics(faithfulness=0.935))
    assert "faithfulness is 93.5%, below its 95% target, which main meets" in problems


def test_without_a_baseline_nothing_blocks_but_failed_questions() -> None:
    assert regressions(None, metrics(hit_at_5=0.5)) == []
    assert regressions(None, {**metrics(), "errors": ["ssp-amount"]}) == [
        "questions that failed to run: ssp-amount"
    ]


def test_one_item_changing_in_a_small_subset_does_not_block() -> None:
    # One answer of eight is 12.5 points: the model's own variation, not a regression.
    assert (
        regressions(metrics(8, answerable_answered=0.75), metrics(8, answerable_answered=0.625))
        == []
    )
    assert regressions(metrics(8, answerable_answered=0.75), metrics(8, answerable_answered=0.5))


def test_a_daily_quota_wait_gives_up_at_once_instead_of_hanging() -> None:
    import asyncio
    import time

    import pytest

    from docent_api.evaluation import _generate
    from docent_api.providers.base import RateLimited

    class Spent:
        name = "fake:spent"
        calls = 0

        async def generate(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            Spent.calls += 1
            raise RateLimited("fake", "daily quota", retry_after=3600)
            yield  # pragma: no cover

    started = time.monotonic()
    with pytest.raises(RateLimited):
        asyncio.run(_generate(Spent(), "prompt"))  # type: ignore[arg-type]

    assert Spent.calls == 1 and time.monotonic() - started < 5


def run_of(*results: Result) -> dict[str, object]:
    summary = report(list(results), Settings())
    return {**summary, "results": [asdict(r) for r in results]}


def test_new_questions_are_measured_but_not_compared() -> None:
    old = [Result(f"q{i}", "answerable", 0.8, hit_at_5=True) for i in range(9)]
    main = run_of(*old, Result("q9", "answerable", 0.8, hit_at_5=True))
    # The set grows by ten harder questions, all missed: hit@5 halves, nothing regressed.
    harder = [Result(f"new{i}", "answerable", 0.7, hit_at_5=False) for i in range(10)]
    grown = run_of(*old, Result("q9", "answerable", 0.8, hit_at_5=True), *harder)
    assert regressions(main, grown)  # compared as they are, it would block

    before, after, new = shared_questions(main, grown)

    assert new == sorted(f"new{i}" for i in range(10))
    assert after["metrics"]["hit_at_5"]["of"] == 10
    assert regressions(before, after) == []
    # A question main also asked that is now missed still blocks.
    worse = run_of(*old, Result("q9", "answerable", 0.8, hit_at_5=False), *harder)
    assert regressions(*shared_questions(main, worse)[:2]) == ["hit_at_5 fell from 100.0% to 90.0%"]


def test_the_same_questions_are_compared_as_they_are() -> None:
    main = run_of(Result("q1", "answerable", 0.8, hit_at_5=True))
    current = run_of(Result("q1", "answerable", 0.8, hit_at_5=False))

    assert shared_questions(main, current) == (main, current, [])
    assert shared_questions(None, current) == (None, current, [])


def test_a_large_set_is_embedded_in_batches_and_waits_out_the_minute(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import asyncio

    import docent_api.evaluation as evaluation
    from docent_api.providers.base import Embeddings, RateLimited

    calls: list[int] = []
    slept: list[float] = []

    class Busy:
        async def embed(self, texts, purpose):  # type: ignore[no-untyped-def]
            calls.append(len(texts))
            if len(calls) == 2:
                raise RateLimited("fake", "per-minute quota", retry_after=20)
            return Embeddings([[float(len(calls))] for _ in texts], None)  # type: ignore[arg-type]

    async def no_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(evaluation, "embedder", Busy)
    monkeypatch.setattr("asyncio.sleep", no_sleep)
    vectors = asyncio.run(evaluation._embed_questions([f"q{i}" for i in range(106)]))

    assert len(vectors) == 106
    assert calls == [50, 50, 50, 6]  # the refused batch is sent again
    assert slept == [21]


def test_embedding_gives_up_when_the_daily_quota_is_gone(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import asyncio

    import pytest

    import docent_api.evaluation as evaluation
    from docent_api.providers.base import RateLimited

    class Spent:
        async def embed(self, texts, purpose):  # type: ignore[no-untyped-def]
            raise RateLimited("fake", "daily quota", retry_after=3600)

    monkeypatch.setattr(evaluation, "embedder", Spent)
    with pytest.raises(RateLimited):
        asyncio.run(evaluation._embed_questions(["q"]))


def test_embedding_without_a_wait_given_waits_a_minute_then_gives_up(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import asyncio

    import pytest

    import docent_api.evaluation as evaluation
    from docent_api.providers.base import RateLimited

    slept: list[float] = []

    class Refusing:
        async def embed(self, texts, purpose):  # type: ignore[no-untyped-def]
            raise RateLimited("fake", "busy")

    async def no_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(evaluation, "embedder", Refusing)
    monkeypatch.setattr("asyncio.sleep", no_sleep)
    with pytest.raises(RateLimited):
        asyncio.run(evaluation._embed_questions(["q"]))

    assert slept == [61, 61]


def test_the_parts_are_fixed_disjoint_and_together_answer_every_question() -> None:
    items = load()
    unanswerable = {item.id for item in items if item.kind == "unanswerable"}
    parts = [to_answer(items, part=(k, 3)) for k in (1, 2, 3)]

    assert parts == [to_answer(load(), part=(k, 3)) for k in (1, 2, 3)]  # the same every run
    answered = [part - unanswerable for part in parts]
    assert not (answered[0] & answered[1] or answered[0] & answered[2] or answered[1] & answered[2])
    assert set().union(*parts) == to_answer(items)
    assert all(unanswerable <= part for part in parts)  # declines measured in every run
    assert max(map(len, answered)) - min(map(len, answered)) <= 1


def test_combined_runs_keep_each_answer_from_the_run_that_answered_it() -> None:
    # Two runs that each answered one question: retrieval comes from the latest run.
    older = [
        Result("a", "answerable", 0.8, hit_at_5=False, answered=True, claims=2, supported=2),
        Result("b", "answerable", 0.7, hit_at_5=True),
    ]
    newer = [
        Result("a", "answerable", 0.8, hit_at_5=True),
        Result("b", "answerable", 0.7, hit_at_5=True, answered=False, outcome="declined"),
    ]
    reports = []
    for part, rows in (("1/2", older), ("2/2", newer)):
        reports.append({**report(rows, Settings()), "part": part, "run": f"run-{part}"})

    summary = combined(reports, Settings())

    assert summary["metrics"]["hit_at_5"]["count"] == 2  # the newer run's retrieval
    assert summary["metrics"]["answerable_answered"] == {"rate": 0.5, "of": 2, "count": 1}
    assert summary["metrics"]["faithfulness"] == {"rate": 1.0, "of": 2, "count": 2}
    assert [source["run"] for source in summary["combined_from"]] == ["run-1/2", "run-2/2"]


def test_combined_runs_keep_the_latest_runs_errors_and_only_its_questions() -> None:
    older = [
        Result("a", "answerable", 0.8, hit_at_5=True, answered=True, claims=1, supported=1),
        Result("gone", "answerable", 0.8, hit_at_5=True),
    ]
    newer = [Result("a", "answerable", 0.8, hit_at_5=True, outcome="error")]
    reports = [{**report(rows, Settings()), "old_field": 1} for rows in (older, newer)]
    reports[0]["results"][0]["old_field"] = 1  # a field this harness no longer has

    summary = combined(reports, Settings())

    assert summary["errors"] == ["a"]
    assert summary["questions"] == 1


def test_question_vectors_are_cached_so_a_second_run_embeds_nothing(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import asyncio

    import docent_api.evaluation as evaluation
    from docent_api.providers.base import Embeddings

    sent: list[list[str]] = []

    class Counting:
        model = "embedder-1"

        async def embed(self, texts, purpose):  # type: ignore[no-untyped-def]
            sent.append(list(texts))
            return Embeddings([[float(len(t))] for t in texts], None)  # type: ignore[arg-type]

    monkeypatch.setattr(evaluation, "embedder", Counting)
    first = asyncio.run(evaluation._embed_questions(["a", "bb"]))
    again = asyncio.run(evaluation._embed_questions(["bb", "a", "ccc"]))

    assert first == [[1.0], [2.0]]
    assert again == [[2.0], [1.0], [3.0]]
    assert sent == [["a", "bb"], ["ccc"]]  # only the new question is embedded

    Counting.model = "embedder-2"  # another model's vectors are never reused
    asyncio.run(evaluation._embed_questions(["a"]))
    assert sent[-1] == ["a"]


def test_vectors_embedded_before_the_quota_runs_out_are_kept(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import asyncio

    import docent_api.evaluation as evaluation
    from docent_api.providers.base import Embeddings, RateLimited

    calls: list[int] = []

    class SpentAfterOne:
        async def embed(self, texts, purpose):  # type: ignore[no-untyped-def]
            calls.append(len(texts))
            if len(calls) > 1:
                raise RateLimited("fake", "daily quota", retry_after=3600)
            return Embeddings([[1.0] for _ in texts], None)  # type: ignore[arg-type]

    monkeypatch.setattr(evaluation, "embedder", SpentAfterOne)
    questions = [f"q{i}" for i in range(60)]
    with pytest.raises(RateLimited):
        asyncio.run(evaluation._embed_questions(questions))

    calls.clear()  # the quota is back
    vectors = asyncio.run(evaluation._embed_questions(questions))
    assert calls == [10]  # the first 50 were kept: only the rest is asked for
    assert len(vectors) == 60
