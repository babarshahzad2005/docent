/**
 * A Markdown passage as readers see it rendered, as plain text (#90): no emphasis or code
 * marks, quote or heading markers, nor link targets. The result is still only text, shown
 * as text: nothing from a Document is ever rendered as markup.
 *
 * Only for display: the stored passage, which answers are checked against, is unchanged.
 */
export function plainMarkdown(text: string): string {
  return withLineBreaks(text)
    .split("\n")
    .map((line) =>
      line
        .replace(/^(\s*>\s?)+/, "") // quote markers
        .replace(/^\s{0,3}#{1,6}\s+/, "") // heading markers
        .replace(/^\s*([-*_])(\s*\1){2,}\s*$/, "") // horizontal rules, before bullets
        .replace(/^(\s*)[-*+]\s+/, "$1• "), // list bullets
    )
    .join("\n")
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1") // images: their description
    // Links: their text. Not code like f[x](y) or matrix[i][j], nor citations like [1][2].
    .replace(/(^|[^\w\]])\[([^\]]+)\]\((?:[^()]|\([^)]*\))*\)/g, "$1$2")
    .replace(/(^|[^\w\]])\[([^\]]*[A-Za-z][^\]]*)\]\[[^\]]*\]/g, "$1$2")
    .replace(/<(https?:\/\/[^>\s]+)>/g, "$1") // autolinks
    .replace(/`([^`\n]+)`/g, "$1") // inline code
    // Bold, but not 2**10, src/**/*.ts, or names like __init__.py.
    .replace(/(^|[^\w*/])\*\*(?=\S)([^\n]*?\S)\*\*(?![\w*/])/g, "$1$2")
    .replace(/(^|[^\w_])__(?=\S)([^\n]*?\S)__(?![\w_.])/g, (all, lead: string, inner: string) =>
      /^\w+$/.test(inner) ? all : lead + inner,
    )
    .replace(/~~(?=\S)([^\n]*?\S)~~/g, "$1") // strikethrough
    .replace(/(^|[^\w*/])\*(?=\S)([^*\n]*?\S)\*(?![\w/])/g, "$1$2") // italics with *, not in paths
    .replace(/(^|[^\w])_(?=\S)([^_\n]*?\S)_(?!\w)/g, "$1$2"); // italics with _, not snake_case
}

const SEPARATOR_ROW = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
// A line that starts its own line: a list item, heading, quote or horizontal rule.
const OWN_LINE = /^\s*([-*+]\s|\d{1,3}[.)]\s|#{1,6}\s|>|([-*_])(\s*\2){2,}\s*$)/;

/**
 * Tables as rows of cells (#170), each row on its own line: "April 2026 · £12.71 · £10.85".
 * Lines wrapped inside a paragraph are joined again, so only table rows, list items and
 * paragraph breaks start a new line, and the passage can be shown with its line breaks.
 */
function withLineBreaks(text: string): string {
  const lines: { text: string; own: boolean }[] = [];
  for (const line of text.split("\n")) {
    if (line.includes("|") && SEPARATOR_ROW.test(line)) continue; // not a --- rule
    if (TABLE_ROW.test(line)) {
      const cells = line
        .trim()
        .slice(1, -1)
        .split("|")
        .map((cell) => cell.trim())
        .filter(Boolean);
      if (cells.length > 0) lines.push({ text: cells.join(" · "), own: true });
      continue;
    }
    const own = line.trim() === "" || OWN_LINE.test(line);
    const last = lines.at(-1);
    if (!own && last && !last.own) last.text += " " + line.trim();
    else lines.push({ text: line, own });
  }
  return lines.map((line) => line.text).join("\n");
}

/** Whether a Document is Markdown, by its name. */
export const isMarkdown = (name: string) => /\.(md|markdown)$/i.test(name);
