import { describe, expect, it } from "vitest";

import { formatLocalTime } from "./dates";

describe("formatLocalTime", () => {
  const now = new Date(2026, 11, 3, 23, 30);
  const at = (day: number) => new Date(2026, 11, day, 13, 0).toISOString();

  it("gives only the time later today", () => {
    expect(formatLocalTime(at(3), now, "en-US")).toBe("at 1:00 PM");
  });

  it("says tomorrow, and the day after that by its date", () => {
    expect(formatLocalTime(at(4), now, "en-US")).toBe("tomorrow at 1:00 PM");
    expect(formatLocalTime(at(6), now, "en-US")).toBe("on 6 December at 1:00 PM");
  });
});
