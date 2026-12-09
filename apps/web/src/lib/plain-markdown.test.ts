import { describe, expect, it } from "vitest";

import { isMarkdown, plainMarkdown } from "./plain-markdown";

describe("plainMarkdown", () => {
  it("drops emphasis, quote markers and link targets (the passages seen live)", () => {
    expect(plainMarkdown("> **v1 deployment note:** see [ADR 0008](./adr/0008-vercel.md).")).toBe(
      "v1 deployment note: see ADR 0008.",
    );
  });

  it.each([
    ["*italic* and _also_", "italic and also"],
    ["__bold text__ and ~~gone~~", "bold text and gone"],
    ["run `docent-eval` now", "run docent-eval now"],
    ["![A diagram](d.png) shows it", "A diagram shows it"],
    ["see [the guide][guide]", "see the guide"],
    ["<https://example.org/a>", "https://example.org/a"],
    ["[a link](https://example.org/a_(b))", "a link"],
    ["## Carry-over", "Carry-over"],
    ["- one\n  * two", "• one\n  • two"],
    ["> > nested quote", "nested quote"],
    ["above\n---\nbelow", "above\n\nbelow"],
    ["above\n* * *\nbelow", "above\n\nbelow"],
    ["__really__ bold, __two words__", "__really__ bold, two words"],
  ])("%j reads as %j", (markdown, plain) => {
    expect(plainMarkdown(markdown)).toBe(plain);
  });

  it.each([
    "snake_case_names stay",
    "2 * 3 * 4 = 24",
    "a ** b",
    "<script>alert(1)</script>",
    "Price: $5 [approx]",
    "call __init__ first",
    "see __init__.py and __main__.py",
    "2**10 and 3**4",
    "src/**/*.ts and lib/**/*.js",
    "matrix[i][j] and f[x](y)",
    "see [1][2] for details",
  ])("leaves %j as it is", (text) => {
    expect(plainMarkdown(text)).toBe(text);
  });
});

describe("Tables and line breaks", () => {
  it("reads a table as rows of cells, without its separator row", () => {
    const table =
      "The rates change on 1 April every year.\n\n| | 21 and over | 18 to 20 |\n| --- | :---: | ---: |\n| April 2026 | £12.71 | £10.85 |";
    expect(plainMarkdown(table)).toBe(
      "The rates change on 1 April every year.\n\n21 and over · 18 to 20\nApril 2026 · £12.71 · £10.85",
    );
  });

  it("joins lines wrapped inside a paragraph, and keeps list items apart", () => {
    expect(plainMarkdown("A long sentence\nwrapped here.\n\n- one\n- two\nafter")).toBe(
      "A long sentence wrapped here.\n\n• one\n• two\nafter",
    );
  });

  it("leaves a lone pipe in prose alone", () => {
    expect(plainMarkdown("cat a | grep b")).toBe("cat a | grep b");
  });
});

describe("isMarkdown", () => {
  it("knows Markdown Documents by name", () => {
    expect(isMarkdown("readme.md")).toBe(true);
    expect(isMarkdown("Notes.MARKDOWN")).toBe(true);
    expect(isMarkdown("policy.pdf")).toBe(false);
  });
});
