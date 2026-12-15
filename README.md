# Docent

**Ask questions of your own documents. Get answers that cite the exact passage they came from, or a clear "I couldn't find that" instead of a guess.**

[![CI](https://github.com/babarshahzad2005/docent/actions/workflows/ci.yml/badge.svg)](https://github.com/babarshahzad2005/docent/actions/workflows/ci.yml)
[![Eval](https://github.com/babarshahzad2005/docent/actions/workflows/eval.yml/badge.svg)](https://github.com/babarshahzad2005/docent/actions/workflows/eval.yml)
[![Retrieval hit@5](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fbabarshahzad2005%2Fdocent%2Fbadges%2Fretrieval.json)](#results)
[![Faithfulness](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fbabarshahzad2005%2Fdocent%2Fbadges%2Ffaithfulness.json)](#results)
[![Unanswerable declined](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fbabarshahzad2005%2Fdocent%2Fbadges%2Fdeclines.json)](#results)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[**Live app**](https://docent-tan.vercel.app) · [**Try the demo**](https://docent-tan.vercel.app/demo) (no sign-in) · [**Widget on a website**](https://babarshahzad2005.github.io/docent/) · [**API docs**](https://docent-api-five.vercel.app/docs)

<table>
<tr>
<td align="center"><h3>95%</h3>right passage in the top 5</td>
<td align="center"><h3>100%</h3>of unanswerable questions declined</td>
<td align="center"><h3>1.8 s</h3>median answer, start to finish</td>
<td align="center"><h3>$0</h3>a month to run, all of it</td>
</tr>
</table>

<sub>Measured on 106 reviewed questions, nightly in CI; the badges above update after each night's run. <a href="#results">How</a>.</sub>

<p align="center">
  <img src="docs/images/demo.gif" width="860" alt="Asking the Demo Collection how much holiday someone gets for working 4 days a week: the answer streams in with a citation, and clicking the citation opens the source with the passage highlighted.">
</p>

> **Status:** v1.0 is released: answers that show how they were found, notices when documents disagree, and published results from a 106-question test set run every night. See the [roadmap](#roadmap).

---

## Why Docent

Keyword search misses anything not phrased exactly right. General-purpose chatbots answer confidently without showing their sources. Docent sits between the two:

- **It only answers from your documents.** Every sentence carries a numbered citation that opens the passage it came from.
- **Every citation is checked.** The model must quote the passage it cites, and Docent matches the quote against the stored text. A claim that can't be tied to its source is removed before the answer is final.
- **It says when it doesn't know.** Questions your documents don't cover are declined, with the closest passages shown instead.
- **It notices when documents disagree.** When an older and a newer document give different answers, both versions are shown, newest first.
- **Its quality is measured, not claimed.** A reviewed set of 106 questions runs on every change to the answer path and every night, and the results below come from it.

## See it

<table>
<tr>
<td width="50%"><img src="docs/images/source-pane.png" alt="An answer with a citation, and the source pane open beside it with the cited passage highlighted."><br><sub><b>Every claim, cited.</b> A citation opens the source with the exact passage highlighted.</sub></td>
<td width="50%"><img src="docs/images/documents-disagree.png" alt="A notice titled The documents disagree, listing each version newest first with its quote, document and effective date."><br><sub><b>Disagreements, shown.</b> When documents differ, each version is listed, newest first.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/how-it-was-answered.png" alt="The How this was answered panel: what was searched for, the model, the timing, and the passages the model was given with their ranks and scores."><br><sub><b>Nothing hidden.</b> "How this was answered" shows the search, the model, the timing and every passage's ranks.</sub></td>
<td width="50%" align="center"><img src="docs/images/phone.png" width="260" alt="The Demo Collection on a phone: an answer with six citations, all checked against their source."><br><sub><b>Made for phones too.</b></sub></td>
</tr>
</table>

## How an answer is made

```mermaid
flowchart LR
    Q[Question] --> S[Hybrid search]
    S --> K[Rerank]
    K --> D{Relevant?}
    D -- no --> X[Decline]
    D -- yes --> M[Cited answer]
    M --> V[Verify quotes]
    V --> C[Disagreement check]
    C --> A[Answer]
```

1. **Search.** A follow-up is first rewritten into a standalone question. It is then matched against every passage by meaning (pgvector) and by keyword (Postgres full-text search), and the two rankings are fused. Access rules are part of the query itself, so a passage you may not read is never even retrieved.
2. **Rerank.** A reranker reorders the best candidates. A similarity threshold, chosen on the Eval Set, declines questions nothing relevant matches before any model is called.
3. **Answer.** The model sees numbered passages, each with its document's effective date, and must cite every claim and quote the words it relied on.
4. **Verify.** Each quote is matched against the stored passage text ([ADR 0007](docs/adr/0007-citations-verified-by-quote-matching.md)). Claims that fail are removed and the reader is told why.
5. **Disagreements.** If the answer draws on one document while an older one near the top says something different, a small second check lists each version. Its values must also be quoted from their passages.

Under every answer, **"How this was answered"** shows the search question, each passage's ranks and scores, every citation check, and the full prompt.

## Results

Measured on the **Eval Set**: 106 reviewed questions about the [Demo Collection](#demo-collection). 75 are answerable, 5 test documents that disagree, and 26 are unanswerable. The harness runs each question through Docent's own answer path, against the live Demo Collection. Method and history are in [`evals/README.md`](evals/README.md).

| Metric | Result | Target | How it's measured |
| --- | --- | --- | --- |
| Retrieval hit@5 | **95.0%** (76 of 80) | ≥ 90% | An expected passage among the top 5, after reranking |
| Faithfulness | **98.8%** (80 of 81 sentences) | ≥ 95% | Answer sentences a judge model (Gemini, never the answer model) finds supported by the passages they cite. Spot-checked by hand: 13 of 13 agreed ([judge-spot-check.md](evals/judge-spot-check.md)) |
| Unanswerable questions declined | **100%** (26 of 26) | ≥ 90% | Declined by the similarity threshold or by the model |
| Answerable questions answered | **88.8%** (71 of 80) | | Not declined, and not hidden for failing citation checks |
| Documents that disagree: both retrieved | **100%** (5 of 5) | | Both versions among the passages the model is given |
| Documents that disagree: noticed | **60%** (3 of 5) | | A notice naming both versions, from the dedicated check ([#67](https://github.com/babarshahzad2005/docent/issues/67)); up from 1 of 5 |

All figures come from the nightly report of 2026-12-14, which combines the runs of 12, 13 and 14 December. Faithfulness rose from 94.0% on 7 December to 98.8%, after fixes to which passages the reranker reads ([#155](https://github.com/babarshahzad2005/docent/pull/155)), table quotes ([#157](https://github.com/babarshahzad2005/docent/pull/157)) and documents that disagree ([#67](https://github.com/babarshahzad2005/docent/issues/67)) ([#154](https://github.com/babarshahzad2005/docent/issues/154)). Regardless of the score, every citation is checked live, and an unsupported claim never reaches the reader as a cited one.

**Speed**, from the deployment in Singapore, over live answers since reranking went live:

| | p50 | p95 | Target |
| --- | --- | --- | --- |
| First token from the answer model | 665 ms | 944 ms | < 1.5 s |
| Whole answer, question to last word | 1.8 s | 3.3 s | p95 < 8 s |

**First run: 46 seconds** from signing up to the first cited answer, without instructions (target: under 3 minutes). A new account was made, a document uploaded and a question asked about it, timed with a stopwatch.

**Cost per answer: $0.** Every model runs on a free tier and the whole stack is on free hosting. An answer with its verification quotes is about 4,500 tokens. Groq's free allowance of about 200,000 tokens a day for the answer model is the real limit, on both traffic and the nightly eval.

**Under load**, on the live free tiers ([method and full results](docs/load-test.md)):

| Askers at once | Answered | p50 | p95 |
|---|---|---|---|
| 5 | 5 of 5 | 3.1 s | 4.6 s |
| 10 | 7 of 10 (3 hit the answer model's per-minute limit) | 2.8 s | 3.4 s |
| 20 | 20 of 20 | 2.6 s | 3.5 s |

About 50 pages (13 documents) went from upload to fully indexed in 4 minutes, held back by the free embedding tier's 100 texts a minute. 50 askers and 1,000 pages weren't run, because either would use up the free daily quota the live site shares with everyone. [What a paid tier would change](docs/load-test.md#what-a-paid-tier-would-change).

## Hard problems, solved

Each of these started as a wrong or missing answer, was traced to its cause, and was fixed with a test that would catch it again.

<details open>
<summary><strong>A correct answer, hidden as "unverified"</strong></summary>

Asked for the minimum wage from April 2026, Docent answered correctly (£12.71) but hid the answer. The model had quoted a table row and then its column heading, `"April 2026 | £12.71 … 21 and over"`. In the document the heading comes first, and quote parts must appear in the passage's order, so the quote failed and the answer was thrown away.

**Fix:** a quote is still checked in order first. Only when every part lies within a table's lines may the parts appear in any order, so prose keeps the strict rule. Markdown tables and the `a | b` rows extracted from Word and web pages are both covered. ([#157](https://github.com/babarshahzad2005/docent/pull/157))
</details>

<details>
<summary><strong>The right passage never reached the reranker</strong></summary>

The same question once got last year's rate, £12.21. The current rates table ranked 10th in search, but to keep answers varied, only 3 passages per document went on to the reranker, and three older tables from the same page came first. The reranker never saw the right one, so reranking couldn't fix it.

**Fix:** the reranker still gets the varied pool, plus up to 4 more near-top passages from documents that hit their limit. Nothing is swapped out, so a document that disagrees can't be pushed aside. ([#155](https://github.com/babarshahzad2005/docent/pull/155))
</details>

<details>
<summary><strong>Noticing when documents disagree</strong></summary>

Asked to list disagreements itself, the answer model noticed only 1 of 5, even though both versions were retrieved every time. A dedicated second check now compares the answer's sources with any older document near the top. Its first version found nothing at all: the reasoning model spent its 200-token budget thinking, and every reply was cut off mid-quote.

**Fix:** a proper budget, and a check that is safe by construction:
- every value it reports must be quoted from its passage, or the notice is dropped
- the notice's newest version must be one the answer actually cites
- a failure or timeout never costs the reader the answer

On the nightly Eval Set it flags 3 of the 5 test questions, up from 0. The misses are the model judging that nothing disagrees; a notice is only shown when every value in it is quoted from its source. ([#67](https://github.com/babarshahzad2005/docent/issues/67))
</details>

<details>
<summary><strong>Proving that nothing leaks between users</strong></summary>

Access rules live inside the retrieval query, so a passage you may not read is never retrieved in the first place. [`test_leaks.py`](apps/api/tests/test_leaks.py) calls every API endpoint as an Owner, Editor, Viewer, removed member and stranger across two Collections. It fails the build if anyone sees what they shouldn't, or if a new endpoint isn't covered at all.
</details>

<details>
<summary><strong>A real product on a $0 budget</strong></summary>

Free tiers have hard limits, and the design works within them instead of pretending they aren't there:
- **No always-on server:** the API runs as serverless functions, and a `pg_cron` job in the database starts each ingestion batch ([ADR 0008](docs/adr/0008-api-on-vercel-functions.md)).
- **The nightly eval:** it answers a different third of the set each night, so it fits the answer model's daily allowance. The thirds are then combined into one whole-set report ([#130](https://github.com/babarshahzad2005/docent/issues/130)).
- **Running out of quota:** when the embedding quota runs out, uploads say **Paused, resumes at 1:00 PM** in your own time zone, instead of looking stuck ([#144](https://github.com/babarshahzad2005/docent/pull/144)).
- **Choosing the models:** they were picked by measuring each provider's real limits and speed ([ADR 0010](docs/adr/0010-model-choice-by-measured-quota.md)).
</details>

<details>
<summary><strong>Documents that try to give orders</strong></summary>

Uploaded text goes into a prompt, so a document could try to instruct the model. Every passage is fenced. A document can't close its own fence or fake a source line, so it can't pose as another passage or as the question. The prompt treats passages as quoted material, and every claim must still be quoted from a real passage to survive verification.
</details>

## By the numbers

| | |
| --- | --- |
| **92** | pull requests merged, each one through CI and review |
| **106** | eval questions, every one reviewed by hand |
| **560+** | API tests, including the cross-role leak tests, run against a real Postgres in CI |
| **200** | web tests, with automated WCAG 2.2 AA accessibility checks |
| **11** | architecture decision records |
| **8** | checks on every pull request, from type checking to answer quality |

## Features

**Documents**
- Upload PDF, Word, Markdown, text and HTML files, or add a web page by its address
- Indexing runs in the background with live status, and continues with the browser closed
- Each document has an effective date, used to tell older versions from newer ones

**Answers**
- Streaming answers with inline citations that open the exact passage, highlighted in context
- Follow-up questions in a conversation, with history you can rename, pin, export and delete
- Citation verification and "How this was answered" for every answer

**Sharing**
- Collections with Owner, Editor and Viewer roles, enforced inside retrieval ([test_leaks.py](apps/api/tests/test_leaks.py) calls every endpoint as every role and fails if a new one isn't covered)
- Invite links: Docent sends no email; signing in with the invited address grants access
- Public collections, for good or for 1, 7 or 30 days, with visitor rate limits and hashed network addresses

**Integrations**
- An embeddable chat widget: one script tag ([example](https://babarshahzad2005.github.io/docent/))
- A REST API with per-Collection keys ([below](#rest-api))

## Architecture

```mermaid
flowchart LR
    B[Browser] --> W[Web app<br/>Next.js on Vercel]
    W --> API[API<br/>FastAPI on Vercel Functions]
    WG[Widget and REST clients] --> API
    API --> DB[(Postgres + pgvector<br/>Supabase)]
    API --> ST[(File storage<br/>Supabase)]
    API --> LLM[Groq: answers<br/>Gemini: embeddings, fallback<br/>Voyage: reranking]
    CRON[pg_cron, every minute] --> API
```

| Layer | Choice |
| --- | --- |
| Web | Next.js 16, React 19, TypeScript, Tailwind CSS, shadcn/ui |
| API | Python 3.13, FastAPI, psycopg 3 |
| Data | Postgres with pgvector and full-text search, auth and storage, on Supabase |
| Models | Groq `gpt-oss-120b` for answers, Gemini for embeddings and fallback, Voyage for reranking |
| Hosting | Vercel (web and API, Singapore), Supabase, GitHub Pages for the widget example |
| Quality | pytest, mypy (strict), ruff, Vitest, axe accessibility checks, and the eval harness in CI |

Background work has no separate worker: ingestion runs in short batches that `pg_cron` starts every minute while documents are waiting ([ADR 0008](docs/adr/0008-api-on-vercel-functions.md)). More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Engineering decisions

Each significant choice is recorded as a decision record in [`docs/adr`](docs/adr/):

| Decision | Why |
| --- | --- |
| [Citations verified by quote matching](docs/adr/0007-citations-verified-by-quote-matching.md) | Fast and deterministic; a second model judging each claim would be slower and spend quota on every answer |
| [Citations keep the passage they were based on](docs/adr/0004-citations-keep-replaced-passages.md) | Replacing a document never silently changes what an old answer cited |
| [API on Vercel Functions, background work in short scheduled batches](docs/adr/0008-api-on-vercel-functions.md) | No always-on server and no Redis on a $0 budget; `pg_cron` starts each batch |
| [Private `app` schema](docs/adr/0009-private-app-schema.md) | Supabase's auto-generated Data API can never reach application tables |
| [Models chosen by measured free-tier quota](docs/adr/0010-model-choice-by-measured-quota.md) | Measured limits and speeds, rerun with `docent-measure-models` |
| [PDFs read with PDFium](docs/adr/0011-pdf-extraction-with-pdfium.md) | Passed every check on a real-world test set, two-column layouts included, about ten times faster than the runner-up, and MIT-compatible |

## REST API

The Owner of a Collection creates an API key in its settings. A key can only ask questions, only of its own Collection, and can be revoked at any time. `POST /ask` returns the same cited, verified answer as the app:

```bash
curl -X POST https://docent-api-five.vercel.app/ask \
  -H "Authorization: Bearer $DOCENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "How much paid holiday do full-time workers get?"}'
```

```json
{
  "answer": "Most workers get 5.6 weeks of paid holiday a year [1].",
  "outcome": "answered",
  "verified": true,
  "citations": [
    {
      "number": 1,
      "document_name": "holiday-policy.md",
      "heading_path": ["Holiday entitlement"],
      "page": null,
      "passage": "Most workers who work a 5-day week must receive at least 28 days' paid annual leave a year."
    }
  ],
  "closest": [],
  "conflict": null
}
```

`outcome` is `answered`, `declined` (`closest` then lists the nearest passages), `unverified`, or `no_documents`. A missing, wrong or revoked key gets `401`. Each key may ask 60 questions an hour, and all keys together 200 a day; past either, `429` with `Retry-After`. The full schema is at [/docs](https://docent-api-five.vercel.app/docs).

## Getting started

**Requirements:** Node.js 22+, [pnpm](https://pnpm.io), [uv](https://docs.astral.sh/uv/), and Python 3.13 (uv can install it).

```bash
pnpm install                                        # web app and shared packages
uv --directory apps/api sync                        # API and its dev tools
cp .env.example .env                                # then fill it in; the file says where each value comes from
uv --directory apps/api run docent-migrate          # create or update the database tables
uv --directory apps/api run docent-setup-storage    # create the private bucket for uploads
pnpm dev                                            # API on :8000, web app on :3000
```

The web app reads `apps/web/.env.local` (its variables are at the bottom of [.env.example](.env.example)). Open http://localhost:3000 and sign in with Google or an email link.

| Command | Does |
| --- | --- |
| `pnpm lint` / `pnpm typecheck` / `pnpm test` | Checks for the web app and client |
| `uv --directory apps/api run pytest` | API tests (CI also runs `ruff format --check .`, `ruff check .` and `mypy`) |
| `uv --directory apps/api run docent-eval` | The Eval Set, with answers and the judge (uses real quota) |
| `uv --directory apps/api run docent-measure-models` | Measure each model provider's speed and free-tier limits |
| `pnpm gen:client` | Regenerate the TypeScript API client after changing an API route or model |

<details>
<summary><strong>Database, ingestion, storage and models</strong></summary>

**Database.** Tables live in a private `app` schema ([ADR 0009](docs/adr/0009-private-app-schema.md)). Migrations are versioned in `apps/api/src/docent_api/migrations` and applied with `docent-migrate`: CI applies them to a fresh database on every pull request, and production deployments apply them during the API's build. Preview deployments never touch the production database.

**Ingestion.** One batch starts right after each upload, and a `pg_cron` job starts another every minute while documents are waiting. `docent-setup-scheduler --api-url <deployed API>` creates the job and its token (kept in Supabase Vault; the API stores only a hash). Run it once per Supabase project, and again to rotate the token.

**File storage.** Files go straight from the browser to a private Supabase Storage bucket, through a one-time upload link the API issues after checking the user may add to that Collection. Only the API can read or delete them.

**Models.** Every model call goes through one provider interface in `apps/api/src/docent_api/providers`. Answers come from Groq (`openai/gpt-oss-120b`), falling back to Gemini if Groq fails, is rate-limited or returns no text. Embeddings come from Gemini and reranking from Voyage.

</details>

### Repository layout

| Path | What it is |
| --- | --- |
| `apps/web` | Next.js web app |
| `apps/api` | FastAPI service: API, migrations and background work |
| `packages/client` | TypeScript client generated from the API's OpenAPI schema |
| `evals` | Eval Set and quality harness |
| `docs` | Requirements, architecture and decision records |

## Deployment

| Part | Host | Previews |
| --- | --- | --- |
| Web app | Vercel (Hobby), root `apps/web` | One per pull request |
| API | Vercel Python runtime, root `apps/api` ([ADR 0008](docs/adr/0008-api-on-vercel-functions.md)) | One per pull request |

Both run in Vercel's Singapore region, next to the database. A scheduled workflow ([`keep-alive.yml`](.github/workflows/keep-alive.yml)) pings the API every 10 minutes, which also keeps the free database from pausing. Dependabot keeps dependencies current.

## Demo Collection

Anyone can ask the [Demo Collection](https://docent-tan.vercel.app/demo): 32 openly licensed workplace guides from [GOV.UK](https://www.gov.uk/) (Open Government Licence v3.0) and the [GitLab Handbook](https://handbook.gitlab.com/) (CC BY-SA 4.0), as Markdown, PDF and Word. Two disagree on purpose: the 2019 holiday calculation guidance and the January 2024 reforms. Sources are listed in [`evals/demo/sources.json`](evals/demo/sources.json); [`evals/demo/LICENSE.md`](evals/demo/LICENSE.md) explains why these files are not under Docent's MIT licence. `docent-demo fetch` downloads them again, and `docent-demo seed` loads them into a database.

Contains public sector information licensed under the Open Government Licence v3.0. GitLab Handbook content © GitLab B.V., licensed under CC BY-SA 4.0; converted to Markdown, with images, links and diagrams removed.

## Roadmap

| Milestone | Scope | |
| --- | --- | --- |
| M0 | Foundation: repo, CI, auth, deploy | ✅ |
| M1 | Ingestion | ✅ |
| M2 | Cited answers and eval suite | ✅ v0.1 |
| M3 | Collections and sharing | ✅ v0.2 |
| M4 | Public collections, widget, API | ✅ v0.3 |
| M5 | Full eval set, history, debug panel, load test | ✅ v1.0 |

Requirements: [docs/PRD.md](docs/PRD.md). Terminology: [GLOSSARY.md](GLOSSARY.md).

## License

[MIT](LICENSE). The Demo Collection's documents keep their own licences, listed above.
