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
    ["__bold__ and ~~gone~~", "bold and gone"],
    ["run `docent-eval` now", "run docent-eval now"],
    ["![A diagram](d.png) shows it", "A diagram shows it"],
    ["see [the guide][guide]", "see the guide"],
    ["<https://example.org/a>", "https://example.org/a"],
    ["[a link](https://example.org/a_(b))", "a link"],
    ["## Carry-over", "Carry-over"],
    ["- one\n  * two", "• one\n  • two"],
    ["> > nested quote", "nested quote"],
    ["above\n---\nbelow", "above\n\nbelow"],
  ])("%j reads as %j", (markdown, plain) => {
    expect(plainMarkdown(markdown)).toBe(plain);
  });

  it.each([
    "snake_case_names stay",
    "2 * 3 * 4 = 24",
    "a ** b",
    "<script>alert(1)</script>",
    "Price: $5 [approx]",
  ])("leaves %j as it is", (text) => {
    expect(plainMarkdown(text)).toBe(text);
  });
});

describe("isMarkdown", () => {
  it("knows Markdown Documents by name", () => {
    expect(isMarkdown("readme.md")).toBe(true);
    expect(isMarkdown("Notes.MARKDOWN")).toBe(true);
    expect(isMarkdown("policy.pdf")).toBe(false);
  });
});
