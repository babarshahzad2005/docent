/**
 * A Markdown passage as readers see it rendered, as plain text (#90): no emphasis or code
 * marks, quote or heading markers, nor link targets. The result is still only text, shown
 * as text: nothing from a Document is ever rendered as markup.
 *
 * Only for display: the stored passage, which answers are checked against, is unchanged.
 */
export function plainMarkdown(text: string): string {
  return text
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

/** Whether a Document is Markdown, by its name. */
export const isMarkdown = (name: string) => /\.(md|markdown)$/i.test(name);
