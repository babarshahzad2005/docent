// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";

const actions = vi.hoisted(() => ({ rateAnswer: vi.fn() }));

import { AnswerRating } from "./answer-rating";

beforeEach(() => {
  vi.resetAllMocks();
  actions.rateAnswer.mockResolvedValue({ ok: true, value: null });
});
afterEach(cleanup);

describe("Rating an answer", () => {
  it("saves a thumbs-up at once", async () => {
    const { container } = render(<AnswerRating rate={(rating) => actions.rateAnswer("m1", rating)} declined={false} />);
    expect((await axe(container)).violations).toEqual([]);

    await userEvent.click(screen.getByRole("button", { name: "Yes" }));

    expect(actions.rateAnswer).toHaveBeenCalledWith("m1", { rating: "up", reason: null, note: null });
    expect(screen.getByRole("button", { name: "Yes" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("status").textContent).toContain("helpful");
  });

  it("asks why after a thumbs-down, and sends the reason and note", async () => {
    const { container } = render(<AnswerRating rate={(rating) => actions.rateAnswer("m1", rating)} declined={false} />);

    await userEvent.click(screen.getByRole("button", { name: "No" }));
    expect(actions.rateAnswer).toHaveBeenCalledWith("m1", { rating: "down", reason: null, note: null });
    expect((await axe(container)).violations).toEqual([]);

    await userEvent.click(screen.getByRole("radio", { name: "It missed something" }));
    await userEvent.type(screen.getByLabelText("Anything else? (optional)"), "  The part-time rule  ");
    await userEvent.click(screen.getByRole("button", { name: "Send feedback" }));

    expect(actions.rateAnswer).toHaveBeenLastCalledWith("m1", {
      rating: "down",
      reason: "incomplete",
      note: "The part-time rule",
    });
    expect(screen.queryByRole("button", { name: "Send feedback" })).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "No" })));
  });

  it("reopens the reasons, unchanged, when No is chosen again", async () => {
    render(<AnswerRating rate={(rating) => actions.rateAnswer("m1", rating)} declined={false} initial="down" initialReason="incorrect" />);

    await userEvent.click(screen.getByRole("button", { name: "No" }));

    expect(actions.rateAnswer).not.toHaveBeenCalled();
    expect((screen.getByRole("radio", { name: "It’s wrong" }) as HTMLInputElement).checked).toBe(true);
  });

  it("offers the reasons that fit a Decline", async () => {
    render(<AnswerRating rate={(rating) => actions.rateAnswer("m1", rating)} declined />);

    await userEvent.click(screen.getByRole("button", { name: "No" }));

    expect(screen.getByRole("radio", { name: "The documents do answer this" })).toBeTruthy();
    expect(screen.queryByRole("radio", { name: "It’s wrong" })).toBeNull();
  });

  it("shows an earlier rating, and changing it replaces it", async () => {
    render(<AnswerRating rate={(rating) => actions.rateAnswer("m1", rating)} declined={false} initial="down" />);
    expect(screen.getByRole("button", { name: "No" }).getAttribute("aria-pressed")).toBe("true");

    await userEvent.click(screen.getByRole("button", { name: "Yes" }));

    expect(screen.getByRole("button", { name: "No" }).getAttribute("aria-pressed")).toBe("false");
  });

  it("says when the rating couldn't be saved", async () => {
    actions.rateAnswer.mockResolvedValue({ ok: false, message: "That answer doesn’t exist." });
    render(<AnswerRating rate={(rating) => actions.rateAnswer("m1", rating)} declined={false} />);

    await userEvent.click(screen.getByRole("button", { name: "Yes" }));

    expect(screen.getByRole("alert").textContent).toBe("That answer doesn’t exist.");
    expect(screen.getByRole("button", { name: "Yes" }).getAttribute("aria-pressed")).toBe("false");
  });
});
