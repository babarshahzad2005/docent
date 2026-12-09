"""Load test: many people asking at once (#122).

Sends questions to a deployment's REST API (`POST /ask`) in waves of simultaneous askers,
and reports full answer time at p50 and p95, outcomes and errors for each wave. Uses only
the standard library.

The API Key belongs to a test Collection holding Demo documents, so real users' Collections
aren't touched. Keys may ask 60 questions an hour and all keys 200 a day, so keep the waves
small: the answer model's free daily quota is shared with everyone using the deployment.

    LOADTEST_API_KEY=... python scripts/loadtest/ask.py --waves 5,10,20

`/ask` returns each answer whole, so time to first token isn't visible here; the Answer Log
records it for every answer (`first_token_ms`).
"""

import argparse
import json
import os
import statistics
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def api_key() -> str:
    key = os.environ.get("LOADTEST_API_KEY", "").strip()
    if not key and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "LOADTEST_API_KEY":
                key = value.strip().strip("\"'")
    if not key:
        raise SystemExit("Set LOADTEST_API_KEY (an API Key for a test Collection).")
    return key


def questions(documents: set[str]) -> list[str]:
    """Reviewed, answerable Eval Set questions about the given Documents."""
    found = []
    for line in (ROOT / "evals" / "eval-set.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("kind") == "answerable" and any(
            e["document"] in documents for e in row.get("expected", [])
        ):
            found.append(row["question"])
    return found


def ask(url: str, key: str, question: str) -> dict:
    request = urllib.request.Request(
        f"{url}/ask",
        data=json.dumps({"question": question}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = json.loads(response.read())
            status, outcome = response.status, body.get("outcome")
    except urllib.error.HTTPError as error:
        status, outcome = error.code, None
    except Exception as error:  # timeouts, dropped connections
        status, outcome = 0, type(error).__name__
    return {"seconds": time.perf_counter() - start, "status": status, "outcome": outcome}


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


def wave(url: str, key: str, asked: list[str]) -> list[dict]:
    results: list[dict] = [{}] * len(asked)
    barrier = threading.Barrier(len(asked))

    def one(i: int, question: str) -> None:
        barrier.wait()  # all at once
        results[i] = ask(url, key, question)

    threads = [threading.Thread(target=one, args=(i, q)) for i, q in enumerate(asked)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="https://docent-api-five.vercel.app")
    parser.add_argument("--waves", default="5,10,20", help="simultaneous askers per wave")
    parser.add_argument("--pause", type=int, default=60, help="seconds between waves")
    parser.add_argument("--documents", default="", help="comma-separated; default: all")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    key = api_key()
    documents = {d for d in args.documents.split(",") if d}
    pool = questions(documents) if documents else []
    if not pool:
        raise SystemExit("No questions match those documents.")
    report = []
    used = 0
    for n, size in enumerate(int(s) for s in args.waves.split(",")):
        if n:
            time.sleep(args.pause)
        asked = [pool[(used + i) % len(pool)] for i in range(size)]
        used += size
        results = wave(args.url, key, asked)
        ok = [r for r in results if r["status"] == 200]
        times = [r["seconds"] for r in ok]
        row = {
            "askers": size,
            "ok": len(ok),
            "p50_s": round(statistics.median(times), 2) if times else None,
            "p95_s": round(percentile(times, 95), 2) if times else None,
            "max_s": round(max(times), 2) if times else None,
            "outcomes": {o: sum(r["outcome"] == o for r in ok) for o in {r["outcome"] for r in ok}},
            "errors": {
                str(s): sum(r["status"] == s for r in results)
                for s in {r["status"] for r in results if r["status"] != 200}
            },
        }
        report.append(row)
        print(json.dumps(row), flush=True)
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
