// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";

const passages = vi.hoisted(() => ({ getPassage: vi.fn() }));
vi.mock("@/app/passages-actions", () => passages);
const conversations = vi.hoisted(() => ({ rateAnswer: vi.fn(), getAnswerDebug: vi.fn() }));
vi.mock("@/app/conversations-actions", () => conversations);

import { Conversation, type Turn } from "./conversation";

function screenWidth(wide: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: wide,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

function sse(...events: [string, object][]): Response {
  const body = events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join("");
  return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
}

const START = {
  conversation_id: "c1",
  message_id: "m1",
  sources: [
    { number: 1, document_id: "d1", document_name: "leave.pdf", heading_path: ["Leave"], page: 9 },
  ],
};

describe("Conversation", () => {
  beforeEach(() => screenWidth(true));

  it("streams an answer, names its sources, and announces it once complete", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sse(
          ["start", START],
          ["delta", { text: "Up to 10 days " }],
          ["delta", { text: "carry over 【1】." }],
          [
            "done",
            {
              message_id: "m1",
              outcome: "answered",
              cited: [1],
              answer: "Up to 10 days carry over [1].",
              verified: true,
              removed: [],
            },
          ],
        ),
      ),
    );
    const { container } = render(
      <Conversation conversationId={null} initialTurns={[]} startQuestion="How much carries over?" />,
    );

    const citation = await screen.findByRole("button", { name: "Source 1, leave.pdf, page 9" });
    expect(citation.textContent).toBe("1");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("How much carries over?");
    expect(screen.getByRole("list", { name: "Sources" }).textContent).toContain("Page 9");
    await waitFor(() =>
      expect(screen.getByText("Up to 10 days carry over .", { selector: "p" })).toBeTruthy(),
    );
    expect(screen.getByText("The citation was checked against its source.")).toBeTruthy();
    expect(window.location.pathname).toBe("/conversations/c1");
    const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  it("fades out an unsupported claim, then shows what was removed and why", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sse(
          ["start", START],
          ["delta", { text: "Up to 10 days carry over [1]. Unused days are paid out [1]." }],
          [
            "done",
            {
              message_id: "m1",
              outcome: "answered",
              cited: [1],
              answer: "Up to 10 days carry over [1].",
              verified: true,
              removed: [
                {
                  text: "Unused days are paid out.",
                  reason: "the cited passage doesn’t say this",
                  original: "Unused days are paid out [1].",
                },
              ],
            },
          ],
        ),
      ),
    );
    render(<Conversation conversationId={null} initialTurns={[]} startQuestion="How much?" />);

    await screen.findByText("What was removed");
    expect(screen.queryByText(/paid out \[|paid out $/)).toBeNull();
    expect(document.querySelector("[data-fading]")).toBeNull();
    expect(
      screen.getByText(
        "1 citation was checked against its source. 1 claim was removed because it couldn’t be checked.",
      ),
    ).toBeTruthy();
    await userEvent.click(screen.getByText("What was removed"));
    expect(screen.getByText("“Unused days are paid out.”")).toBeTruthy();
  });

  it("follows a Decline with the closest passages, each openable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sse(
          ["start", START],
          ["delta", { text: "I couldn’t find that in your documents." }],
          [
            "done",
            {
              message_id: "m1",
              outcome: "declined",
              cited: [1],
              answer: "I couldn’t find that in your documents.",
              verified: false,
              removed: [],
            },
          ],
        ),
      ),
    );
    render(<Conversation conversationId={null} initialTurns={[]} startQuestion="Parking?" />);

    const closest = await screen.findByRole("list", {
      name: "The closest passages in your documents:",
    });
    expect(closest.textContent).toContain("leave.pdf");
    passages.getPassage.mockResolvedValue({ ok: true, value: null });
    await userEvent.click(within(closest).getByRole("button"));
    expect(await screen.findByRole("complementary", { name: "Source" })).toBeTruthy();
    expect(screen.getByText("The closest passages in your documents:")).toBeTruthy();
    expect(screen.queryByText(/checked against/)).toBeNull();
  });

  it("asks for documents when there are none to search", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sse(
          ["start", { ...START, sources: [] }],
          ["delta", { text: "There are no documents to search here yet." }],
          [
            "done",
            {
              message_id: "m1",
              outcome: "no_documents",
              cited: [],
              answer: "There are no documents to search here yet.",
              verified: false,
              removed: [],
            },
          ],
        ),
      ),
    );
    render(<Conversation conversationId={null} initialTurns={[]} startQuestion="Leave?" />);

    const link = await screen.findByRole("link", { name: "Go to your library to upload documents" });
    expect(link.getAttribute("href")).toBe("/");
  });

  it("asks the chosen Collections, shows them with each answer, and lets the next question change them", async () => {
    const fetch = vi.fn().mockImplementation(async () =>
      sse(
        ["start", START],
        ["delta", { text: "Up to 10 days [1]." }],
        [
          "done",
          {
            message_id: "m1",
            outcome: "answered",
            cited: [1],
            answer: "Up to 10 days [1].",
            verified: true,
            removed: [],
          },
        ],
      ),
    );
    vi.stubGlobal("fetch", fetch);
    render(
      <Conversation
        conversationId={null}
        initialTurns={[]}
        startQuestion="How much?"
        scope={["p"]}
        collections={[
          { id: "p", name: "Personal" },
          { id: "d", name: "Demo Collection" },
        ]}
      />,
    );

    expect(await screen.findByText("Asked of Personal")).toBeTruthy();
    expect(JSON.parse(fetch.mock.calls[0][1].body).scope).toEqual(["p"]);
    await screen.findByText("The citation was checked against its source.");
    await userEvent.click(screen.getByRole("button", { name: "Add a collection" }));
    await userEvent.click(screen.getByRole("button", { name: "Demo Collection" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Ask a follow-up question" }), "And more?{Enter}");

    expect(await screen.findByText("Asked of Personal and Demo Collection")).toBeTruthy();
    expect(JSON.parse(fetch.mock.calls[1][1].body).scope).toEqual(["p", "d"]);
    expect(screen.getByText("Asked of Personal")).toBeTruthy(); // the first answer keeps its Scope
  });

  it("offers a rating on a saved answer, showing the one given", () => {
    const saved: Turn = {
      question: "How much carries over?",
      answer: "Up to 10 days.",
      sources: [],
      cited: [],
      status: "complete",
      outcome: "answered",
      messageId: "m1",
      rating: "up",
    };
    render(<Conversation conversationId="c1" initialTurns={[saved]} />);

    const group = screen.getByRole("group", { name: "Was this helpful?" });
    expect(within(group).getByRole("button", { name: "Yes" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("never starts from a Scope the User can no longer ask", () => {
    render(
      <Conversation
        conversationId="c1"
        initialTurns={[]}
        scope={["left-long-ago"]}
        collections={[{ id: "p", name: "Personal" }]}
      />,
    );

    expect(screen.getByRole("list", { name: "Collections to ask" }).textContent).toBe("Personal");
  });

  it("shows a notice when the documents disagree, newest first, each opening its source", async () => {
    const sources = [
      { number: 1, document_id: "d1", document_name: "reforms-2024.md", heading_path: [], page: null },
      { number: 2, document_id: "d2", document_name: "guidance-2019.pdf", heading_path: [], page: 4 },
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sse(
          ["start", { ...START, sources }],
          ["delta", { text: "Up to 5.6 weeks, accrued [1]. The documents disagree [1][2]." }],
          [
            "done",
            {
              message_id: "m1",
              outcome: "answered",
              cited: [1, 2],
              answer: "Up to 5.6 weeks, accrued [1]. The documents disagree [1][2].",
              verified: true,
              removed: [],
              conflict: [
                { number: 1, value: "up to 5.6 weeks", document_name: "reforms-2024.md", effective_date: "2024-01-01" },
                { number: 2, value: "at least 5.6 weeks", document_name: "guidance-2019.pdf", effective_date: "2019-11-01" },
              ],
            },
          ],
        ),
      ),
    );
    const { container } = render(
      <Conversation conversationId={null} initialTurns={[]} startQuestion="Minimum leave?" />,
    );

    const notice = await screen.findByRole("region", { name: "Your documents disagree" });
    const rows = within(notice).getAllByRole("row").slice(1);
    expect(rows.map((row) => row.textContent)).toEqual([
      "1“up to 5.6 weeks”reforms-2024.md1 January 2024",
      "2“at least 5.6 weeks”guidance-2019.pdf1 November 2019",
    ]);
    passages.getPassage.mockResolvedValue({ ok: true, value: null });
    await userEvent.click(within(notice).getByRole("button", { name: "Source 2, guidance-2019.pdf, page 4" }));
    expect(await screen.findByRole("complementary", { name: "Source" })).toBeTruthy();
    const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  it("marks an answer cut off without an ending, and lets the User ask again", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(sse(["start", START], ["delta", { text: "Up to 10" }])),
    );
    render(<Conversation conversationId="c1" initialTurns={[]} startQuestion="How much?" />);

    expect((await screen.findByRole("alert")).textContent).toContain("The answer was cut off");
    expect(screen.getByRole("button", { name: "Ask again" })).toHaveProperty("disabled", false);
    expect(screen.getByRole("textbox", { name: "Ask a follow-up question" })).toBeTruthy();
  });

  it("explains a refused question", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ detail: "That conversation doesn’t exist." }, { status: 404 })),
    );
    render(<Conversation conversationId="gone" initialTurns={[]} startQuestion="Hello?" />);

    expect((await screen.findByRole("alert")).textContent).toContain("doesn’t exist");
  });
});

const SAVED: Turn = {
  question: "How much leave carries over?",
  answer: "Up to 10 days [1].",
  status: "complete",
  messageId: "m1",
  cited: [1],
  sources: [
    {
      number: 1,
      chunk_id: "k1",
      document_id: "d1",
      document_name: "leave.pdf",
      heading_path: ["Leave", "Carry-over"],
      page: 9,
      passage: "Unused leave of up to 10 days carries over.",
    },
  ],
};

describe("The source of a Citation", () => {
  it("shows a Markdown passage without its formatting symbols, as text", async () => {
    screenWidth(true);
    passages.getPassage.mockResolvedValue({
      ok: true,
      value: {
        chunk_id: "k1",
        document_id: "d1",
        document_name: "notes.md",
        heading_path: ["Leave"],
        page: null,
        content: "> **Carry-over:** see [the policy](./policy.md).",
        before: "## Leave",
        after: "<b>Ask</b> _HR_ first.",
        replaced: false,
      },
    });
    const turn = { ...SAVED, sources: [{ ...SAVED.sources[0], document_name: "notes.md", page: null }] };
    render(<Conversation conversationId="c1" initialTurns={[turn]} />);

    await userEvent.click(screen.getByRole("button", { name: "Source 1, notes.md" }));

    const pane = await screen.findByRole("complementary", { name: "Source" });
    await waitFor(() => expect(pane.querySelector("mark")?.textContent).toBe("Carry-over: see the policy."));
    expect(within(pane).getByText("Leave", { selector: "p" })).toBeTruthy();
    expect(within(pane).getByText("<b>Ask</b> HR first.")).toBeTruthy();
    expect(pane.querySelector("b")).toBeNull();
  });

  it("says when the document has been replaced since the answer", async () => {
    screenWidth(true);
    passages.getPassage.mockResolvedValue({
      ok: true,
      value: {
        chunk_id: "k1",
        document_id: "d1",
        document_name: "leave.pdf",
        heading_path: ["Leave"],
        page: 9,
        content: "Unused leave of up to 10 days carries over.",
        before: null,
        after: null,
        replaced: true,
      },
    });
    render(<Conversation conversationId="c1" initialTurns={[SAVED]} />);

    await userEvent.click(screen.getByRole("button", { name: "Source 1, leave.pdf, page 9" }));

    expect(await screen.findByText(/This document has been replaced since/)).toBeTruthy();
    const pane = screen.getByRole("complementary", { name: "Source" });
    expect(pane.querySelector("mark")?.textContent).toBe("Unused leave of up to 10 days carries over.");
  });

  it("opens beside the answer on wide screens, highlighted in context, and closes with Escape", async () => {
    screenWidth(true);
    passages.getPassage.mockResolvedValue({
      ok: true,
      value: {
        chunk_id: "k1",
        document_id: "d1",
        document_name: "leave.pdf",
        heading_path: ["Leave", "Carry-over"],
        page: 9,
        content: "Unused leave of up to 10 days carries over.",
        before: "Leave accrues monthly.",
        after: "The rest is forfeited.",
      },
    });
    const user = userEvent.setup();
    const { container } = render(
      <Conversation conversationId="c1" initialTurns={[SAVED]} />,
    );
    const citation = screen.getByRole("button", { name: "Source 1, leave.pdf, page 9" });

    await user.click(citation);

    const pane = screen.getByRole("complementary", { name: "Source" });
    expect(screen.getByRole("heading", { level: 2, name: "leave.pdf" })).toBe(document.activeElement);
    expect(pane.querySelector("mark")?.textContent).toBe("Unused leave of up to 10 days carries over.");
    expect(await screen.findByText("Leave accrues monthly.")).toBeTruthy();
    expect(screen.getByText("The rest is forfeited.")).toBeTruthy();
    expect(pane.textContent).toContain("Page 9");
    expect(passages.getPassage).toHaveBeenCalledWith("k1");
    const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);

    await waitFor(() => expect(pane.querySelector("mark[data-shown]")).toBeTruthy());

    // Escape closes it from anywhere on the page, not only from inside the pane.
    screen.getByRole("textbox", { name: "Ask a follow-up question" }).focus();
    await user.keyboard("{Escape}");

    expect(document.activeElement).toBe(citation);
    await waitFor(() => expect(screen.queryByRole("complementary", { name: "Source" })).toBeNull());
  });

  it("opens from the Sources list too, and says when the Document was removed", async () => {
    screenWidth(true);
    const removed: Turn = {
      ...SAVED,
      sources: [{ ...SAVED.sources[0], chunk_id: null, document_id: null }],
    };
    const user = userEvent.setup();
    render(<Conversation conversationId="c1" initialTurns={[removed]} />);

    await user.click(screen.getByRole("list", { name: "Sources" }).querySelector("button")!);

    const pane = screen.getByRole("complementary", { name: "Source" });
    expect(pane.textContent).toContain("This document has been removed");
    expect(pane.querySelector("mark")?.textContent).toBe("Unused leave of up to 10 days carries over.");
    expect(passages.getPassage).not.toHaveBeenCalled();
  });

  it("hides the passage of a Collection the User has lost access to", async () => {
    screenWidth(true);
    passages.getPassage.mockResolvedValue({ ok: true, value: null });
    const lost: Turn = {
      ...SAVED,
      sources: [{ ...SAVED.sources[0], passage: null, access_lost: true }],
    };
    const user = userEvent.setup();
    render(<Conversation conversationId="c1" initialTurns={[lost]} />);

    await user.click(screen.getByRole("list", { name: "Sources" }).querySelector("button")!);

    const pane = screen.getByRole("complementary", { name: "Source" });
    expect(await within(pane).findByText(/no longer have access/)).toBeTruthy();
    expect(pane.querySelector("mark")).toBeNull();
    expect(pane.textContent).not.toContain("Unused leave");
  });

  it("opens as a sheet on narrower screens", async () => {
    screenWidth(false);
    passages.getPassage.mockResolvedValue({ ok: true, value: null });
    const user = userEvent.setup();
    render(<Conversation conversationId="c1" initialTurns={[SAVED]} />);

    await user.click(screen.getByRole("button", { name: "Source 1, leave.pdf, page 9" }));

    const sheet = await screen.findByRole("dialog", { name: "leave.pdf" });
    expect(sheet.querySelector("mark")).toBeTruthy();
    expect(await screen.findByText(/isn’t available any more/)).toBeTruthy();
  });

  it("shows the passage at once for an answer that just streamed in", async () => {
    screenWidth(true);
    passages.getPassage.mockResolvedValue({ ok: false, message: "Your session has expired." });
    const streamed: Turn = {
      ...SAVED,
      sources: [{ ...SAVED.sources[0], passage: "Unused leave of up to 10 days carries over." }],
    };
    const user = userEvent.setup();
    render(<Conversation conversationId="c1" initialTurns={[streamed]} />);

    await user.click(screen.getByRole("button", { name: "Source 1, leave.pdf, page 9" }));

    const pane = screen.getByRole("complementary", { name: "Source" });
    expect(pane.querySelector("mark")?.textContent).toBe("Unused leave of up to 10 days carries over.");
    expect((await screen.findByRole("alert")).textContent).toBe("Your session has expired.");
    expect(screen.queryByText("Loading the passage…")).toBeNull();
  });
});

describe("How an answer was made", () => {
  const DEBUG = {
    question: "How much leave carries over?",
    searched_question: "How much leave carries over?",
    passages: [
      {
        number: 1,
        document_name: "leave.pdf",
        heading_path: ["Leave", "Carry-over"],
        vector_rank: 1,
        similarity: 0.81,
        keyword_rank: 3,
        score: 0.0325,
        rerank_score: 0.9,
      },
    ],
    claims: [
      {
        text: "Up to 10 days [1].",
        kept: true,
        citations: [{ number: 1, quote: "up to 10 days carries over", verified: true, reason: null }],
      },
    ],
    removed: 0,
    citations_attached: false,
    outcome: "answered",
    decline_reason: null,
    prompt: "Passage [1] leave.pdf <b>not markup</b>",
    model: "groq:openai/gpt-oss-120b",
    fell_back_from: null,
    latency_ms: 1640,
    first_token_ms: 650,
    created_at: "2026-12-08T10:00:00Z",
  };
  const asked = { ...SAVED, scope: ["c1"] };
  beforeEach(() => screenWidth(true));

  it("shows an Owner the search, the passages, the checks and the prompt", async () => {
    conversations.getAnswerDebug.mockResolvedValue({ ok: true, value: DEBUG });
    const { container } = render(
      <Conversation
        conversationId="c1"
        initialTurns={[asked]}
        collections={[{ id: "c1", name: "Team", role: "owner" }]}
      />,
    );

    const toggle = screen.getByRole("button", { name: "How this was answered" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(toggle);

    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const table = await screen.findByRole("table", { name: "Passages the model was given" });
    expect(within(table).getByText("leave.pdf")).toBeTruthy();
    expect(within(table).getByText("0.0325")).toBeTruthy();
    expect(screen.getByText(/Verified:/)).toBeTruthy();
    expect(screen.getByText("Passage [1] leave.pdf <b>not markup</b>")).toBeTruthy();
    expect(conversations.getAnswerDebug).toHaveBeenCalledWith("m1");
    const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  it("isn't offered to a Viewer of the collection", () => {
    render(
      <Conversation
        conversationId="c1"
        initialTurns={[asked]}
        collections={[{ id: "c1", name: "Team", role: "viewer" }]}
      />,
    );

    expect(screen.queryByRole("button", { name: "How this was answered" })).toBeNull();
  });

  it("is offered to anyone on the Demo Collection", () => {
    render(
      <Conversation
        conversationId="c1"
        initialTurns={[{ ...SAVED, scope: ["demo"] }]}
        collections={[{ id: "demo", name: "Demo Collection", is_demo: true, role: "viewer" }]}
      />,
    );

    expect(screen.getByRole("button", { name: "How this was answered" })).toBeTruthy();
  });

  it("says when it can't be loaded", async () => {
    conversations.getAnswerDebug.mockResolvedValue({ ok: false, message: "How this was answered isn’t available." });
    render(
      <Conversation
        conversationId="c1"
        initialTurns={[asked]}
        collections={[{ id: "c1", name: "Team", role: "editor" }]}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "How this was answered" }));

    expect((await screen.findByRole("alert")).textContent).toContain("isn’t available");
  });
});
