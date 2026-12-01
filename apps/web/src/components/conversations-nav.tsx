import { connection } from "next/server";
import { cache } from "react";

import { ConversationList } from "@/components/conversation-list";
import { apiAsUser } from "@/lib/api";

const SHOWN = 20;

/** The User's recent Conversations; cached per request, as the navigation renders twice. */
const recentConversations = cache(async () => {
  await connection(); // request-time only, like the session it reads
  const caller = await apiAsUser();
  if (!caller) return [];
  try {
    const { data } = await caller.api.GET("/conversations", {
      headers: caller.headers,
      params: { query: { limit: SHOWN } },
    });
    return data ?? [];
  } catch {
    return []; // the list is a convenience: the page works without it
  }
});

/** The User's recent Conversations, pinned ones first, to find, reopen and continue. */
export async function ConversationsNav() {
  const conversations = await recentConversations();
  if (conversations.length === 0) return null;
  return <ConversationList recent={conversations} />;
}
