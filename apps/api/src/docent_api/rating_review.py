"""`docent-ratings`: review thumbs-down answers on the Demo Collection, and turn the ones worth
keeping into Eval Set questions (#119).

    docent-ratings list
    docent-ratings promote ANSWER_ID --id NEW-ID --document NAME --contains "exact words"
    docent-ratings promote ANSWER_ID --id NEW-ID --unanswerable

Nothing is learned from a Rating automatically. `promote` writes the question into
`evals/eval-set.jsonl` marked `"reviewed": false`, for a maintainer to check like any other
new question before it counts.
"""

import argparse
import json
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from psycopg import Connection
from psycopg.rows import DictRow, dict_row

from docent_api.evaluation import EVAL_SET, load
from docent_api.settings import get_settings


def thumbs_down(conn: Connection[DictRow], days: int = 90) -> list[dict[str, Any]]:
    """Thumbs-down answers asked of the Demo Collection alone, newest first, each with the
    Documents its passages came from."""
    return conn.execute(
        """
        select l.id, l.created_at, l.question, l.answer, l.outcome, l.rating_reason,
               l.rating_note, l.channel,
               array(
                   select distinct d.name
                   from jsonb_array_elements(l.retrieved) p
                   join app.documents d on d.id = (p ->> 'document_id')::uuid
               ) as documents
        from app.answer_logs l
        join app.collections c on c.is_demo and l.scope = array[c.id]
        where l.rating = 'down' and l.created_at > now() - make_interval(days => %s)
        order by l.created_at desc
        """,
        (days,),
    ).fetchall()


def promote(
    conn: Connection[DictRow],
    answer_id: UUID,
    new_id: str,
    expected: list[dict[str, str]],
    path: Path = EVAL_SET,
) -> dict[str, Any]:
    """Append the rated answer's question to the Eval Set, unreviewed; returns the item.

    Expected passages are checked here and again by the eval: each Document must be in the
    Demo Collection and contain the words given.
    """
    row = conn.execute(
        """
        select l.question from app.answer_logs l
        join app.collections c on c.is_demo and l.scope = array[c.id]
        where l.id = %s and l.rating = 'down'
        """,
        (answer_id,),
    ).fetchone()
    if row is None:
        raise SystemExit(f"No thumbs-down Demo answer {answer_id}: see `docent-ratings list`.")
    items = load(path)
    if any(item.id == new_id for item in items):
        raise SystemExit(f"The Eval Set already has a question with the id {new_id}.")
    question = " ".join(row["question"].split())
    if any(" ".join(item.question.split()).lower() == question.lower() for item in items):
        raise SystemExit("The Eval Set already asks this question.")
    for passage in expected:
        found = conn.execute(
            """
            select 1 from app.chunks k
            join app.documents d on d.id = k.document_id
            join app.collections c on c.id = d.collection_id and c.is_demo
            where d.name = %s and k.superseded_at is null
              -- As the eval matches it: case and runs of whitespace don't matter.
              and strpos(lower(regexp_replace(k.content, '\s+', ' ', 'g')), %s) > 0
            limit 1
            """,
            (passage["document"], " ".join(passage["contains"].split()).lower()),
        ).fetchone()
        if found is None:
            raise SystemExit(
                f"No passage of {passage['document']} in the Demo Collection contains "
                f"{passage['contains']!r}."
            )
    item = {
        "id": new_id,
        "question": question,
        "kind": "answerable" if expected else "unanswerable",
        "expected": expected,
        "reviewed": False,
    }
    text = path.read_text(encoding="utf-8")
    separator = "" if not text or text.endswith("\n") else "\n"
    path.write_text(text + separator + json.dumps(item, ensure_ascii=False) + "\n", "utf-8")
    return item


def main() -> None:
    parser = argparse.ArgumentParser(prog="docent-ratings", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="thumbs-down answers on the Demo Collection")
    listing.add_argument("--days", type=int, default=90)
    promoting = commands.add_parser("promote", help="add one to the Eval Set, unreviewed")
    promoting.add_argument("answer_id", type=UUID)
    promoting.add_argument("--id", required=True, help="the new question's id, e.g. ssp-agency")
    kind = promoting.add_mutually_exclusive_group(required=True)
    kind.add_argument("--unanswerable", action="store_true")
    kind.add_argument("--document", help="the Document that answers it")
    promoting.add_argument("--contains", help="exact words from the passage that answers it")
    args = parser.parse_args()
    if args.command == "promote" and args.document and not args.contains:
        parser.error("--document needs --contains: the exact words that answer it")

    with psycopg.connect(
        get_settings().database_url, prepare_threshold=None, row_factory=dict_row
    ) as conn:
        if args.command == "list":
            rated = thumbs_down(conn, args.days)
            for row in rated:
                why = row["rating_reason"] or "no reason given"
                print(f"{row['id']}  {row['created_at']:%Y-%m-%d}  {row['outcome']}  ({why})")
                print(f"  Q: {row['question']}")
                print(f"  A: {' '.join(row['answer'].split())[:300]}")
                if row["rating_note"]:
                    print(f"  Note: {row['rating_note']}")
                print(f"  From: {', '.join(row['documents']) or 'no passages'}\n")
            print(f"{len(rated)} thumbs-down answers on the Demo Collection.")
        else:
            expected = (
                []
                if args.unanswerable
                else [{"document": args.document, "contains": args.contains}]
            )
            item = promote(conn, args.answer_id, args.id, expected)
            print(
                f"Added {item['id']} to {EVAL_SET.name}, unreviewed: check it, then set "
                '"reviewed": true.'
            )
