// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";

const actions = vi.hoisted(() => ({
  updateConversation: vi.fn(),
  deleteConversation: vi.fn(),
  exportConversation: vi.fn(),
}));
vi.mock("@/app/conversations-actions", () => actions);
const router = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
const files = vi.hoisted(() => ({ download: vi.fn(), fileName: (t: string) => t.toLowerCase() }));
vi.mock("@/lib/download", () => files);

import { resetConversationChanges } from "@/lib/conversation-changes";

import { ConversationHeader } from "./conversation-header";

const summary = (overrides: object = {}) => ({
  id: "c1",
  title: "how to play chess",
  updated_at: "2026-11-30T10:00:00Z",
  pinned: false,
  ...overrides,
});

beforeEach(() => vi.resetAllMocks());
afterEach(() => {
  cleanup();
  resetConversationChanges(); // a rename is remembered for the page
});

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
    expect(router.refresh).not.toHaveBeenCalled(); // the list updates in place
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

    await userEvent.click(screen.getByRole("button", { name: "Pin" }));

    expect(actions.updateConversation).toHaveBeenCalledWith("c1", { pinned: true });
    expect(screen.getByRole("button", { name: "Unpin" })).toBeTruthy();
    expect(screen.getByText("Pinned:")).toBeTruthy();
  });

  it("deletes after asking, then goes to the Library", async () => {
    actions.deleteConversation.mockResolvedValue({ ok: true, value: null });
    render(<ConversationHeader conversationId="c1" title="Chess" pinned={false} />);

    await userEvent.click(screen.getByRole("button", { name: "Delete Chess" }));
    expect(screen.getByText(/can’t be undone/)).toBeTruthy();
    expect(screen.getByText("Delete “Chess”?")).toBeTruthy();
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

describe("Exporting", () => {
  it("downloads the conversation as Markdown", async () => {
    actions.exportConversation.mockResolvedValue({ ok: true, value: "# Chess" });
    render(<ConversationHeader conversationId="c1" title="Chess" pinned={false} />);

    await userEvent.click(screen.getByRole("button", { name: "Export" }));

    expect(actions.exportConversation).toHaveBeenCalledWith("c1");
    expect(files.download).toHaveBeenCalledWith("# Chess", "chess.md", "text/markdown");
    expect(screen.getByRole("status").textContent).toBe("Exported as a Markdown file.");
  });
});
