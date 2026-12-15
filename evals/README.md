# Evals

Answer quality for Docent is measured here, not judged by feel.

## The Eval Set

[`eval-set.jsonl`](eval-set.jsonl) holds 106 questions about the [Demo Collection](demo/), one per line:

- **75 answerable**, each with its expected passages: the Document, and words the passage contains. A question can have more than one correct passage.
- **5 conflict** questions, where the 2019 holiday calculation guidance and the January 2024 reforms disagree. Both versions are expected.
- **26 unanswerable** questions, hand-written. Most sit near the Documents' subjects (sick pay in Germany, a parking policy, statutory redundancy pay, GitLab RSU vesting), so declining them is a real test. Each was checked against the Documents' text, and questions the Documents turned out to answer (sales bonuses, dress code) were replaced.

The first 50 date from M2. The other 56 were added for v1 (#112) to meet the PRD's size (at least 100, at least 25 unanswerable), mostly from Documents the first 50 didn't touch: pensions, contracts, discipline, minimum wage, and GitLab's onboarding, expenses, compensation, offboarding and careers pages. Each expected phrase was checked to appear word for word in its Document.

Answerable questions were drafted from the Documents. Every item is reviewed by the maintainer (`"reviewed": true`).

### From readers' ratings

Readers can rate any answer thumbs up or down (#119). Thumbs-down answers on the Demo Collection are a source of new questions, but nothing is added automatically:

```bash
uv --directory apps/api run docent-ratings list      # thumbs-down Demo answers, with reasons and notes
uv --directory apps/api run docent-ratings promote ANSWER_ID --id ssp-agency \
    --document govuk-statutory-sick-pay.md --contains "exact words from the passage"
uv --directory apps/api run docent-ratings promote ANSWER_ID --id none-gym --unanswerable
```

`promote` checks that the expected words are in that Document. It then appends the question marked `"reviewed": false`, and the test suite fails until the maintainer has checked it and set `"reviewed": true`.

## The harness

`uv --directory apps/api run docent-eval` runs every question through Docent's own answer path, without saving anything:

1. retrieval;
2. the weak-retrieval decline;
3. the answer model;
4. quote verification;
5. the model's own decline.

It writes `evals/results/latest.json` and a Markdown summary, and reports these metrics:

| Metric | What it counts | Target (PRD) |
| --- | --- | --- |
| hit@5 | Answerable and conflict questions with an expected passage (any one) in the top 5 retrieved | ≥ 90% |
| Faithfulness | Sentences of the shown answer (after verification removed unsupported claims) that a judge model finds supported by the passages they cite; a sentence citing nothing counts as unsupported unless it only links others | ≥ 95% |
| Answers judged | Shown answers the judge returned a verdict for: a judge failure is counted here, never silently dropped | 100% |
| Unanswerable declined | Unanswerable questions declined | ≥ 90% |
| Answerable answered | Answerable questions answered, not declined or hidden | |
| Conflicts both retrieved | Conflict questions with both versions among the 8 passages | |

The judge is `gemini-3.5-flash-lite`, never the answer model (`gpt-oss-120b` on Groq). Answers use the answer model alone, at temperature 0, with no fallback, paced to Groq's free tier. `--answers N` answers only the first N answerable questions, and `--part K/N` answers only the K-th of N fixed parts of them (every N-th question, from the K-th). Either way, every question is still retrieved, and the unanswerable ones are always run.

Faithfulness is measured on what the reader sees, by sentence. The PRD's wording ("citations whose passage supports the claim") is close: verification has already removed every claim whose quote isn't in its passage, so the judge measures the gap quote matching leaves (ADR 0007).

The judge was spot-checked by hand on 10 items (20%): it agreed on 13 of 13 sentences ([judge-spot-check.md](judge-spot-check.md)).

## In CI

`.github/workflows/eval.yml` runs the harness against the Demo Collection, as a read-only database user (`docent_eval`).

- **On every pull request** the check runs.
  - If the change touches the answer path, every question is retrieved and the first 8 answerable ones are answered. The answer path is answers, retrieval, verification, rewriting, providers, settings, the harness, the set, the Demo Documents, or the dependencies. The result is compared with main's latest run.
  - Otherwise the check passes at once, so it can be a required check.
- **On main**, the same subset runs after such a change. It becomes the baseline that pull requests are compared with, and a run with failed questions fails, so it is never used as one.
- **Nightly** (03:17 UTC, or by hand), every question is retrieved, and a third of the answerable and conflict questions are answered: a different third each night, in turn (#130). The run is then combined, with `docent-eval-combine`, with the latest runs of the other two thirds into one report of the whole set: retrieval as the latest run measured it, and each answer from the run that answered it.

Answering all 80 answerable and conflict questions in one night would need more than the answer model's free daily allowance (about 200,000 tokens, at roughly 4,500 per answer): the first full run, on 2026-12-02, ran out after 58 questions. A night now makes about 32 answer-model calls: 27 answers, and the 5 or so unanswerable questions that get past the similarity threshold. That is roughly 145,000 tokens, which leaves room for about 12 live answers. The conflict check (#67) adds a smaller call, of two to four passages, to an answer that cites a dated Document with an older one near the top. How often it runs on the set will show in the next nightly runs, and each time it does, the room left for live answers gets a little smaller. #130 proposed halves, but half is about 45 calls, close to 200,000 tokens: the whole allowance. The parts are fixed while the set is unchanged, so the same third can be compared from one run to the next; inserting a question reassigns the ones after it, and the combined report then counts only the questions the latest run asked. Its answers usually come from the last three nights (each third's latest run that measured), and it lists the runs it comes from.

When a pull request changes the Eval Set itself, both runs are measured on the questions they share, and the new questions are listed but not compared: adding harder questions lowers the scores without anything having regressed. Main's next run measures the whole set and becomes the baseline.

A pull request is blocked when any of these happens:

- a metric is more than 2 points below main's;
- a metric that main meets falls below its PRD target;
- a metric main reports is missing from the run;
- a question fails to run.

The metrics that depend on what the models write (answerable answered, faithfulness, answers judged) get an allowance of one item: at temperature 0 they still vary a little, and one answer of 8 is 12.5 points. Retrieval metrics get no allowance, because they don't vary.

The issue (#46) asked for a 30-question subset on every pull request. Answers share Groq's free tier with production, about 200,000 tokens a day at roughly 4,500 tokens per answer. So pull requests answer 8 questions and retrieve every question, only when the answer path changed (PRD decision log, 2026-11-19). The nightly run answers the rest a third at a time (#130).

A pull request that brings a database migration can't be measured against the live database, which only migrates once the change is merged. Its check passes with a note, and main's run after the merge measures it.

The eval reads the Demo Collection as seeded. Changes to chunking or extraction are measured only after `docent-demo seed` has run with them.

The questions' vectors are kept between runs (`.cache/eval-embeddings.json`, an Actions cache), so a run embeds only questions it hasn't seen: embedding all 106 every run spent Gemini's free daily quota, which production shares. If a free tier's quota runs out anyway (embeddings, reranks, or answers), the run is reported as not measured rather than failed.

Secrets: `EVAL_DATABASE_URL` (the read-only user), `GEMINI_API_KEY`, `GROQ_API_KEY`.

## Results

### The whole set (2026-12-14)

The latest combined nightly report, of 2026-12-14, after #155 (more of a long document's passages for the reranker), #157 (table quotes) and #161 (#67, documents that disagree). It combines [part 1](https://github.com/babarshahzad2005/docent/actions/runs/49010279321) (2026-12-12), [part 2](https://github.com/babarshahzad2005/docent/actions/runs/49143751383) (2026-12-13) and [part 3](https://github.com/babarshahzad2005/docent/actions/runs/49374256148) (2026-12-14). Same answer and judge models as below.

| Metric | Result | Target |
| --- | --- | --- |
| hit@5 | 95.0% (76 of 80) | ≥ 90% |
| Faithfulness | 98.8% (80 of 81 sentences) | ≥ 95% |
| Unanswerable declined | 100% (26 of 26) | ≥ 90% |
| Answerable answered | 88.8% (71 of 80) | |
| Conflicts both retrieved | 100% (5 of 5) | |
| Conflicts noticed | 60% (3 of 5) | |
| Answers judged | 71 of 71 | |

Faithfulness is back above its target: 1 sentence of 81 unsupported, against 5 of 83 on 7 December (#154). hit@5 is one question lower than on 7 December, still above target. The disagreement check noticed 3 of the 5 conflicts, up from 1.

### The whole set (2026-12-07)

The first combined nightly report of all 106 questions, with the reranker (#113). It combines three runs, one per third: [part 3](https://github.com/babarshahzad2005/docent/actions/runs/47518391710) (2026-12-05), [part 1](https://github.com/babarshahzad2005/docent/actions/runs/47647694605) (2026-12-06) and [part 2](https://github.com/babarshahzad2005/docent/actions/runs/47834106930) (2026-12-07). Answer model `groq:openai/gpt-oss-120b`, judge `gemini:gemini-3.5-flash-lite`.

| Metric | Result | Target |
| --- | --- | --- |
| hit@5 | 96.2% (77 of 80) | ≥ 90% |
| Faithfulness | 94.0% (78 of 83 sentences) | ≥ 95% |
| Unanswerable declined | 100% (26 of 26) | ≥ 90% |
| Answerable answered | 88.8% (71 of 80) | |
| Conflicts both retrieved | 100% (5 of 5) | |
| Conflicts noticed | 20% (1 of 5) | |
| Answers judged | 70 of 71 | |

Faithfulness is just under its target. Five sentences of 83 weren't supported by the passages they cited, by the judge's reading: 3 of 23 in part 3, 2 of 33 in part 1, none of 27 in part 2. Only 2 of the 5 come from the last two nights, so it is close to the line rather than clearly below it, and the nightly runs will show which way it goes. A claim that fails the live quote check is still removed before readers see it (ADR 0007); the judge measures what passes that check. Conflicts noticed is what #67 works on.

**Speed**, from the live Answer Log (answered questions, 2026-11-17 to 2026-12-05), measured from the deployment in Singapore. First token is timed from the answer model's call; the whole answer is timed from the question, so it includes search and reranking:

| Answer model | Answers | First token p50 / p95 | Whole answer p50 / p95 |
| --- | --- | --- | --- |
| gpt-oss-120b (Groq) | 34 | 651 ms / 1,047 ms | 1.6 s / 3.2 s |
| Qwen 3.8 27B (Groq, first fallback) | 5 | 398 ms / 884 ms | 1.4 s / 1.8 s |
| Gemini Flash-Lite (last fallback) | 8 | 2.3 s / 6.3 s | 3.2 s / 7.1 s |

For gpt-oss-120b, split at the reranker's release (#131, 2026-12-02 15:31 UTC): before, 24 answers, first token 636 ms / 1,026 ms and whole answer 1.6 s / 2.9 s; after, 10 answers, 665 ms / 944 ms and 1.8 s / 3.3 s. Reranking adds about 0.25 s to a typical whole answer.

**Before and after reranking.** There is no answer run of the whole set from before reranking: the first full run, on 2026-12-02, ran out of the answer model's daily allowance (#130), and the reranker merged that day. So answer quality can be compared only with the older 36-question set (answered 88.9%, faithfulness 97.2%), which isn't like for like. Retrieval was compared on the same questions: hit@5 87.5% before, 96.2% after (#131). Whether faithfulness, now 94.0%, is lower because of reranking is part of #154.

**The 5 unsupported sentences (#154)** come from 3 answers:

- **living-wage** (1 sentence) is a real error, and retrieval caused it. Asked for the rate from April 2026, the answer gave £12.21, the rate for April 2025 to March 2026. The current rates table ranked 10th, but the reranker reads at most 3 passages of one Document, and 3 older rate tables of the same Document came first, so the current one never reached it. With reranking off, the answer was just as wrong. The fix adds up to 4 more passages to the reranker's 12, from Documents that reached their share of 3, without taking any other Document's place; an answer still takes at most 3 of a Document. The answer then gave £12.71, but twice of three it was hidden as unverified: its citation couldn't be checked against the table (#156). This question's hit@5 was also counted wrongly: "£12.71" appears in an apprentice example as well, so its expected passage is now the current rates table's row.
- **conflict-irregular-method** (2 sentences): the model ran the old and new methods together, and added that the holiday entitlement calculator checks the new 5.6-week limit. The document says the calculator is for leave years before 1 April 2024. The answer was wrong.
- **conflict-irregular-minimum** (2 sentences): the answer reads correctly against the documents ("up to a maximum amount of 5.6 weeks" against the 2019 "at least 5.6 weeks"). The report doesn't keep which passages each answer cited, so this can't be checked further. Asked again, the same answer was judged 2 of 2 supported.

So the reranker didn't cause the lower faithfulness, but how many candidates it reads did. The conflict questions are left to #67. Faithfulness is expected to stay near 95% rather than clearly above it until #67: the conflict answers made 4 of the 5 sentences. The next combined report will show it.

### Earlier runs

These results come from the first run on 2026-11-19 against the production Demo Collection, with 10 answerable questions answered. One answer of the 7 went unjudged (the judge's reply couldn't be read, since fixed), so faithfulness here is over 6 answers.

The nightly full run on 2026-11-20 (all 36 answerable and conflict questions, before the per-Document cap) gave:

- answerable answered: 88.9% (32 of 36);
- faithfulness: 97.2% (35 of 36 sentences);
- unanswerable declined: 100% (14 of 14);
- answers judged: 32 of 32.

The first run follows.

| Metric | Result |
| --- | --- |
| hit@5 | 86.1% (31 of 36) |
| Faithfulness | 100% (6 of 6 sentences) |
| Unanswerable declined | 100% (14 of 14) |
| Answerable answered | 70% (7 of 10) |
| Conflicts both retrieved | 0% (0 of 3) |

There are three known gaps:

- **Uncited answers are hidden.** Two correct answers were hidden because the model wrote them without citation markers, so nothing could be checked.
- **Some answers rank just below the top 5.** Two GitLab answers ranked 6th and 7th.
- **The older guidance isn't retrieved.** The 2019 guidance is never retrieved alongside the 2024 reforms, which matters for the conflict work in #48.

After #58, when an answer has no citation markers, its verified quotes are tied to the sentences they match. A run on 2026-11-19 over the same 10 answerable questions gave:

- answerable answered: 90% (9 of 10), up from 70%;
- faithfulness: 100% (10 of 10 sentences);
- answers judged: 9 of 9.

The one question not answered is a retrieval miss (holiday-part-time).

With at most 3 passages per Document (#48), retrieval brings both versions for 2 of the 3 conflict questions, up from 0. Other Documents' passages take a slot only if they rank near the top, and the closest passage always stays. With that, hit@5 rose to 91.7% (33 of 36), above the 90% target (CI run, 2026-11-20). An earlier, simpler cap of 2 gave hit@5 88.9% but both versions for only 1 of 3.

**Conflicts noticed** counts conflict questions answered with a "Your documents disagree" notice that names two or more Documents, at least one of them expected (#48). In a live run of the 3 conflict questions, all 3 answers followed the newest rules. One had a notice: the current guide against the 2019 guidance. For the other two, the model didn't flag a disagreement. That is defensible, since the 2024 reforms state that the old method still applies to earlier leave years, but it is the next thing to improve.

### The weak-retrieval threshold

The weak-retrieval threshold (`DECLINE_BELOW_SIMILARITY`) was chosen from each question's best passage similarity. These are the shares at each candidate threshold:

| Threshold | Unanswerable declined before the model | Answerable reaching the model |
| --- | --- | --- |
| 0.65 | 93% | 100% |
| 0.66 | 93% | 100% |
| 0.67 | 100% | 100% |
| **0.68** | **100%** | **100%** |
| 0.69 | 100% | 97% |

At 0.67 and 0.68, every unanswerable question is declined before the model, and every answerable one reaches it. The lowest answerable similarity is 0.686 (maternity-compulsory), so 0.68 is the setting. Questions naming an identifier that keyword search finds ("form HR-27") reach the model whatever their similarity, and the sweep counts them that way.

The set is small, so the threshold should be re-checked as the set grows (M5).
