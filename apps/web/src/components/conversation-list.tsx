"use client";

import { PinIcon, SearchIcon, XIcon } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { type ConversationSummary, searchConversations } from "@/app/conversations-actions";
import { NavLink } from "@/components/nav-link";
import { useConversations } from "@/lib/conversation-changes";
import { Button } from "@/components/ui/button";

const WAIT_MS = 250; // after the last keystroke, before searching

/**
 * The User's Conversations, with a search box that filters them as they type (#117): by
 * title, questions and answers, on the server, so older Conversations are found too.
 */
export function ConversationList({ recent: loaded }: { recent: ConversationSummary[] }) {
  // With what was saved, renamed, pinned or deleted on this page since it loaded.
  const recent = useConversations(loaded);
  const [open, setOpen] = useState(false); // the search field is shown
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<ConversationSummary[] | null>(null);
  const [pending, setPending] = useState(false); // a search is on its way
  const [problem, setProblem] = useState<string | null>(null);
  const searchId = useId();
  const input = useRef<HTMLInputElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);
  const opening = useRef(false);
  const searching = search.trim() !== "";

  useEffect(() => {
    if (!searching) return;
    let stale = false;
    const timer = setTimeout(async () => {
      const result = await searchConversations(search).catch(() => null);
      if (stale) return;
      setPending(false);
      if (!result || !result.ok) {
        setProblem(result ? result.message : "Couldn’t search. Check your connection.");
        setFound(null);
        return;
      }
      setProblem(null);
      setFound(result.value);
    }, WAIT_MS);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [search, searching]);

  // While the next results are on their way, the last ones (or the recent list) stay shown.
  const shown = searching ? (found ?? (problem ? [] : recent)) : recent;
  const reset = () => {
    setSearch("");
    setFound(null);
    setProblem(null);
    setPending(false);
  };
  const clear = () => {
    reset();
    input.current?.focus();
  };
  const close = () => {
    reset();
    setOpen(false);
    refocus.current = true;
  };
  // Into the field when it opens; back to the icon once it is drawn again, so the
  // keyboard doesn't lose its place.
  useEffect(() => {
    // Only when the reader moved it: these effects also rerun when a page left behind
    // is shown again (Back), and focus must stay where Back left it.
    if (open && opening.current) {
      opening.current = false;
      input.current?.focus();
    } else if (!open && refocus.current) {
      refocus.current = false;
      toggle.current?.focus();
    }
  }, [open]);
  const status = !searching
    ? ""
    : problem
      ? problem
      : pending || found === null
        ? "Searching…"
        : found.length === 0
          ? `No conversations match “${search.trim()}”.`
          : `${found.length} ${found.length === 1 ? "conversation matches" : "conversations match"}.`;

  if (recent.length === 0) return null;
  return (
    <section aria-label="Conversations" className="flex min-h-0 flex-col gap-1">
      {/* Search waits behind an icon, so the list leads; open, it is a soft field. */}
      <div className="flex items-center justify-between gap-2 pl-2">
        <p className="text-meta font-medium text-muted-foreground">Conversations</p>
        {!open && (
          <Button
            ref={toggle}
            variant="ghost"
            size="icon"
            aria-label="Search conversations"
            className="text-muted-foreground"
            onClick={() => {
              opening.current = true;
              setOpen(true);
            }}
          >
            <SearchIcon aria-hidden="true" />
          </Button>
        )}
      </div>
      {open && (
        <div role="search" className="relative px-1 pb-1">
          <label htmlFor={searchId} className="sr-only">
            Search conversations
          </label>
          <SearchIcon
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <input
            ref={input}
            id={searchId}
            type="search"
            autoComplete="off"
            placeholder="Search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPending(event.target.value.trim() !== "");
              setProblem(null);
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                event.stopPropagation(); // without closing the drawer too
                if (search) clear();
                else close();
              }
            }}
            className="h-9 w-full rounded-lg bg-muted pr-9 pl-9 text-meta pointer-coarse:pr-12 text-foreground placeholder:text-muted-foreground pointer-coarse:h-11 [&::-webkit-search-cancel-button]:hidden"
          />
          <Button
            variant="ghost"
            size="icon"
            aria-label="Close search"
            className="absolute top-1/2 right-1 size-7 -translate-y-1/2 text-muted-foreground pointer-coarse:right-0 pointer-coarse:size-11"
            onClick={close}
          >
            <XIcon aria-hidden="true" />
          </Button>
        </div>
      )}
      <p
        role="status"
        className={
          searching && !pending && shown.length === 0
            ? "px-2 text-meta text-muted-foreground"
            : "sr-only"
        }
      >
        {status}
      </p>
      {searching && !pending && found !== null && found.length === 0 && !problem && (
        <div className="px-2">
          <Button variant="ghost" size="sm" className="-ml-2" onClick={clear}>
            Clear search
          </Button>
        </div>
      )}
      {shown.length > 0 && (
        <ul className="flex flex-col gap-1 overflow-y-auto">
          {shown.map((conversation) => (
            <li key={conversation.id} className="min-w-0">
              <NavLink href={`/conversations/${conversation.id}`}>
                <span className="flex min-w-0 items-center gap-1.5">
                  {conversation.pinned && (
                    <>
                      <PinIcon
                        aria-hidden="true"
                        className="size-3.5 shrink-0 text-muted-foreground"
                      />
                      <span className="sr-only">Pinned:</span>
                    </>
                  )}
                  <span className="truncate" title={conversation.title}>
                    <Highlighted text={conversation.title} term={searching ? search.trim() : ""} />
                  </span>
                </span>
              </NavLink>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The first place `term` appears in `text`, marked in the citation yellow. */
function Highlighted({ text, term }: { text: string; term: string }) {
  // Matched in the original text, so letters that change length in lower case can't shift it.
  const pattern = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = term ? new RegExp(pattern, "i").exec(text) : null;
  if (!match) return text;
  const [at, end] = [match.index, match.index + match[0].length];
  return (
    <>
      {text.slice(0, at)}
      <mark className="rounded-[3px] bg-[var(--mark)] px-px text-[var(--mark-text)]">
        {text.slice(at, end)}
      </mark>
      {text.slice(end)}
    </>
  );
}
