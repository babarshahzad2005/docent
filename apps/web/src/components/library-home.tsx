"use client";

import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";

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
  const showSaved = async (id: string) => {
    const result = await getConversationSummary(id).catch(() => null);
    if (!result?.ok) return; // the address still works: a reload shows it all
    rememberConversation(result.value, true);
    setSaved((current) => current ?? { id, title: result.value.title });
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
          onSaved={(id) => void showSaved(id)}
        />
      </>
    );
  }
  return (
    <>
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-3 px-4 pt-8 sm:px-6">
        <ScopeChips collections={collections} value={scope} onChange={setScope} />
        <AskBox
          label={label}
          placeholder={`${label}…`}
          onAsk={setQuestion}
        />
      </div>
      {children}
    </>
  );
}
