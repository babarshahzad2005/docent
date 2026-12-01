// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";

const actions = vi.hoisted(() => ({ updateConversation: vi.fn(), deleteConversation: vi.fn() }));
vi.mock("@/app/conversations-actions", () => actions);
const router = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { ConversationHeader } from "./conversation-header";

const summary = (overrides: object = {}) => ({
  id: "c1",
  title: "how to play chess",
  updated_at: "2026-11-30T10:00:00Z",
  pinned: false,
  ...overrides,
});

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

describe("A conversation's title bar", () => {
  it("renames the conversation, and focus returns to Rename", async () => {
    actions.updateConversation.mockResolvedValue({ ok: true, value: summary({ title: "Chess" }) });
    const { container } = render(
      <ConversationHeader conversationId="c1" title="how to play chess" pinned={false} />,
    );
    expect((await axe(container)).violations).toEqual([]);

    await userEvent.click(screen.getByRole("button", { name: "Rename how to play chess" }));
    const field = screen.getByLabelText("Conversation title");
    expect(document.activeElement).toBe(field);
    await userEvent.clear(field);
    await userEvent.type(field, "Chess{Enter}");

    expect(actions.updateConversation).toHaveBeenCalledWith("c1", { title: "Chess" });
    expect(screen.getByText("Chess")).toBeTruthy();
    expect(router.refresh).toHaveBeenCalled();
    await waitFor(() =>
      expect(document.activeElement).toBe(screen.getByRole("button", { name: "Rename Chess" })),
    );
  });

  it("cancels renaming with Escape", async () => {
    render(<ConversationHeader conversationId="c1" title="Chess" pinned={false} />);

    await userEvent.click(screen.getByRole("button", { name: "Rename Chess" }));
    await userEvent.keyboard("{Escape}");

    expect(screen.queryByLabelText("Conversation title")).toBeNull();
    expect(actions.updateConversation).not.toHaveBeenCalled();
  });

  it("pins and unpins", async () => {
    actions.updateConversation.mockResolvedValue({ ok: true, value: summary({ pinned: true }) });
    render(<ConversationHeader conversationId="c1" title="Chess" pinned={false} />);

    const pin = screen.getByRole("button", { name: "Pin" });
    expect(pin.getAttribute("aria-pressed")).toBe("false");
    await userEvent.click(pin);

    expect(actions.updateConversation).toHaveBeenCalledWith("c1", { pinned: true });
    expect(screen.getByRole("button", { name: "Unpin" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("Pinned:")).toBeTruthy();
  });

  it("deletes after asking, then goes to the Library", async () => {
    actions.deleteConversation.mockResolvedValue({ ok: true, value: null });
    render(<ConversationHeader conversationId="c1" title="Chess" pinned={false} />);

    await userEvent.click(screen.getByRole("button", { name: "Delete Chess" }));
    expect(screen.getByText(/can’t be undone/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Delete conversation" }));

    expect(actions.deleteConversation).toHaveBeenCalledWith("c1");
    expect(router.push).toHaveBeenCalledWith("/");
  });

  it("says why renaming failed", async () => {
    actions.updateConversation.mockResolvedValue({ ok: false, message: "Give the conversation a title." });
    render(<ConversationHeader conversationId="c1" title="Chess" pinned={false} />);

    await userEvent.click(screen.getByRole("button", { name: "Rename Chess" }));
    await userEvent.type(screen.getByLabelText("Conversation title"), "!{Enter}");

    expect((await screen.findByRole("alert")).textContent).toBe("Give the conversation a title.");
  });
});
