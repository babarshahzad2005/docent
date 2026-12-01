// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";

const actions = vi.hoisted(() => ({ searchConversations: vi.fn() }));
vi.mock("@/app/conversations-actions", () => actions);
vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

import { ConversationList } from "./conversation-list";

const chat = (id: string, title: string, pinned = false) => ({
  id,
  title,
  pinned,
  updated_at: "2026-11-30T10:00:00Z",
});
const RECENT = [chat("c1", "Holiday", true), chat("c2", "how to play chess")];

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

describe("Searching conversations", () => {
  it("shows recent conversations, pinned ones marked", async () => {
    const { container } = render(<ConversationList recent={RECENT} />);

    expect(screen.getByRole("link", { name: /^Pinned:\s*Holiday$/ })).toBeTruthy();
    expect(screen.getByRole("link", { name: "how to play chess" })).toBeTruthy();
    expect((await axe(container)).violations).toEqual([]);
  });

  it("filters as you type, on the server", async () => {
    actions.searchConversations.mockResolvedValue({ ok: true, value: [chat("c9", "Old chess game")] });
    render(<ConversationList recent={RECENT} />);

    await userEvent.type(screen.getByRole("searchbox", { name: "Search conversations" }), "chess");

    expect(await screen.findByRole("link", { name: "Old chess game" })).toBeTruthy();
    expect(actions.searchConversations).toHaveBeenLastCalledWith("chess");
    expect(screen.queryByRole("link", { name: "Holiday" })).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("1 conversation matches.");
  });

  it("says when nothing matches, and clears the search", async () => {
    actions.searchConversations.mockResolvedValue({ ok: true, value: [] });
    render(<ConversationList recent={RECENT} />);
    const box = screen.getByRole("searchbox", { name: "Search conversations" });

    await userEvent.type(box, "parking");

    expect(await screen.findByText("No conversations match “parking”.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect((box as HTMLInputElement).value).toBe("");
    expect(document.activeElement).toBe(box);
    expect(screen.getByRole("link", { name: "how to play chess" })).toBeTruthy();
  });

  it("clears with Escape", async () => {
    actions.searchConversations.mockResolvedValue({ ok: true, value: [] });
    render(<ConversationList recent={RECENT} />);
    const box = screen.getByRole("searchbox", { name: "Search conversations" });

    await userEvent.type(box, "x{Escape}");

    expect((box as HTMLInputElement).value).toBe("");
    expect(screen.getByRole("link", { name: /^Pinned:\s*Holiday$/ })).toBeTruthy();
  });
});

describe("While a search is on its way", () => {
  it("keeps the list shown, and Escape doesn't reach the drawer", async () => {
    actions.searchConversations.mockReturnValue(new Promise(() => {})); // never answers
    const outside = vi.fn();
    document.addEventListener("keydown", outside);
    render(<ConversationList recent={RECENT} />);
    const box = screen.getByRole("searchbox", { name: "Search conversations" });

    await userEvent.type(box, "che");
    expect(screen.getByRole("link", { name: "how to play chess" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("Searching…");

    await userEvent.keyboard("{Escape}");
    expect(outside).not.toHaveBeenCalledWith(expect.objectContaining({ key: "Escape" }));
    document.removeEventListener("keydown", outside);
  });
});
