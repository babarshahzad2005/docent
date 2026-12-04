"use client";

import { PinIcon, SearchIcon } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { type ConversationSummary, searchConversations } from "@/app/conversations-actions";
import { NavLink } from "@/components/nav-link";
import { useNewConversations } from "@/lib/new-conversations";
import { Button } from "@/components/ui/button";

const WAIT_MS = 250; // after the last keystroke, before searching

/**
 * The User's Conversations, with a search box that filters them as they type (#117): by
 * title, questions and answers, on the server, so older Conversations are found too.
 */
export function ConversationList({ recent: loaded }: { recent: ConversationSummary[] }) {
  // Ones saved on this page since it loaded go after the pinned ones, as the API orders them.
  const added = useNewConversations().filter((c) => !loaded.some((l) => l.id === c.id));
  const pinned = loaded.filter((c) => c.pinned);
  const recent = [...pinned, ...added, ...loaded.filter((c) => !c.pinned)];
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<ConversationSummary[] | null>(null);
  const [pending, setPending] = useState(false); // a search is on its way
  const [problem, setProblem] = useState<string | null>(null);
  const searchId = useId();
  const input = useRef<HTMLInputElement>(null);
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
  const clear = () => {
    setSearch("");
    setFound(null);
    setProblem(null);
    setPending(false);
    input.current?.focus();
  };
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
      <p className="px-2 pb-1 text-meta font-medium text-muted-foreground">Conversations</p>
      <div role="search" className="relative px-2 pb-1">
        <label htmlFor={searchId} className="sr-only">
          Search conversations
        </label>
        <SearchIcon
          aria-hidden="true"
          className="pointer-events-none absolute top-2.5 left-4 size-4 text-muted-foreground"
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
            if (event.key === "Escape" && search) {
              event.preventDefault();
              event.stopPropagation(); // clears the search, without closing the drawer too
              clear();
            }
          }}
          className="h-9 w-full rounded-md border border-border-strong bg-background pr-2 pl-8 text-meta text-foreground pointer-coarse:h-11"
        />
      </div>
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
                    {conversation.title}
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
