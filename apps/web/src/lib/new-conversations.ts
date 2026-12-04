"use client";

import { useEffect, useState } from "react";

import type { ConversationSummary } from "@/app/conversations-actions";

const EVENT = "docent:conversation-saved";

/**
 * Tells the Conversations list that a Conversation was just saved on this page, so it is
 * listed without reloading (the page's address changed without a navigation).
 */
export function announceNewConversation(conversation: ConversationSummary) {
  window.dispatchEvent(new CustomEvent<ConversationSummary>(EVENT, { detail: conversation }));
}

/** Conversations saved on this page since it loaded, newest first. */
export function useNewConversations(): ConversationSummary[] {
  const [saved, setSaved] = useState<ConversationSummary[]>([]);
  useEffect(() => {
    const add = (event: Event) => {
      const conversation = (event as CustomEvent<ConversationSummary>).detail;
      setSaved((current) => [conversation, ...current.filter((c) => c.id !== conversation.id)]);
    };
    window.addEventListener(EVENT, add);
    return () => window.removeEventListener(EVENT, add);
  }, []);
  return saved;
}
