// @vitest-environment jsdom
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/passages-actions", () => ({ getPassage: vi.fn() }));
const actions = vi.hoisted(() => ({
  rateAnswer: vi.fn(),
  searchConversations: vi.fn(),
  updateConversation: vi.fn(),
  deleteConversation: vi.fn(),
  exportConversation: vi.fn(),
  getConversationSummary: vi.fn(),
}));
vi.mock("@/app/conversations-actions", () => actions);
vi.mock("next/navigation", () => ({
  usePathname: () => window.location.pathname,
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));

import { rememberConversation, resetConversationChanges } from "@/lib/conversation-changes";

import { ConversationHeader } from "./conversation-header";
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
  vi.resetAllMocks();
  resetConversationChanges();
});

const LONG = "Is it open?";
const TITLE = "Is it open, as the server titled it";

function answering() {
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
  actions.getConversationSummary.mockResolvedValue({
    ok: true,
    value: { id: "c7", title: TITLE, pinned: false, updated_at: "2026-12-04T10:00:00Z" },
  });
}

async function ask() {
  await userEvent.type(screen.getByRole("textbox", { name: "Ask a question" }), `${LONG}{Enter}`);
  return screen.findByRole("button", { name: `Rename ${TITLE}` });
}

describe("Asking from the Library", () => {
  it("gives the new conversation its title bar and lists it once answered, without a reload", async () => {
    answering();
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

    await ask();

    expect(screen.getByRole("button", { name: `Delete ${TITLE}` })).toBeTruthy();
    expect(screen.getByText("No.", { selector: "span" })).toBeTruthy(); // the answer stays
    const list = screen.getByRole("region", { name: "Conversations" });
    expect(within(list).getByRole("link", { name: TITLE }).getAttribute("href")).toBe(
      "/conversations/c7",
    );
    expect(window.location.pathname).toBe("/conversations/c7");
  });

  it("lists it in a list shown later too, as the drawer's is, and not once deleted", async () => {
    answering();
    actions.deleteConversation.mockResolvedValue({ ok: true, value: null });
    render(
      <LibraryHome collections={[]} defaultScope={[]} label="Ask a question">
        <p>Library</p>
      </LibraryHome>,
    );
    await ask();

    const drawer = render(<ConversationList recent={[]} />);
    expect(within(drawer.container).getByRole("link", { name: TITLE })).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: `Delete ${TITLE}` }));
    await userEvent.click(screen.getByRole("button", { name: "Delete conversation" }));
    expect(within(drawer.container).queryByRole("link", { name: TITLE })).toBeNull();
  });

  it("moves a conversation renamed or pinned on this page, in place", async () => {
    answering();
    actions.updateConversation.mockResolvedValue({
      ok: true,
      value: { id: "c7", title: TITLE, pinned: true, updated_at: "2026-12-04T10:00:00Z" },
    });
    render(
      <>
        <ConversationList
          recent={[
            { id: "c1", title: "Pinned before", pinned: true, updated_at: "2026-12-01T10:00:00Z" },
            { id: "c2", title: "Older", pinned: false, updated_at: "2026-12-02T10:00:00Z" },
          ]}
        />
        <LibraryHome collections={[]} defaultScope={[]} label="Ask a question">
          <p>Library</p>
        </LibraryHome>
      </>,
    );
    await ask();

    await userEvent.click(screen.getByRole("button", { name: "Pin" }));

    const links = within(screen.getByRole("region", { name: "Conversations" })).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      `Pinned:${TITLE}`,
      "Pinned:Pinned before",
      "Older",
    ]);
  });

  it("shows no title bar for a question left mid-answer, once it is saved after all", async () => {
    let finish: (response: Response) => void = () => undefined;
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise<Response>((resolve) => (finish = resolve))));
    actions.getConversationSummary.mockResolvedValue({
      ok: true,
      value: { id: "c7", title: TITLE, pinned: false, updated_at: "2026-12-04T10:00:00Z" },
    });
    const page = () => (
      <LibraryHome collections={[]} defaultScope={[]} label="Ask a question">
        <p>Library</p>
      </LibraryHome>
    );
    const { rerender } = render(page());
    await userEvent.type(screen.getByRole("textbox", { name: "Ask a question" }), `${LONG}{Enter}`);

    // Its address changed, then Back, before the answer finished.
    window.history.pushState(null, "", "/conversations/c7");
    rerender(page());
    window.history.replaceState(null, "", "/");
    rerender(page());
    expect(screen.getByText("Library")).toBeTruthy();
    await act(async () => {
      finish(
        sse(
          ["start", { conversation_id: "c7", message_id: "m1", sources: [] }],
          ["done", { message_id: "m1", outcome: "answered", cited: [], answer: "No.", verified: false, removed: [] }],
        ),
      );
    });

    expect(screen.queryByRole("button", { name: `Rename ${TITLE}` })).toBeNull();
  });

  it("starts a title bar shown again (Back) from the latest title and pin", () => {
    rememberConversation({ id: "c7", title: "Renamed", pinned: true, updated_at: "2026-12-04T10:00:00Z" });

    render(<ConversationHeader conversationId="c7" title="Old title" pinned={false} />);

    expect(screen.getByRole("button", { name: "Rename Renamed" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Unpin" })).toBeTruthy();
  });
});
