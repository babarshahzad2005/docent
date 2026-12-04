// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/passages-actions", () => ({ getPassage: vi.fn() }));
vi.mock("@/app/conversations-actions", () => ({
  rateAnswer: vi.fn(),
  searchConversations: vi.fn(),
  updateConversation: vi.fn(),
  deleteConversation: vi.fn(),
  exportConversation: vi.fn(),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => window.location.pathname,
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));

import { ConversationList } from "./conversation-list";
import { LibraryHome } from "./library-home";

function sse(...events: [string, object][]): Response {
  const body = events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join("");
  return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
}

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: true,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Asking from the Library", () => {
  it("gives the new conversation its title bar and lists it once answered, without a reload", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sse(
          ["start", { conversation_id: "c7", message_id: "m1", sources: [] }],
          ["delta", { text: "No." }],
          [
            "done",
            { message_id: "m1", outcome: "answered", cited: [], answer: "No.", verified: false, removed: [] },
          ],
        ),
      ),
    );
    render(
      <>
        <nav>
          <ConversationList recent={[]} />
        </nav>
        <LibraryHome collections={[]} defaultScope={[]} label="Ask a question">
          <p>Library</p>
        </LibraryHome>
      </>,
    );
    expect(screen.queryByRole("region", { name: "Conversations" })).toBeNull();

    await userEvent.type(screen.getByRole("textbox", { name: "Ask a question" }), "Is  it open?{Enter}");

    expect(await screen.findByRole("button", { name: "Rename Is it open?" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Delete Is it open?" })).toBeTruthy();
    const list = screen.getByRole("region", { name: "Conversations" });
    expect(within(list).getByRole("link", { name: "Is it open?" }).getAttribute("href")).toBe(
      "/conversations/c7",
    );
    expect(window.location.pathname).toBe("/conversations/c7");
  });
});
