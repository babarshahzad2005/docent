"use client";

import { CheckIcon, ChevronDownIcon, XIcon } from "lucide-react";
import { useId, useState } from "react";

import type { AnswerDebug } from "@/app/conversations-actions";
import { Button } from "@/components/ui/button";
import type { Result } from "@/lib/action-result";

const OUTCOMES: Record<string, string> = {
  answered: "Answered",
  declined: "Declined",
  unverified: "Hidden: no citation could be checked",
  no_documents: "No documents to search",
  failed: "Failed",
  interrupted: "Interrupted",
};

type State =
  | { state: "closed" }
  | { state: "loading" }
  | { state: "failed"; message: string }
  | { state: "loaded"; debug: AnswerDebug };

/**
 * "How this was answered" (#120): under an answer, what Docent did to ground it. The
 * question as searched, the passages the model was given with their ranks and scores, how
 * each Citation was checked, and the whole prompt. Loaded when first opened.
 */
export function AnswerDebugPanel({ load }: { load: () => Promise<Result<AnswerDebug>> }) {
  const [open, setOpen] = useState(false);
  const [shown, setShown] = useState<State>({ state: "closed" });
  const panelId = useId();

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (!next || shown.state === "loaded" || shown.state === "loading") return;
    setShown({ state: "loading" });
    const result = await load().catch(() => null);
    if (!result) {
      setShown({ state: "failed", message: "It couldn’t be loaded. Check your connection and open it again." });
    } else {
      setShown(result.ok ? { state: "loaded", debug: result.value } : { state: "failed", message: result.message });
    }
  };

  return (
    <div className="flex flex-col gap-3 font-sans text-ui">
      <div>
        <Button
          variant="ghost"
          size="sm"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => void toggle()}
          className="-ml-2 text-muted-foreground"
        >
          <ChevronDownIcon
            aria-hidden="true"
            className={`size-4 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
          />
          How this was answered
        </Button>
      </div>
      <div id={panelId} hidden={!open} className="flex flex-col gap-5 border-l-2 border-border pl-4">
        {shown.state === "loading" && (
          <p role="status" className="text-muted-foreground">
            Loading…
          </p>
        )}
        {shown.state === "failed" && (
          <p role="alert" className="text-destructive">
            {shown.message}
          </p>
        )}
        {shown.state === "loaded" && <Details debug={shown.debug} />}
      </div>
    </div>
  );
}

function Details({ debug }: { debug: AnswerDebug }) {
  const checksId = useId();
  const rewritten = debug.searched_question !== debug.question;
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-muted-foreground">Searched for</dt>
        <dd>
          {debug.searched_question}
          {rewritten && <span className="text-muted-foreground"> (the follow-up, rewritten to stand on its own)</span>}
        </dd>
        <dt className="text-muted-foreground">Outcome</dt>
        <dd>
          {OUTCOMES[debug.outcome] ?? debug.outcome}
          {debug.decline_reason && <span className="text-muted-foreground"> ({debug.decline_reason})</span>}
        </dd>
        {debug.model && (
          <>
            <dt className="text-muted-foreground">Model</dt>
            <dd>
              {debug.model}
              {debug.fell_back_from && (
                <span className="text-muted-foreground"> (after {debug.fell_back_from} failed)</span>
              )}
            </dd>
          </>
        )}
        {debug.latency_ms !== null && (
          <>
            <dt className="text-muted-foreground">Time</dt>
            <dd className="tabular-nums">
              {seconds(debug.latency_ms)} in all
              {debug.first_token_ms !== null && `, first word after ${seconds(debug.first_token_ms)}`}
            </dd>
          </>
        )}
      </dl>

      {debug.passages.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-meta tabular-nums">
            <caption className="mb-2 text-left text-ui font-medium">
              Passages the model was given
            </caption>
            <thead className="text-muted-foreground">
              <tr>
                <th scope="col" className="py-1 pr-3 font-medium">Source</th>
                <th scope="col" className="py-1 pr-3 font-medium">Document</th>
                <th scope="col" className="py-1 pr-3 font-medium">Meaning rank</th>
                <th scope="col" className="py-1 pr-3 font-medium">Keyword rank</th>
                <th scope="col" className="py-1 pr-3 font-medium">Score</th>
                <th scope="col" className="py-1 font-medium">Rerank score</th>
              </tr>
            </thead>
            <tbody>
              {debug.passages.map((passage) => (
                <tr key={passage.number} className="border-t border-border align-top">
                  <td className="py-1.5 pr-3">{passage.number}</td>
                  <td className="py-1.5 pr-3">
                    {passage.document_name ?? <span className="text-muted-foreground">Deleted document</span>}
                    {passage.heading_path.length > 0 && (
                      <span className="block text-muted-foreground">{passage.heading_path.join(" › ")}</span>
                    )}
                  </td>
                  <td className="py-1.5 pr-3">
                    {passage.vector_rank ?? "–"}
                    {passage.similarity !== null && (
                      <span className="text-muted-foreground"> ({passage.similarity.toFixed(3)})</span>
                    )}
                  </td>
                  <td className="py-1.5 pr-3">{passage.keyword_rank ?? "–"}</td>
                  <td className="py-1.5 pr-3">{passage.score.toFixed(4)}</td>
                  <td className="py-1.5">{passage.rerank_score?.toFixed(3) ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {debug.claims.length > 0 && (
        <section aria-labelledby={checksId} className="flex flex-col gap-2">
          <p id={checksId} className="font-medium">
            Citations checked
          </p>
          {debug.citations_attached && (
            <p className="text-muted-foreground">
              The model wrote no citation numbers, so each quote was tied to the sentence it matches.
            </p>
          )}
          <ul className="flex flex-col gap-3">
            {debug.claims.map((claim, index) => (
              <li key={index} className="flex flex-col gap-1">
                <span className={claim.kept ? undefined : "text-muted-foreground line-through"}>{claim.text}</span>
                <ul className="flex flex-col gap-1 text-meta">
                  {claim.citations.map((citation, c) => (
                    <li key={c} className="flex gap-1.5">
                      {citation.verified ? (
                        <CheckIcon aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-brand" />
                      ) : (
                        <XIcon aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-destructive" />
                      )}
                      <span>
                        <span className="sr-only">{citation.verified ? "Verified: " : "Not verified: "}</span>
                        Source {citation.number}
                        {citation.quote ? `: “${citation.quote}”` : ""}
                        {citation.reason && <span className="text-muted-foreground"> ({citation.reason})</span>}
                      </span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
          {debug.removed > 0 && (
            <p className="text-muted-foreground">
              {debug.removed === 1 ? "1 sentence was" : `${debug.removed} sentences were`} removed because no
              citation could be checked.
            </p>
          )}
        </section>
      )}

      <details className="group">
        <summary className="cursor-pointer font-medium">The prompt the model saw</summary>
        <pre className="mt-2 max-h-96 overflow-auto rounded-md bg-muted p-3 font-mono text-meta whitespace-pre-wrap">
          {debug.prompt}
        </pre>
      </details>
    </>
  );
}

function seconds(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
