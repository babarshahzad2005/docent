import { type ReactNode } from "react";

import { type Block, type Inline, fadingRanges, parseAnswer } from "@/lib/answer-markdown";
import { segments } from "@/lib/answer-stream";

/**
 * An answer as formatted text (#163): paragraphs, lists, bold, italics and inline code,
 * with its Citations as chips. The sentences being removed fade out where they stand.
 */
export function AnswerText({
  answer,
  streaming,
  fading,
  available,
  citation,
}: {
  answer: string;
  streaming: boolean;
  fading: string[];
  available: Set<number>;
  citation: (n: number, key: string) => ReactNode;
}) {
  const ranges = fadingRanges(answer, fading);
  const blocks = parseAnswer(answer, streaming);
  const caret = streaming ? (
    <span
      key="caret"
      aria-hidden="true"
      className="ml-0.5 inline-block h-[1em] w-0.5 translate-y-0.5 bg-foreground"
    />
  ) : null;

  /** Plain text, split where a sentence being removed starts or ends, with its chips. */
  const text = (value: string, start: number, key: string) => {
    const cuts = new Set([0, value.length]);
    for (const [a, b] of ranges) {
      if (a > start && a < start + value.length) cuts.add(a - start);
      if (b > start && b < start + value.length) cuts.add(b - start);
    }
    const points = [...cuts].sort((x, y) => x - y);
    return points.slice(0, -1).map((from, i) => {
      const to = points[i + 1];
      const at = start + from;
      const parts = segments(value.slice(from, to), available).map((part, j) =>
        "text" in part ? part.text : citation(part.citation, `${key}-${i}-${j}`),
      );
      const faded = ranges.some(([a, b]) => at >= a && at < b);
      return faded ? (
        <span
          key={`${key}-${i}`}
          data-fading
          className="opacity-0 transition-opacity duration-150 ease-(--ease-out) starting:opacity-100"
        >
          {parts}
        </span>
      ) : (
        <span key={`${key}-${i}`}>{parts}</span>
      );
    });
  };

  const inline = (nodes: Inline[], key: string): ReactNode[] =>
    nodes.map((node, i) => {
      const k = `${key}.${i}`;
      if (node.kind === "text") return text(node.text, node.start, k);
      if (node.kind === "code") {
        const code = (
          <code key={k} className="rounded bg-muted px-1 font-mono text-[0.85em]">
            {node.text}
          </code>
        );
        // Code in a sentence being removed fades with the rest of it.
        return ranges.some(([a, b]) => node.start >= a && node.start < b) ? (
          <span
            key={k}
            data-fading
            className="opacity-0 transition-opacity duration-150 ease-(--ease-out) starting:opacity-100"
          >
            {code}
          </span>
        ) : (
          code
        );
      }
      const Tag = node.kind === "strong" ? "strong" : "em";
      return (
        <Tag key={k} className={node.kind === "strong" ? "font-semibold" : undefined}>
          {inline(node.children, k)}
        </Tag>
      );
    });

  const block = (b: Block, i: number, last: boolean) => {
    const end = last ? caret : null;
    if (b.kind === "list") {
      const items = b.items.map((item, j) => (
        <li key={j} className="pl-1 whitespace-pre-line">
          {inline(item, `${i}.${j}`)}
          {j === b.items.length - 1 && end}
        </li>
      ));
      return b.ordered ? (
        <ol
          key={i}
          start={b.first}
          className="list-decimal space-y-1.5 pl-6 marker:text-muted-foreground"
        >
          {items}
        </ol>
      ) : (
        <ul key={i} className="list-disc space-y-1.5 pl-6 marker:text-muted-foreground">
          {items}
        </ul>
      );
    }
    return (
      <p key={i} className={`whitespace-pre-line ${b.kind === "heading" ? "font-semibold" : ""}`}>
        {inline(b.content, String(i))}
        {end}
      </p>
    );
  };

  return (
    <div className="flex flex-col gap-3">
      {blocks.map((b, i) => block(b, i, i === blocks.length - 1))}
      {blocks.length === 0 && caret}
    </div>
  );
}
