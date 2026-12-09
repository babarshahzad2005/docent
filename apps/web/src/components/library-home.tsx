"use client";

import { usePathname } from "next/navigation";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { AskBox } from "@/components/ask-box";
import { Conversation } from "@/components/conversation";
import { ConversationHeader } from "@/components/conversation-header";
import { type CollectionChoice, ScopeChips } from "@/components/scope-chips";
import { getConversationSummary } from "@/app/conversations-actions";
import { rememberConversation } from "@/lib/conversation-changes";

/**
 * A page with a question box above it; asking opens a new Conversation in its place,
 * answered from the Collections chosen as its Scope (`defaultScope` to start with).
 */
export function LibraryHome({
  collections,
  defaultScope,
  label,
  children,
}: {
  collections: CollectionChoice[];
  defaultScope: string[];
  label: string;
  children: ReactNode;
}) {
  const [question, setQuestion] = useState<string | null>(null);
  // Once saved, the new Conversation gets its title bar and joins the list, as if opened
  // from it: with its title as the server made it (long questions are shortened).
  const [saved, setSaved] = useState<{ id: string; title: string } | null>(null);
  // Counts questions asked here: one left (Back) mid-answer may still report being saved.
  const [round, setRound] = useState(0);
  const currentRound = useRef(round);
  useEffect(() => {
    currentRound.current = round;
  }, [round]);
  const showSaved = async (id: string, askedIn: number) => {
    const result = await getConversationSummary(id).catch(() => null);
    if (!result?.ok) return; // the address still works: a reload shows it all
    rememberConversation(result.value, true);
    if (askedIn === currentRound.current) setSaved({ id, title: result.value.title });
  };
  const ask = (next: string) => {
    setRound((n) => n + 1);
    setQuestion(next);
  };
  const [scope, setScope] = useState(defaultScope);
  const pathname = usePathname();

  // Asking moves the address to the new Conversation; coming back to this page (its link,
  // or Back) shows the page again. (Adjusted while rendering, as React recommends.)
  const [home] = useState(pathname);
  const [shownPath, setShownPath] = useState(pathname);
  if (pathname !== shownPath) {
    setShownPath(pathname);
    if (pathname === home) {
      setRound((n) => n + 1);
      setQuestion(null);
      setSaved(null);
    }
  }

  if (question !== null) {
    return (
      <>
        {saved && (
          <ConversationHeader conversationId={saved.id} title={saved.title} pinned={false} />
        )}
        <Conversation
          conversationId={null}
          initialTurns={[]}
          startQuestion={question}
          scope={scope}
          collections={collections}
          onSaved={(id) => void showSaved(id, round)}
        />
      </>
    );
  }
  return (
    <>
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-3 px-4 pt-8 sm:px-6">
        <ScopeChips collections={collections} value={scope} onChange={setScope} />
        {/* The full label is for screen readers; a short placeholder fits a phone on one line. */}
        <AskBox label={label} placeholder="Ask a question…" onAsk={ask} />
      </div>
      {children}
    </>
  );
}
