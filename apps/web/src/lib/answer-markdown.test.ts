import { describe, expect, it } from "vitest";

import { fadingRanges, parseAnswer, parseInline } from "./answer-markdown";

const texts = (answer: string) =>
  parseAnswer(answer).map((b) => (b.kind === "list" ? b.items.length : b.kind));

describe("Blocks", () => {
  it("reads paragraphs, numbered and bulleted lists", () => {
    const answer = "Start here.\n\n1. **Orient** — read [1]\n2. Plan\n\n- one\n- two\nAfter.";
    const blocks = parseAnswer(answer);
    expect(blocks.map((b) => b.kind)).toEqual(["paragraph", "list", "list", "paragraph"]);
    expect(blocks[1]).toMatchObject({ ordered: true, first: 1 });
    expect(blocks[2]).toMatchObject({ ordered: false });
    expect(texts(answer)).toEqual(["paragraph", 2, 2, "paragraph"]);
  });

  it("keeps a list going across blank lines, and starts where it starts", () => {
    const blocks = parseAnswer("3. a\n\n4. b");
    expect(blocks).toHaveLength(1);
    expect(blocks[0]).toMatchObject({ kind: "list", first: 3 });
  });

  it("keeps an indented paragraph inside its list item", () => {
    const blocks = parseAnswer("1. Item\n\n   More detail.\n2. Next\n\nAfter.");
    expect(blocks.map((b) => b.kind)).toEqual(["list", "paragraph"]);
    expect(blocks[0]).toMatchObject({ items: [expect.anything(), expect.anything()] });
  });

  it("treats # lines as headings and leaves other symbols as text", () => {
    const blocks = parseAnswer("## Holiday\n<b>not html</b> [link](x)");
    expect(blocks[0].kind).toBe("heading");
    expect(blocks[1]).toMatchObject({
      kind: "paragraph",
      content: [{ kind: "text", text: "<b>not html</b> [link](x)" }],
    });
  });
});

describe("Inline", () => {
  it("finds bold, italics and code, keeping each piece's place", () => {
    const answer = "A **bold [2]** and *it* and `x_y`.";
    const nodes = parseInline(answer, 0);
    expect(nodes.map((n) => n.kind)).toEqual([
      "text",
      "strong",
      "text",
      "em",
      "text",
      "code",
      "text",
    ]);
    const bold = nodes[1] as { children: { text: string; start: number }[] };
    expect(answer.slice(bold.children[0].start)).toMatch(/^bold \[2\]/);
  });

  it("leaves snake_case, 2*3*4 and lone marks alone", () => {
    for (const text of ["use snake_case_names", "2*3*4", "a * b", "file__init__ here"]) {
      expect(parseInline(text, 0)).toEqual([{ kind: "text", text, start: 0 }]);
    }
  });

  it("shows an unclosed ** as bold while streaming only", () => {
    expect(parseInline("1. **Ori", 0, true).map((n) => n.kind)).toEqual(["text", "strong"]);
    expect(parseInline("**Orient*", 0, true)).toEqual([
      { kind: "strong", children: [{ kind: "text", text: "Orient", start: 2 }] },
    ]);
    expect(parseInline("1. **Ori", 0, false)).toEqual([
      { kind: "text", text: "1. **Ori", start: 0 },
    ]);
  });
});

describe("Fading", () => {
  it("finds each sentence once, in order", () => {
    const answer = "Kept. Gone [1]. Also gone.";
    expect(fadingRanges(answer, ["Also gone.", "Gone [1]."])).toEqual([
      [6, 15],
      [16, 26],
    ]);
  });
});
