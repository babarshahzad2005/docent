import { describe, expect, it } from "vitest";

import { fileName } from "./download";

describe("fileName", () => {
  it("turns a title into a safe file name", () => {
    expect(fileName("How to play chess?")).toBe("how-to-play-chess");
    expect(fileName("Café: règles & congés")).toBe("cafe-regles-conges");
    expect(fileName("   ")).toBe("conversation");
    expect(fileName("x".repeat(100))).toHaveLength(60);
  });
});
