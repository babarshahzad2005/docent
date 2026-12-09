// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Activity } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { axe } from "vitest-axe";

import { LibraryDrawer } from "./library-drawer";

afterEach(cleanup);

describe("LibraryDrawer", () => {
  it("opens by keyboard, is accessible, and returns focus when closed", async () => {
    const user = userEvent.setup();
    render(
      <LibraryDrawer>
        <a href="#collections">Collections</a>
      </LibraryDrawer>,
    );

    const trigger = screen.getByRole("button", { name: "Open library" });
    trigger.focus();
    await user.keyboard("{Enter}");

    const drawer = await screen.findByRole("dialog", { name: "Library" });
    expect(screen.getByRole("navigation", { name: "Library" })).toBeTruthy();

    // jsdom can't compute colors; contrast is covered by the browser tests on the same tokens.
    const results = await axe(drawer, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);

    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.activeElement).toBe(trigger);
  });

  it("closes when a link in it is followed, and stays open for other taps", async () => {
    const user = userEvent.setup();
    render(
      <LibraryDrawer>
        <button type="button">Show more</button>
        <a href="#conversation" onClick={(event) => event.preventDefault()}>
          A conversation
        </a>
      </LibraryDrawer>,
    );

    await user.click(screen.getByRole("button", { name: "Open library" }));
    await screen.findByRole("dialog", { name: "Library" });

    await user.click(screen.getByRole("button", { name: "Show more" }));
    expect(screen.getByRole("dialog", { name: "Library" })).toBeTruthy();

    await user.click(screen.getByRole("link", { name: "A conversation" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("lets its list scroll inside it", async () => {
    const user = userEvent.setup();
    render(
      <LibraryDrawer>
        <a href="#collections">Collections</a>
      </LibraryDrawer>,
    );

    await user.click(screen.getByRole("button", { name: "Open library" }));
    const nav = await screen.findByRole("navigation", { name: "Library" });
    expect(nav.className).toContain("overflow-y-auto");
    expect(nav.className).toContain("min-h-0");
  });

  it("is closed when its page comes back, after being left while it was open", async () => {
    // cacheComponents keeps a page left behind, hidden, as it was; Back shows it again.
    const user = userEvent.setup();
    const page = (mode: "visible" | "hidden") => (
      <Activity mode={mode}>
        <LibraryDrawer>
          <a href="#collections">Collections</a>
        </LibraryDrawer>
      </Activity>
    );
    const { rerender } = render(page("visible"));

    await user.click(screen.getByRole("button", { name: "Open library" }));
    await screen.findByRole("dialog", { name: "Library" });

    rerender(page("hidden"));
    rerender(page("visible"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByRole("button", { name: "Open library" })).toBeTruthy();
  });
});
