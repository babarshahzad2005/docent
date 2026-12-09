# Load test

What the live deployment, on free tiers only, does when many people ask at once and when a batch of documents is uploaded ([#122](https://github.com/babarshahzad2005/docent/issues/122)). The PRD lists "50 simultaneous askers" and "1,000 pages in under 5 minutes" as things to measure and report, not promises.

Run on 2026-12-09 against production (`docent-api-five.vercel.app`), using a temporary test Collection holding 13 Demo Collection documents. The Collection and its API Key were deleted afterwards.

## Asking

[`scripts/loadtest/ask.py`](../scripts/loadtest/ask.py) sends reviewed Eval Set questions to `POST /ask` in waves of simultaneous askers, one minute apart, and reports full answer time, outcomes and errors for each wave.

| Askers at once | Answered | p50 | p95 | Slowest | Errors |
|---|---|---|---|---|---|
| 5 | 5 of 5 | 3.1 s | 4.6 s | 4.6 s | none |
| 10 | 7 of 10 | 2.8 s | 3.4 s | 3.4 s | 3 × 503 "the answer couldn't be finished; try again" |
| 20 | 20 of 20 | 2.6 s | 3.5 s | 4.2 s | none |

Times are whole answers: search, rerank, the answer, quote verification and the disagreement check. Answer times didn't grow with the number of askers: the serverless API scales out, and the database kept up. Of the 20-asker wave, 18 were answered and 2 declined.

The 503s are the free tiers showing. With 10 questions at once, the answer model's per-minute limit was most likely reached and its fallback couldn't finish either. The server logs weren't checked, so this is the likely cause, not a confirmed one. The 20-asker wave a minute later had no errors, which fits a per-minute limit that had reset in between.

**50 at once wasn't run.** It would use about three quarters of the answer model's free daily tokens, and the live site shares them with everyone using it. The limits that decide it:
- Each API Key may ask 60 questions an hour, and all keys together 200 a day.
- Anyone asking a public Collection may ask 20 an hour, and everyone together 200 a day.
- The answer model is limited per minute and per day ([ADR 0010](adr/0010-model-choice-by-measured-quota.md)). At 50 at once, some questions would wait for the per-minute window or fail with 503, as 3 did at 10.

`/ask` returns each answer whole, so this script can't see time to first token. The Answer Log records it for every answer. Over the 34 answers of the 3-night Eval Set report, p50 was 0.67 s ([README › Results](../README.md#results)).

## Uploading

The upload was timed in the app, from choosing the files to every document showing **Ready**. Uploads need a signed-in session, which an API Key doesn't give, so this half isn't scripted.

| Documents | Size | Pages (about 3,000 characters each) | Passages (about 1,000 characters each) | Time to all Ready |
|---|---|---|---|---|
| 13 Markdown files | 143 KB | about 50 | about 150 | 4 min 2 s |

That is about 37 passages a minute. Seven documents were Ready within 29 seconds. Then nothing changed for about 90 seconds while the embedding quota's minute ran out, and the rest followed.

**1,000 pages wasn't run.** At about 3,000 passages, it would take the free embedding tier (100 texts a minute, shared with every question asked) at least 30 minutes, and about 80 minutes at the rate measured here. It would also probably reach the tier's daily cap. Every question needs an embedding, so the live site couldn't answer anyone until the next day's reset. When the quota runs out, uploads show **Paused** with the time they resume ([#144](https://github.com/babarshahzad2005/docent/pull/144)), so nothing is lost.

## What a paid tier would change

- **Embeddings:** Gemini's paid tier lifts the per-minute limit from 100 texts to thousands, and drops the daily cap. 1,000 pages would then take minutes, bounded by Docent's batches rather than the quota. Indexing would also stop competing with questions.
- **Answers:** a paid answer model tier raises the per-minute and per-day token limits by an order of magnitude or more. That removes the 503s seen at 10 askers, and makes 50 at once a matter of server capacity. The model is a setting (`ANSWER_MODEL`), so no code changes.
- **Hosting:** Vercel's free plan already scaled out to 20 simultaneous askers without slowing down. The database's connection limit would be the next thing to watch.

## Running it again

1. Make a Collection, upload some Demo Collection documents to it, and create an API Key for it (Collection › API keys).
2. Put the key in `.env` as `LOADTEST_API_KEY=…`.
3. Run `python scripts/loadtest/ask.py --waves 5,10,20 --documents <file names, comma-separated>`. Keep the waves small: the free daily quota is shared with real users.
4. Delete the Collection. Its API Keys stop working with it.
