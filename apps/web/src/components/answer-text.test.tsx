// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { AnswerText } from "./answer-text";

afterEach(cleanup);

const chip = (n: number, key: string) => (
  <button key={key} type="button">
    source {n}
  </button>
);
const show = (answer: string, extra: { streaming?: boolean; fading?: string[] } = {}) =>
  render(
    <AnswerText
      answer={answer}
      streaming={extra.streaming ?? false}
      fading={extra.fading ?? []}
      available={new Set([1, 2])}
      citation={chip}
    />,
  );

describe("An answer's formatting", () => {
  it("shows a numbered list with bold words and its Citations, without the marks", () => {
    const { container } = show("Steps:\n\n1. **Orient** — read it [1]\n2. Plan [2]");

    const items = screen.getAllByRole("listitem");
    expect(container.querySelector("ol")).toBeTruthy();
    expect(items).toHaveLength(2);
    expect(items[0].querySelector("strong")?.textContent).toBe("Orient");
    expect(screen.getByRole("button", { name: "source 1" })).toBeTruthy();
    expect(container.textContent).not.toContain("**");
  });

  it("shows HTML from the model as text", () => {
    const { container } = show("<img src=x onerror=alert(1)> hi");
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img");
  });

  it("fades a removed sentence where it stands, and keeps the rest", () => {
    const { container } = show("Kept [1]. Gone **fast** [2].", { fading: ["Gone **fast** [2]."] });
    const faded = container.querySelectorAll("[data-fading]");
    expect([...faded].map((el) => el.textContent).join("")).toContain("Gone");
    expect(container.textContent).toContain("Kept");
  });

  it("puts the streaming caret at the end of the last block", () => {
    const { container } = show("1. one\n2. tw", { streaming: true });
    const last = screen.getAllByRole("listitem")[1];
    expect(last.querySelector("[aria-hidden]")).toBeTruthy();
    expect(container.querySelectorAll("[aria-hidden]")).toHaveLength(1);
  });
});
