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
        .replace(/^(\s*)[-*+]\s+/, "$1• ") // list bullets
        .replace(/^\s*([-*_])(\s*\1){2,}\s*$/, ""), // horizontal rules
    )
    .join("\n")
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1") // images: their description
    .replace(/\[([^\]]+)\]\((?:[^()]|\([^)]*\))*\)/g, "$1") // links: their text
    .replace(/\[([^\]]+)\]\[[^\]]*\]/g, "$1") // reference links
    .replace(/<(https?:\/\/[^>\s]+)>/g, "$1") // autolinks
    .replace(/`([^`\n]+)`/g, "$1") // inline code
    .replace(/(\*\*|__)(?=\S)([^\n]*?\S)\1/g, "$2") // bold
    .replace(/~~(?=\S)([^\n]*?\S)~~/g, "$1") // strikethrough
    .replace(/(^|[^\w*])\*(?=\S)([^*\n]*?\S)\*(?!\w)/g, "$1$2") // italics with *
    .replace(/(^|[^\w])_(?=\S)([^_\n]*?\S)_(?!\w)/g, "$1$2"); // italics with _, not snake_case
}

/** Whether a Document is Markdown, by its name. */
export const isMarkdown = (name: string) => /\.(md|markdown)$/i.test(name);
