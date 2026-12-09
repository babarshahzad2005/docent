/**
 * The little Markdown an answer may use (#163): paragraphs, numbered and bulleted lists,
 * bold, italics and inline code. Nothing else: no HTML, links, images or tables from the
 * model. Every piece of text keeps its place in the answer (`start`), so the sentences
 * being removed can still be found and faded by position.
 */

export type Inline =
  | { kind: "text"; text: string; start: number }
  | { kind: "code"; text: string; start: number }
  | { kind: "strong" | "em"; children: Inline[] };

export type Block =
  | { kind: "paragraph"; content: Inline[] }
  | { kind: "heading"; content: Inline[] }
  | { kind: "list"; ordered: boolean; first: number; items: Inline[][] };

const ORDERED = /^ {0,3}(\d{1,2})[.)][ \t]+/;
const BULLET = /^ {0,3}[-*•][ \t]+/;
const HEADING = /^ {0,3}#{1,6}[ \t]+/;

/** The answer's blocks. `streaming`: an unclosed `**` near the end is bold so far. */
export function parseAnswer(answer: string, streaming = false): Block[] {
  const blocks: Block[] = [];
  let list: Extract<Block, { kind: "list" }> | null = null;
  let item: { start: number; end: number } | null = null;
  let paragraph: { start: number; end: number } | null = null;

  const inline = (start: number, end: number) =>
    parseInline(answer.slice(start, end), start, streaming && end === answer.length);
  const endItem = () => {
    if (list && item) list.items.push(inline(item.start, item.end));
    item = null;
  };
  const endList = () => {
    endItem();
    if (list) blocks.push(list);
    list = null;
  };
  const endParagraph = () => {
    if (paragraph)
      blocks.push({ kind: "paragraph", content: inline(paragraph.start, paragraph.end) });
    paragraph = null;
  };

  let at = 0;
  while (at <= answer.length) {
    const newline = answer.indexOf("\n", at);
    const end = newline === -1 ? answer.length : newline;
    const line = answer.slice(at, end);
    const ordered = ORDERED.exec(line);
    const bullet = ordered ? null : BULLET.exec(line);
    const heading = HEADING.exec(line);

    if (line.trim() === "") {
      endParagraph(); // a blank line inside a list keeps it, and its last item, going
    } else if (ordered || bullet) {
      endParagraph();
      const isOrdered = ordered !== null;
      if (!list || list.ordered !== isOrdered) {
        endList();
        list = {
          kind: "list",
          ordered: isOrdered,
          first: ordered ? Number(ordered[1]) : 1,
          items: [],
        };
      }
      endItem();
      item = { start: at + (ordered ?? bullet)![0].length, end };
    } else if (heading) {
      endParagraph();
      endList();
      blocks.push({ kind: "heading", content: inline(at + heading[0].length, end) });
    } else if (item && /^[ \t]/.test(line)) {
      item.end = end; // an indented line carries on the item above
    } else {
      endList();
      if (paragraph) paragraph.end = end;
      else paragraph = { start: at, end };
    }
    if (newline === -1) break;
    at = newline + 1;
  }
  endParagraph();
  endList();
  return blocks;
}

// **bold** or __bold__, `code`, *italic* or _italic_ (not inside words like snake_case).
const TOKEN =
  /(\*\*)(?=\S)([\s\S]*?\S)\*\*|(?<!\w)(__)(?=\S)([\s\S]*?\S)__(?!\w)|`([^`\n]+)`|(?<![\w*])\*(?=[^\s*])([^*\n]*?[^\s*])\*(?![\w*])|(?<![\w_])_(?=[^\s_])([^_\n]*?[^\s_])_(?![\w_])/g;

export function parseInline(text: string, start: number, open = false): Inline[] {
  const nodes: Inline[] = [];
  let last = 0;
  const plain = (from: number, to: number) => {
    if (to > from) nodes.push({ kind: "text", text: text.slice(from, to), start: start + from });
  };
  for (const match of text.matchAll(TOKEN)) {
    plain(last, match.index);
    const bold = match[2] ?? match[4];
    if (bold !== undefined) {
      nodes.push({ kind: "strong", children: parseInline(bold, start + match.index + 2) });
    } else if (match[5] !== undefined) {
      nodes.push({ kind: "code", text: match[5], start: start + match.index + 1 });
    } else {
      const body = match[6] ?? match[7];
      nodes.push({ kind: "em", children: parseInline(body, start + match.index + 1) });
    }
    last = match.index + match[0].length;
  }
  // While streaming, "**Orient" is on its way to "**Orient**": show it bold, without the marks.
  const unclosed = open ? text.indexOf("**", last) : -1;
  if (unclosed !== -1 && /\S/.test(text.slice(unclosed + 2))) {
    plain(last, unclosed);
    // "**Orient*" is one character from closing: the half-typed mark isn't shown either.
    const body = text.slice(unclosed + 2).replace(/\*$/, "");
    nodes.push({ kind: "strong", children: parseInline(body, start + unclosed + 2) });
  } else {
    plain(last, text.length);
  }
  return nodes;
}

/** Where each sentence being removed sits in the answer, as [start, end) ranges. */
export function fadingRanges(answer: string, sentences: string[]): [number, number][] {
  const ranges: [number, number][] = [];
  for (const sentence of sentences) {
    if (!sentence) continue;
    let from = 0;
    for (;;) {
      const at = answer.indexOf(sentence, from);
      if (at === -1) break;
      const end = at + sentence.length;
      if (!ranges.some(([a, b]) => at < b && end > a)) {
        ranges.push([at, end]);
        break;
      }
      from = at + 1;
    }
  }
  return ranges.sort((x, y) => x[0] - y[0]);
}
